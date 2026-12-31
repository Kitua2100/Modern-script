package operations

import (
	"context"
	"database/sql"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/Kitua2100/Modern-script/internal/store"
	"github.com/Kitua2100/Modern-script/internal/privhelper"
	"golang.org/x/sys/unix"
)

type Request struct { Type, Path string; Content []byte; ExpectedPath string; ExpectedCurrentSHA256, ExpectedProposedSHA256 string }
type Plan struct { Type string `json:"type"`; Path string `json:"path"`; Exists bool `json:"exists"`; CurrentSHA256 string `json:"current_sha256"`; ProposedSHA256 string `json:"proposed_sha256"`; Bytes int `json:"bytes"` }
type Engine struct { Store *store.Store; Root string; HelperSocket string }

func digest(b []byte)string{x:=sha256.Sum256(b);return hex.EncodeToString(x[:])}
func randomID()(string,error){b:=make([]byte,16);if _,e:=rand.Read(b);e!=nil{return "",e};return hex.EncodeToString(b),nil}
func validRelative(p string)error{
	if p==""||filepath.IsAbs(p)||strings.ContainsRune(p,0)||strings.Contains(p,"\\"){return fmt.Errorf("path must be a clean relative Unix path")}
	for _,part:=range strings.Split(p,"/"){if part==""||part=="."||part==".."{return fmt.Errorf("path contains an unsafe component")}}
	if filepath.Clean(p)!=p{return fmt.Errorf("path must be canonical")}
	return nil
}
func(e *Engine)rootFD()(int,error){
	if e.Root==""{return -1,fmt.Errorf("operation root is not configured")}
	root,err:=filepath.Abs(e.Root);if err!=nil{return -1,err}
	fd,err:=unix.Open(root,unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW,0)
	if err!=nil{return -1,fmt.Errorf("open managed root without following symlinks: %w",err)}
	return fd,nil
}
func openBeneath(rootfd int,path string,flags int)(int,error){
	how:=&unix.OpenHow{Flags:uint64(flags|unix.O_CLOEXEC|unix.O_NOFOLLOW),Resolve:unix.RESOLVE_BENEATH|unix.RESOLVE_NO_SYMLINKS|unix.RESOLVE_NO_MAGICLINKS}
	return unix.Openat2(rootfd,path,how)
}
func(e *Engine)parentFD(path string)(int,string,error){
	if err:=validRelative(path);err!=nil{return -1,"",err}
	root,err:=e.rootFD();if err!=nil{return -1,"",err}
	parts:=strings.Split(path,"/");name:=parts[len(parts)-1]
	if len(parts)==1{return root,name,nil}
	fd,err:=openBeneath(root,strings.Join(parts[:len(parts)-1],"/"),unix.O_RDONLY|unix.O_DIRECTORY)
	_ = unix.Close(root)
	if err!=nil{return -1,"",fmt.Errorf("open parent directory beneath managed root: %w",err)}
	return fd,name,nil
}
func readAt(parent int,name string)([]byte,bool,error){
	fd,err:=unix.Openat(parent,name,unix.O_RDONLY|unix.O_CLOEXEC|unix.O_NOFOLLOW|unix.O_NONBLOCK,0)
	if errors.Is(err,unix.ENOENT){return nil,false,nil};if err!=nil{return nil,false,err}
	f:=os.NewFile(uintptr(fd),name);defer f.Close()
	var st unix.Stat_t;if err=unix.Fstat(fd,&st);err!=nil{return nil,false,err}
	if st.Mode&unix.S_IFMT!=unix.S_IFREG{return nil,false,fmt.Errorf("target must be a regular file")}
	b,err:=io.ReadAll(io.LimitReader(f,1024*1024+1));if err!=nil{return nil,false,err};if len(b)>1024*1024{return nil,false,fmt.Errorf("managed file exceeds 1 MiB limit")}
	return b,true,nil
}
func(e *Engine)Plan(_ context.Context,r Request)(Plan,error){
	if r.Type!="managed-file.replace"{return Plan{},fmt.Errorf("unsupported operation type %q",r.Type)}
	if len(r.Content)>1024*1024{return Plan{},fmt.Errorf("content exceeds 1 MiB limit")}
	parent,name,err:=e.parentFD(r.Path);if err!=nil{return Plan{},err};defer unix.Close(parent)
	current,exists,err:=readAt(parent,name);if err!=nil{return Plan{},err}
	return Plan{Type:r.Type,Path:r.Path,Exists:exists,CurrentSHA256:digest(current),ProposedSHA256:digest(r.Content),Bytes:len(r.Content)},nil
}
func writeAtomic(parent int,name string,data []byte,exists bool)error{
	tmpID,err:=randomID();if err!=nil{return err};tmp:=".modern-script-"+tmpID
	fd,err:=unix.Openat(parent,tmp,unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW,0600);if err!=nil{return err}
	f:=os.NewFile(uintptr(fd),tmp);ok:=false
	defer func(){_ = f.Close();if !ok{_ = unix.Unlinkat(parent,tmp,0)}}()
	if _,err=f.Write(data);err!=nil{return err};if err=f.Sync();err!=nil{return err};if err=f.Close();err!=nil{return err}
	if exists{err=unix.Renameat(parent,tmp,parent,name)}else{err=unix.Renameat2(parent,tmp,parent,name,unix.RENAME_NOREPLACE)}
	if err!=nil{return err};if err=unix.Fsync(parent);err!=nil{return err};ok=true;return nil
}
func journalInsert(ctx context.Context,db *store.Store,id string,actor int64,opID,kind,path string,before []byte,beforeExists bool,intended []byte,intendedExists bool)error{
	be,ie:=0,0;if beforeExists{be=1};if intendedExists{ie=1}
	_,err:=db.DB.ExecContext(ctx,`INSERT INTO operation_journal(id,actor_id,operation_id,operation_kind,target_path,before_content,before_exists,before_sha256,intended_content,intended_exists,intended_sha256,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,'prepared')`,id,actor,opID,kind,path,before,be,digest(before),intended,ie,digest(intended))
	return err
}
func(e *Engine)Apply(ctx context.Context,actor int64,r Request,confirmed bool)(string,error){
	if !confirmed{return "",fmt.Errorf("explicit confirmation is required")}
	if r.ExpectedPath==""||r.ExpectedPath!=r.Path||r.ExpectedCurrentSHA256==""||r.ExpectedProposedSHA256==""{return "",fmt.Errorf("reviewed path and both SHA-256 values are required")}
	p,err:=e.Plan(ctx,r);if err!=nil{return "",err}
	if p.CurrentSHA256!=r.ExpectedCurrentSHA256||p.ProposedSHA256!=r.ExpectedProposedSHA256{return "",fmt.Errorf("target or content changed since dry-run; review a new plan")}
	parent,name,err:=e.parentFD(r.Path);if err!=nil{return "",err};defer unix.Close(parent)
	before,exists,err:=readAt(parent,name);if err!=nil{return "",err}
	if digest(before)!=r.ExpectedCurrentSHA256||exists!=p.Exists{return "",fmt.Errorf("target changed since dry-run")}
	id,err:=randomID();if err!=nil{return "",err};jid,err:=randomID();if err!=nil{return "",err}
	if err=journalInsert(ctx,e.Store,jid,actor,id,"apply",r.Path,before,exists,r.Content,true);err!=nil{return "",err}
	if e.HelperSocket!=""{err=privhelper.Apply(ctx,e.HelperSocket,privhelper.Request{Version:1,Action:"replace",Path:r.Path,ExpectedExists:exists,ExpectedSHA256:digest(before),Content:r.Content})}else{err=writeAtomic(parent,name,r.Content,exists)}
	if err!=nil{return "",fmt.Errorf("operation result may be uncertain; journal %s will be reconciled on restart: %w",jid,err)}
	tx,err:=e.Store.DB.BeginTx(ctx,nil);if err!=nil{return "",fmt.Errorf("file replaced; durable journal %s requires recovery: %w",jid,err)}
	defer tx.Rollback()
	_,err=tx.ExecContext(ctx,`INSERT INTO operation_runs(id,actor_id,operation_type,target_path,before_content,before_exists,after_sha256,state) VALUES(?,?,?,?,?,?,?,'applied')`,id,actor,r.Type,r.Path,before,p.Exists,digest(r.Content))
	if err==nil{_,err=tx.ExecContext(ctx,"UPDATE operation_journal SET state='committed',completed_at=CURRENT_TIMESTAMP,before_content=NULL,intended_content=NULL WHERE id=? AND state='prepared'",jid)}
	if err==nil{_,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'operation.apply',?,'success')",actor,r.Type+":"+r.Path)}
	if err!=nil{return "",fmt.Errorf("file replaced; durable journal %s requires recovery: %w",jid,err)}
	if err=tx.Commit();err!=nil{return "",fmt.Errorf("file replaced; durable journal %s requires recovery: %w",jid,err)}
	return id,nil
}
func(e *Engine)Rollback(ctx context.Context,actor int64,id string)error{
	var path string;var before []byte;var exists int;var after,state string
	if err:=e.Store.DB.QueryRowContext(ctx,"SELECT target_path,before_content,before_exists,after_sha256,state FROM operation_runs WHERE id=? AND actor_id=?",id,actor).Scan(&path,&before,&exists,&after,&state);err!=nil{return err}
	if state!="applied"{return fmt.Errorf("operation is not in applied state")}
	parent,name,err:=e.parentFD(path);if err!=nil{return err};defer unix.Close(parent)
	current,found,err:=readAt(parent,name);if err!=nil{return err};if !found||digest(current)!=after{return fmt.Errorf("rollback refused: target changed after operation")}
	jid,err:=randomID();if err!=nil{return err}
	if err=journalInsert(ctx,e.Store,jid,actor,id,"rollback",path,current,true,before,exists!=0);err!=nil{return err}
	if e.HelperSocket!=""{
		action:="delete";if exists!=0{action="replace"}
		err=privhelper.Apply(ctx,e.HelperSocket,privhelper.Request{Version:1,Action:action,Path:path,ExpectedExists:true,ExpectedSHA256:digest(current),Content:before})
	}else if exists!=0{err=writeAtomic(parent,name,before,true)}else{err=unix.Unlinkat(parent,name,0);if err==nil{err=unix.Fsync(parent)}}
	if err!=nil{return fmt.Errorf("rollback result may be uncertain; journal %s will be reconciled on restart: %w",jid,err)}
	tx,err:=e.Store.DB.BeginTx(ctx,nil);if err!=nil{return fmt.Errorf("rollback applied; journal %s requires recovery: %w",jid,err)};defer tx.Rollback()
	_,err=tx.ExecContext(ctx,"UPDATE operation_runs SET state='rolled_back',rolled_back_at=CURRENT_TIMESTAMP WHERE id=? AND actor_id=? AND state='applied'",id,actor)
	if err==nil{_,err=tx.ExecContext(ctx,"UPDATE operation_journal SET state='committed',completed_at=CURRENT_TIMESTAMP,before_content=NULL,intended_content=NULL WHERE id=? AND state='prepared'",jid)}
	if err==nil{_,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'operation.rollback',?,'success')",actor,path)}
	if err!=nil{return fmt.Errorf("rollback applied; journal %s requires recovery: %w",jid,err)}
	return tx.Commit()
}

// Recover reconciles prepared intents after a process or host crash. Ambiguous
// files are never overwritten; they are quarantined for an operator decision.
func(e *Engine)Recover(ctx context.Context)error{
	var unresolved int
	if err:=e.Store.DB.QueryRowContext(ctx,"SELECT count(*) FROM operation_journal WHERE state='recovery_required'").Scan(&unresolved);err!=nil{return err}
	if unresolved>0{return fmt.Errorf("%d operation journal entries require manual recovery",unresolved)}
	rows,err:=e.Store.DB.QueryContext(ctx,"SELECT id,actor_id,operation_id,operation_kind,target_path,before_content,before_exists,before_sha256,intended_content,intended_exists,intended_sha256 FROM operation_journal WHERE state='prepared' ORDER BY created_at,id")
	if err!=nil{return err}
	type item struct{id string;actor int64;op,kind,path string;before,intended []byte;be,ie int;bs,is string}
	var items []item
	for rows.Next(){var x item;if err=rows.Scan(&x.id,&x.actor,&x.op,&x.kind,&x.path,&x.before,&x.be,&x.bs,&x.intended,&x.ie,&x.is);err!=nil{rows.Close();return err};items=append(items,x)}
	if err=rows.Err();err!=nil{rows.Close();return err};rows.Close()
	for _,x:=range items{
		parent,name,openErr:=e.parentFD(x.path);if openErr!=nil{_,_=e.Store.DB.ExecContext(ctx,"UPDATE operation_journal SET state='recovery_required' WHERE id=?",x.id);return fmt.Errorf("journal %s needs manual recovery: %w",x.id,openErr)}
		current,found,readErr:=readAt(parent,name);_ = unix.Close(parent);if readErr!=nil{_,_=e.Store.DB.ExecContext(ctx,"UPDATE operation_journal SET state='recovery_required' WHERE id=?",x.id);return fmt.Errorf("journal %s needs manual recovery: %w",x.id,readErr)}
		matchesIntended:=found==(x.ie!=0)&&digest(current)==x.is
		matchesBefore:=found==(x.be!=0)&&digest(current)==x.bs
		if matchesIntended{
			tx,er:=e.Store.DB.BeginTx(ctx,nil);if er!=nil{return er}
			if x.kind=="apply"{_,er=tx.ExecContext(ctx,`INSERT OR IGNORE INTO operation_runs(id,actor_id,operation_type,target_path,before_content,before_exists,after_sha256,state) VALUES(?,?,'managed-file.replace',?,?,?,?, 'applied')`,x.op,x.actor,x.path,x.before,x.be,x.is)}else{
				var res sql.Result
				res,er=tx.ExecContext(ctx,"UPDATE operation_runs SET state='rolled_back',rolled_back_at=CURRENT_TIMESTAMP WHERE id=? AND state='applied'",x.op)
				if er==nil{var n int64;n,er=res.RowsAffected();if er==nil&&n!=1{er=fmt.Errorf("rollback journal references an operation that is not applied")}}
			}
			if er==nil{_,er=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,?,?,'recovered')",x.actor,"operation.recovered_"+x.kind,x.path)}
			if er==nil{_,er=tx.ExecContext(ctx,"UPDATE operation_journal SET state='committed',completed_at=CURRENT_TIMESTAMP,before_content=NULL,intended_content=NULL WHERE id=?",x.id)}
			if er==nil{er=tx.Commit()}else{_ = tx.Rollback()};if er!=nil{return er}
		}else if matchesBefore{
			tx,er:=e.Store.DB.BeginTx(ctx,nil);if er!=nil{return er}
			_,er=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'operation.recovery_aborted',?,'aborted')",x.actor,x.path)
			if er==nil{_,er=tx.ExecContext(ctx,"UPDATE operation_journal SET state='aborted',completed_at=CURRENT_TIMESTAMP,before_content=NULL,intended_content=NULL WHERE id=?",x.id)}
			if er==nil{er=tx.Commit()}else{_ = tx.Rollback()}
			if er!=nil{return er}
		}else{
			_,_=e.Store.DB.ExecContext(ctx,"UPDATE operation_journal SET state='recovery_required' WHERE id=?",x.id)
			return fmt.Errorf("journal %s target matches neither before nor intended content; manual recovery required",x.id)
		}
	}
	return nil
}
