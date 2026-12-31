package privhelper

import (
	"context"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"syscall"
	"time"
)

func TestRootHelperProtocolAndFileAuthorization(t *testing.T) {
	if os.Geteuid()!=0 { t.Skip("root-owned helper integration test requires root; Debian container matrix runs this test as root") }
	gid:=os.Getgid()
	root:=t.TempDir()
	if err:=os.Chown(root,0,gid);err!=nil{t.Fatal(err)}
	if err:=os.Chmod(root,0750);err!=nil{t.Fatal(err)}
	socketDir:=t.TempDir()
	if err:=os.Chown(socketDir,0,gid);err!=nil{t.Fatal(err)}
	if err:=os.Chmod(socketDir,0750);err!=nil{t.Fatal(err)}
	socket:=filepath.Join(socketDir,"helper.sock")
	ctx,cancel:=context.WithCancel(context.Background())
	done:=make(chan error,1)
	s:=&Server{Socket:socket,Root:root,AllowedUID:uint32(os.Getuid()),AllowedGID:gid}
	go func(){done<-s.Serve(ctx)}()
	deadline:=time.Now().Add(3*time.Second)
	for {
		if _,err:=os.Stat(socket);err==nil{break}
		if time.Now().After(deadline){cancel();t.Fatal("helper socket did not become ready")}
		time.Sleep(10*time.Millisecond)
	}
	defer func(){cancel();select{case err:=<-done:if err!=nil{t.Errorf("helper server: %v",err)};case <-time.After(2*time.Second):t.Error("helper did not stop")}}()

	empty:=sha256.Sum256(nil)
	req:=Request{Version:1,Action:"replace",Path:"config.conf",ExpectedExists:false,ExpectedSHA256:fmt.Sprintf("%x",empty),Content:[]byte("safe")}
	if err:=Apply(ctx,socket,req);err!=nil{t.Fatalf("replace through helper: %v",err)}
	path:=filepath.Join(root,"config.conf")
	got,err:=os.ReadFile(path);if err!=nil||string(got)!="safe"{t.Fatalf("content=%q err=%v",got,err)}
	info,err:=os.Stat(path);if err!=nil{t.Fatal(err)}
	if info.Mode().Perm()!=0640{t.Fatalf("file mode=%o, want 0640",info.Mode().Perm())}
	if st,ok:=info.Sys().(*syscall.Stat_t);!ok||int(st.Gid)!=gid{t.Fatalf("managed file group does not match helper API group")}

	sum:=sha256.Sum256([]byte("safe"))
	stale:=req;stale.ExpectedExists=true;stale.ExpectedSHA256=fmt.Sprintf("%x",empty);stale.Content=[]byte("tampered")
	if err=Apply(ctx,socket,stale);err==nil{t.Fatal("stale content hash was accepted")}
	del:=Request{Version:1,Action:"delete",Path:"config.conf",ExpectedExists:true,ExpectedSHA256:fmt.Sprintf("%x",sum)}
	if err=Apply(ctx,socket,del);err!=nil{t.Fatalf("delete through helper: %v",err)}
	if _,err=os.Stat(path);!os.IsNotExist(err){t.Fatalf("target remains after delete: %v",err)}

	outside:=filepath.Join(t.TempDir(),"outside")
	if err=os.WriteFile(outside,[]byte("private"),0600);err!=nil{t.Fatal(err)}
	if err=os.Symlink(outside,filepath.Join(root,"escape"));err!=nil{t.Fatal(err)}
	escape:=Request{Version:1,Action:"replace",Path:"escape",ExpectedExists:true,ExpectedSHA256:fmt.Sprintf("%x",sha256.Sum256([]byte("private"))),Content:[]byte("bad")}
	if err=Apply(ctx,socket,escape);err==nil{t.Fatal("helper accepted a symlink target")}


	// A group-readable managed file must still be root-owned. A caller must
	// not be able to replace a file planted by another account in the group.
	ownedByOther := filepath.Join(root, "not-root-owned.conf")
	if err = os.WriteFile(ownedByOther, []byte("foreign"), 0640); err != nil {
		t.Fatal(err)
	}
	if err = os.Chown(ownedByOther, 65534, gid); err != nil {
		t.Fatal(err)
	}
	foreign := []byte("foreign")
	foreignHash := sha256.Sum256(foreign)
	foreignReq := Request{
		Version: 1, Action: "replace", Path: "not-root-owned.conf",
		ExpectedExists: true, ExpectedSHA256: fmt.Sprintf("%x", foreignHash),
		Content: []byte("overwrite"),
	}
	if err = Apply(ctx, socket, foreignReq); err == nil {
		t.Fatal("helper accepted a managed target not owned by root")
	}

	badSocket:=filepath.Join(socketDir,"wrong-peer.sock")
	badCtx,badCancel:=context.WithCancel(context.Background())
	badDone:=make(chan error,1)
	badServer:=&Server{Socket:badSocket,Root:root,AllowedUID:uint32(os.Getuid()+1),AllowedGID:gid}
	go func(){badDone<-badServer.Serve(badCtx)}()
	badDeadline:=time.Now().Add(3*time.Second)
	for { if _,err=os.Stat(badSocket);err==nil{break};if time.Now().After(badDeadline){badCancel();t.Fatal("second helper socket did not become ready")};time.Sleep(10*time.Millisecond) }
	if err=Apply(ctx,badSocket,req);err==nil{t.Fatal("helper accepted a peer with the wrong UID")}
	badCancel()
	select{case err=<-badDone:if err!=nil{t.Fatalf("second helper server: %v",err)};case <-time.After(2*time.Second):t.Fatal("second helper did not stop")}
}
