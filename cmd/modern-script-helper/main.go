package main

import (
	"context"
	"flag"
	"log"
	"os"
	"os/signal"
	"strconv"
	"syscall"

	"github.com/Kitua2100/Modern-script/internal/privhelper"
)

func main(){
	socket:=flag.String("socket","/run/modern-script/helper.sock","root-owned Unix socket path")
	root:=flag.String("root","","single managed directory; must be root-owned and not group/world writable")
	uid:=flag.Uint("allowed-uid",0,"only Unix UID permitted to call the helper")
	gid:=flag.Int("allowed-gid",991,"Unix group allowed to connect to the helper socket")
	flag.Parse()
	if *root==""||*uid==0{log.Fatal("root and a non-root allowed-uid are required")}
	if strconv.Itoa(int(*uid))=="0"{log.Fatal("root API clients are not permitted")}
	if os.Geteuid()!=0{log.Fatal("privileged helper must run as root")}
	ctx,stop:=signal.NotifyContext(context.Background(),os.Interrupt,syscall.SIGTERM);defer stop()
	s:=&privhelper.Server{Socket:*socket,Root:*root,AllowedUID:uint32(*uid),AllowedGID:*gid}
	if err:=s.Serve(ctx);err!=nil{log.Fatal(err)}
}
