package main

import (
	"context"
	"errors"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/httpapi"
	"github.com/Kitua2100/Modern-script/internal/operations"
	"github.com/Kitua2100/Modern-script/internal/store"
)

func main(){
	logger:=slog.New(slog.NewJSONHandler(os.Stdout,nil))
	dbPath:=databasePath()
	db,err:=store.Open(dbPath);if err!=nil{logger.Error("database initialization failed","error",err);os.Exit(1)};defer db.Close()
	key,err:=auth.LoadOrCreateKey(filepath.Join(filepath.Dir(dbPath),"mfa.key"));if err!=nil{logger.Error("MFA key initialization failed","error",err);os.Exit(1)}
	service:=&auth.Service{Store:db,MFAKey:key}
	root:=strings.TrimSpace(os.Getenv("MODERN_SCRIPT_MANAGED_ROOT"))
	var engine *operations.Engine
	if root!=""{helperSocket:=strings.TrimSpace(os.Getenv("MODERN_SCRIPT_HELPER_SOCKET"));if helperSocket==""{logger.Error("managed operations require the isolated privileged helper socket");os.Exit(1)};engine=&operations.Engine{Store:db,Root:root,HelperSocket:helperSocket};if err=engine.Recover(context.Background());err!=nil{logger.Error("operation journal recovery failed; refusing to start","error",err);os.Exit(1)}}
	secure:=strings.ToLower(os.Getenv("MODERN_SCRIPT_COOKIE_SECURE"))!="false"
	requireMFA:=strings.ToLower(os.Getenv("MODERN_SCRIPT_REQUIRE_MFA"))!="false"
	handler:=httpapi.NewServer(httpapi.Config{Auth:service,Operations:engine,LoginLimiter:auth.NewLoginLimiter(db),SecureCookies:secure,RequireMFA:requireMFA}).Handler()
	addr:=os.Getenv("MODERN_SCRIPT_API_ADDR");if addr==""{addr="127.0.0.1:8788"}
	listener,err:=net.Listen("tcp",addr);if err!=nil{logger.Error("API listener failed","error",err);os.Exit(1)}
	server:=&http.Server{Handler:handler,ReadHeaderTimeout:5*time.Second,ReadTimeout:10*time.Second,WriteTimeout:20*time.Second,IdleTimeout:60*time.Second,MaxHeaderBytes:16*1024}
	errCh:=make(chan error,1);go func(){logger.Info("Modern Script API listening","address",listener.Addr().String());if e:=server.Serve(listener);e!=nil&&!errors.Is(e,http.ErrServerClosed){errCh<-e}}()
	ctx,stop:=signal.NotifyContext(context.Background(),os.Interrupt,syscall.SIGTERM);defer stop()
	select{case<-ctx.Done():shutdown,cancel:=context.WithTimeout(context.Background(),10*time.Second);defer cancel();if e:=server.Shutdown(shutdown);e!=nil{logger.Error("API shutdown failed","error",e);os.Exit(1)}
	case e:=<-errCh:logger.Error("API server failed","error",e);os.Exit(1)}
}
func databasePath()string{p:=strings.TrimSpace(os.Getenv("MODERN_SCRIPT_DB"));if p!=""{return p};home,err:=os.UserHomeDir();if err!=nil{return ""};return filepath.Join(home,".local","share","modern-script","modern-script.db")}
