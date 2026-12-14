package operations

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/store"
)

func testEngine(t *testing.T)(*Engine,int64){
	t.Helper()
	root:=t.TempDir()
	db,err:=store.Open(filepath.Join(t.TempDir(),"test.db"));if err!=nil{t.Fatal(err)}
	t.Cleanup(func(){_ = db.Close()})
	admin,err:=(&auth.Service{Store:db}).CreateFirstAdministrator(context.Background(),"testadmin","a secure test password for modern script");if err!=nil{t.Fatal(err)}
	return &Engine{Store:db,Root:root},admin.ID
}
func TestPlanApplyRollback(t *testing.T){
	eng,actor:=testEngine(t)
	if err:=os.Mkdir(filepath.Join(eng.Root,"cfg"),0700);err!=nil{t.Fatal(err)}
	r:=Request{Type:"managed-file.replace",Path:"cfg/test.conf",Content:[]byte("new")}
	p,err:=eng.Plan(context.Background(),r);if err!=nil||p.Exists{t.Fatalf("plan=%+v err=%v",p,err)}
	r.ExpectedPath=p.Path;r.ExpectedCurrentSHA256=p.CurrentSHA256;r.ExpectedProposedSHA256=p.ProposedSHA256
	if _,err=eng.Apply(context.Background(),actor,r,false);err==nil{t.Fatal("missing confirmation accepted")}
	id,err:=eng.Apply(context.Background(),actor,r,true);if err!=nil{t.Fatal(err)}
	target:=filepath.Join(eng.Root,"cfg/test.conf")
	b,err:=os.ReadFile(target);if err!=nil||string(b)!="new"{t.Fatalf("read=%q err=%v",b,err)}
	if err=eng.Rollback(context.Background(),actor,id);err!=nil{t.Fatal(err)}
	if _,err=os.Stat(target);!os.IsNotExist(err){t.Fatalf("file remains: %v",err)}
}
func TestRejectUnsafeRequests(t *testing.T){
	eng,_:=testEngine(t)
	if _,err:=eng.Plan(context.Background(),Request{Type:"shell.exec",Path:"x"});err==nil{t.Fatal("unknown op accepted")}
	if _,err:=eng.Plan(context.Background(),Request{Type:"managed-file.replace",Path:"../escape"});err==nil{t.Fatal("path escape accepted")}
}
func TestRollbackDoesNotOverwriteExternalChanges(t *testing.T){
	eng,actor:=testEngine(t)
	r:=Request{Type:"managed-file.replace",Path:"a",Content:[]byte("one")}
	p,err:=eng.Plan(context.Background(),r);if err!=nil{t.Fatal(err)};r.ExpectedPath=p.Path;r.ExpectedCurrentSHA256=p.CurrentSHA256;r.ExpectedProposedSHA256=p.ProposedSHA256
	id,err:=eng.Apply(context.Background(),actor,r,true);if err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(eng.Root,"a"),[]byte("tampered"),0600);err!=nil{t.Fatal(err)}
	if err=eng.Rollback(context.Background(),actor,id);err==nil{t.Fatal("rollback overwrote external change")}
}

func TestApplyRejectsChangesSinceDryRun(t *testing.T){
	eng,actor:=testEngine(t);target:=filepath.Join(eng.Root,"existing.conf")
	if err:=os.WriteFile(target,[]byte("original"),0600);err!=nil{t.Fatal(err)}
	r:=Request{Type:"managed-file.replace",Path:"existing.conf",Content:[]byte("proposed")}
	p,err:=eng.Plan(context.Background(),r);if err!=nil{t.Fatal(err)}
	r.ExpectedPath=p.Path;r.ExpectedCurrentSHA256=p.CurrentSHA256;r.ExpectedProposedSHA256=p.ProposedSHA256
	if err=os.WriteFile(target,[]byte("changed by another process"),0600);err!=nil{t.Fatal(err)}
	if _,err=eng.Apply(context.Background(),actor,r,true);err==nil{t.Fatal("stale dry-run plan was applied")}
	b,err:=os.ReadFile(target);if err!=nil||string(b)!="changed by another process"{t.Fatalf("external change overwritten: %q err=%v",b,err)}
}

func TestApplyRejectsContentChangedAfterPlan(t *testing.T){
	eng,actor:=testEngine(t)
	r:=Request{Type:"managed-file.replace",Path:"new.conf",Content:[]byte("reviewed content")}
	p,err:=eng.Plan(context.Background(),r);if err!=nil{t.Fatal(err)}
	r.ExpectedPath=p.Path;r.ExpectedCurrentSHA256=p.CurrentSHA256;r.ExpectedProposedSHA256=p.ProposedSHA256
	r.Content=[]byte("different content after review")
	if _,err=eng.Apply(context.Background(),actor,r,true);err==nil{t.Fatal("unreviewed content was applied")}
	if _,err=os.Stat(filepath.Join(eng.Root,"new.conf"));!os.IsNotExist(err){t.Fatalf("file was created despite stale proposed hash: %v",err)}
}

func TestRejectSymlinkParentAndTarget(t *testing.T){
	eng,_:=testEngine(t)
	outside:=t.TempDir()
	if err:=os.WriteFile(filepath.Join(outside,"secret"),[]byte("keep"),0600);err!=nil{t.Fatal(err)}
	if err:=os.Symlink(outside,filepath.Join(eng.Root,"linked"));err!=nil{t.Fatal(err)}
	if _,err:=eng.Plan(context.Background(),Request{Type:"managed-file.replace",Path:"linked/secret",Content:[]byte("bad")});err==nil{t.Fatal("symlink parent accepted")}
	if err:=os.Symlink(filepath.Join(outside,"secret"),filepath.Join(eng.Root,"target"));err!=nil{t.Fatal(err)}
	if _,err:=eng.Plan(context.Background(),Request{Type:"managed-file.replace",Path:"target",Content:[]byte("bad")});err==nil{t.Fatal("symlink target accepted")}
	b,err:=os.ReadFile(filepath.Join(outside,"secret"));if err!=nil||string(b)!="keep"{t.Fatalf("outside file changed: %q %v",b,err)}
}
func TestRecoverCompletesPreparedApplyAfterCrash(t *testing.T){
	eng,actor:=testEngine(t)
	id,_:=randomID();jid,_:=randomID();ctx:=context.Background()
	before:=[]byte("old");intended:=[]byte("new")
	if err:=os.WriteFile(filepath.Join(eng.Root,"config"),before,0600);err!=nil{t.Fatal(err)}
	if err:=journalInsert(ctx,eng.Store,jid,actor,id,"apply","config",before,true,intended,true);err!=nil{t.Fatal(err)}
	if err:=os.WriteFile(filepath.Join(eng.Root,"config"),intended,0600);err!=nil{t.Fatal(err)}
	if err:=eng.Recover(ctx);err!=nil{t.Fatal(err)}
	var state string
	if err:=eng.Store.DB.QueryRow("SELECT state FROM operation_runs WHERE id=?",id).Scan(&state);err!=nil{t.Fatal(err)}
	if state!="applied"{t.Fatalf("recovered operation state=%q",state)}
	if err:=eng.Store.DB.QueryRow("SELECT state FROM operation_journal WHERE id=?",jid).Scan(&state);err!=nil{t.Fatal(err)}
	if state!="committed"{t.Fatalf("journal state=%q",state)}
}
func TestRecoverQuarantinesAmbiguousTarget(t *testing.T){
	eng,actor:=testEngine(t);id,_:=randomID();jid,_:=randomID();ctx:=context.Background()
	if err:=journalInsert(ctx,eng.Store,jid,actor,id,"apply","ambiguous",[]byte("before"),true,[]byte("after"),true);err!=nil{t.Fatal(err)}
	if err:=os.WriteFile(filepath.Join(eng.Root,"ambiguous"),[]byte("unexpected"),0600);err!=nil{t.Fatal(err)}
	if err:=eng.Recover(ctx);err==nil{t.Fatal("ambiguous journal was silently accepted")}
	var state string
	if err:=eng.Store.DB.QueryRow("SELECT state FROM operation_journal WHERE id=?",jid).Scan(&state);err!=nil{t.Fatal(err)}
	if state!="recovery_required"{t.Fatalf("journal state=%q",state)}
}

func TestRecoverCompletesPreparedRollbackAfterCrash(t *testing.T) {
	eng,actor:=testEngine(t)
	ctx:=context.Background()
	target:=filepath.Join(eng.Root,"rollback.conf")
	if err:=os.WriteFile(target,[]byte("before"),0600);err!=nil{t.Fatal(err)}
	req:=Request{Type:"managed-file.replace",Path:"rollback.conf",Content:[]byte("after")}
	plan,err:=eng.Plan(ctx,req);if err!=nil{t.Fatal(err)}
	req.ExpectedPath=plan.Path;req.ExpectedCurrentSHA256=plan.CurrentSHA256;req.ExpectedProposedSHA256=plan.ProposedSHA256
	opID,err:=eng.Apply(ctx,actor,req,true);if err!=nil{t.Fatal(err)}
	journalID,err:=randomID();if err!=nil{t.Fatal(err)}
	if err=journalInsert(ctx,eng.Store,journalID,actor,opID,"rollback","rollback.conf",[]byte("after"),true,[]byte("before"),true);err!=nil{t.Fatal(err)}
	if err=os.WriteFile(target,[]byte("before"),0600);err!=nil{t.Fatal(err)}
	if err=eng.Recover(ctx);err!=nil{t.Fatal(err)}
	var state string
	if err=eng.Store.DB.QueryRow("SELECT state FROM operation_runs WHERE id=?",opID).Scan(&state);err!=nil{t.Fatal(err)}
	if state!="rolled_back"{t.Fatalf("operation state=%q",state)}
	if err=eng.Store.DB.QueryRow("SELECT state FROM operation_journal WHERE id=?",journalID).Scan(&state);err!=nil{t.Fatal(err)}
	if state!="committed"{t.Fatalf("journal state=%q",state)}
}
