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
	id,err:=eng.Apply(context.Background(),actor,r,true);if err!=nil{t.Fatal(err)}
	if err=os.WriteFile(filepath.Join(eng.Root,"a"),[]byte("tampered"),0600);err!=nil{t.Fatal(err)}
	if err=eng.Rollback(context.Background(),actor,id);err==nil{t.Fatal("rollback overwrote external change")}
}
