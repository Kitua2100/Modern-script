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
	r:=Request{Type:"managed-file.replace",Path:"cfg/test.conf",Content:[]byte("new")}
	p,err:=eng.Plan(context.Background(),r);if err!=nil||p.Exists{t.Fatalf("plan=%+v err=%v",p,err)}
	r.ExpectedPath=p.Path;r.ExpectedPath=p.Path;r.ExpectedCurrentSHA256=p.CurrentSHA256;r.ExpectedProposedSHA256=p.ProposedSHA256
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
