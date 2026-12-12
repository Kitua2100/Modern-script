package operations

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/Kitua2100/Modern-script/internal/store"
)

type Request struct { Type, Path string; Content []byte; ExpectedPath string; ExpectedCurrentSHA256, ExpectedProposedSHA256 string }
type Plan struct {
	Type string `json:"type"`
	Path string `json:"path"`
	Exists bool `json:"exists"`
	CurrentSHA256 string `json:"current_sha256"`
	ProposedSHA256 string `json:"proposed_sha256"`
	Bytes int `json:"bytes"`
}
type Engine struct { Store *store.Store; Root string }

func (e *Engine) cleanPath(path string) (string,error) {
	if e.Root=="" { return "",fmt.Errorf("operation root is not configured") }
	if filepath.IsAbs(path)||path=="" { return "",fmt.Errorf("path must be a non-empty relative path") }
	clean:=filepath.Clean(path)
	if clean=="."||clean==".."||strings.HasPrefix(clean,".."+string(os.PathSeparator)) { return "",fmt.Errorf("path escapes managed root") }
	root,err:=filepath.Abs(e.Root);if err!=nil{return "",err}
	rootInfo,err:=os.Lstat(root);if err!=nil{return "",fmt.Errorf("managed root must exist: %w",err)}
	if rootInfo.Mode()&os.ModeSymlink!=0||!rootInfo.IsDir(){return "",fmt.Errorf("managed root must be a real directory, not a symlink")}
	target:=root
	parts:=strings.Split(clean,string(os.PathSeparator))
	for i,part:=range parts {
		target=filepath.Join(target,part)
		info,statErr:=os.Lstat(target)
		if os.IsNotExist(statErr){continue}
		if statErr!=nil{return "",statErr}
		if info.Mode()&os.ModeSymlink!=0{return "",fmt.Errorf("symlink components are not allowed")}
		if i<len(parts)-1&&!info.IsDir(){return "",fmt.Errorf("parent path component is not a directory")}
	}
	rel,err:=filepath.Rel(root,target)
	if err!=nil||rel==".."||strings.HasPrefix(rel,".."+string(os.PathSeparator)){return "",fmt.Errorf("path escapes managed root")}
	return target,nil
}

func digest(b []byte)string{x:=sha256.Sum256(b);return hex.EncodeToString(x[:])}
func(e *Engine)Plan(_ context.Context,r Request)(Plan,error){
	if r.Type!="managed-file.replace"{return Plan{},fmt.Errorf("unsupported operation type %q",r.Type)}
	if len(r.Content)>1024*1024{return Plan{},fmt.Errorf("content exceeds 1 MiB limit")}
	target,err:=e.cleanPath(r.Path);if err!=nil{return Plan{},err}
	info,err:=os.Lstat(target);exists:=err==nil
	if err!=nil&&!os.IsNotExist(err){return Plan{},err}
	if exists&&!info.Mode().IsRegular(){return Plan{},fmt.Errorf("target must be a regular file")}
	var current []byte;if exists{current,err=os.ReadFile(target);if err!=nil{return Plan{},err}}
	return Plan{Type:r.Type,Path:r.Path,Exists:exists,CurrentSHA256:digest(current),ProposedSHA256:digest(r.Content),Bytes:len(r.Content)},nil
}
func(e *Engine)Apply(ctx context.Context,actor int64,r Request,confirmed bool)(string,error){
	if !confirmed{return "",fmt.Errorf("explicit confirmation is required")}
	if r.ExpectedPath==""||r.ExpectedPath!=r.Path{return "",fmt.Errorf("the reviewed target path is required and must not change")}
	if r.ExpectedCurrentSHA256==""||r.ExpectedProposedSHA256==""{return "",fmt.Errorf("the reviewed current and proposed SHA-256 values are required")}
	p,err:=e.Plan(ctx,r);if err!=nil{return "",err}
	if p.CurrentSHA256!=r.ExpectedCurrentSHA256||p.ProposedSHA256!=r.ExpectedProposedSHA256{return "",fmt.Errorf("target or proposed content changed since the dry-run plan; create and review a new plan")}
	target,err:=e.cleanPath(r.Path);if err!=nil{return "",err}
	var before []byte
	info,statErr:=os.Lstat(target)
	if p.Exists {
		if statErr!=nil||!info.Mode().IsRegular(){return "",fmt.Errorf("target changed since the dry-run plan")}
		before,err=os.ReadFile(target);if err!=nil{return "",err};if digest(before)!=r.ExpectedCurrentSHA256{return "",fmt.Errorf("target changed since the dry-run plan")}
	} else if statErr==nil||!os.IsNotExist(statErr){return "",fmt.Errorf("target appeared or changed since the dry-run plan")}
	if err=os.MkdirAll(filepath.Dir(target),0700);err!=nil{return "",err}
	tmp,err:=os.CreateTemp(filepath.Dir(target),".modern-script-*");if err!=nil{return "",err}
	name:=tmp.Name();defer os.Remove(name)
	if err=tmp.Chmod(0600);err==nil{_,err=tmp.Write(r.Content)}
	if closeErr:=tmp.Close();err==nil{err=closeErr};if err!=nil{return "",err}
	if err=os.Rename(name,target);err!=nil{return "",err}
	idBytes:=make([]byte,16);if _,err=rand.Read(idBytes);err!=nil{return "",err};id:=hex.EncodeToString(idBytes)
	_,err=e.Store.DB.ExecContext(ctx,`INSERT INTO operation_runs(id,actor_id,operation_type,target_path,before_content,before_exists,after_sha256,state) VALUES(?,?,?,?,?,?,?,'applied')`,id,actor,r.Type,r.Path,before,p.Exists,digest(r.Content))
	if err!=nil{if p.Exists{_ = os.WriteFile(target,before,0600)}else{_ = os.Remove(target)};return "",err}
	_,_=e.Store.DB.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'operation.apply',?,'success')",actor,r.Type+":"+r.Path)
	return id,nil
}
func(e *Engine)Rollback(ctx context.Context,actor int64,id string)error{
	var path string;var before []byte;var exists int;var after,state string
	err:=e.Store.DB.QueryRowContext(ctx,"SELECT target_path,before_content,before_exists,after_sha256,state FROM operation_runs WHERE id=? AND actor_id=?",id,actor).Scan(&path,&before,&exists,&after,&state)
	if err!=nil{return err};if state!="applied"{return fmt.Errorf("operation is not in applied state")}
	target,err:=e.cleanPath(path);if err!=nil{return err}
	info,err:=os.Lstat(target);if err!=nil{return err};if !info.Mode().IsRegular(){return fmt.Errorf("rollback refused: target is not a regular file")}
	current,err:=os.ReadFile(target);if err!=nil{return err};if digest(current)!=after{return fmt.Errorf("rollback refused: target changed after operation")}
	if exists != 0{err=os.WriteFile(target,before,0600)}else{err=os.Remove(target)};if err!=nil{return err}
	_,err=e.Store.DB.ExecContext(ctx,"UPDATE operation_runs SET state='rolled_back',rolled_back_at=CURRENT_TIMESTAMP WHERE id=? AND state='applied'",id);if err!=nil{return err}
	_,_=e.Store.DB.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'operation.rollback',?,'success')",actor,path)
	return nil
}
