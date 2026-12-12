package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/httpapi"
	"github.com/Kitua2100/Modern-script/internal/store"
)

func main() {
	logger:=slog.New(slog.NewJSONHandler(os.Stdout,nil))
	db,err:=openStore()
	if err!=nil { logger.Error("database initialization failed","error",err);os.Exit(1) }
	defer db.Close()
	service:=&auth.Service{Store:db}
	addr:=os.Getenv("MODERN_SCRIPT_API_ADDR")
	if addr=="" { addr="127.0.0.1:8788" }
	server:=&http.Server{Addr:addr,Handler:httpapi.NewMuxWithAuth(service),ReadHeaderTimeout:5*time.Second,ReadTimeout:10*time.Second,WriteTimeout:15*time.Second,IdleTimeout:60*time.Second}
	listener,err:=net.Listen("tcp",addr)
	if err!=nil { logger.Error("API listener failed","error",err);os.Exit(1) }
	errCh:=make(chan error,1)
	go func(){logger.Info("Modern Script API listening","address",listener.Addr().String());if err:=server.Serve(listener);err!=nil&&!errors.Is(err,http.ErrServerClosed){errCh<-err}}()
	ctx,stop:=signal.NotifyContext(context.Background(),os.Interrupt,syscall.SIGTERM);defer stop()
	select {
	case <-ctx.Done():
		shutdownCtx,cancel:=context.WithTimeout(context.Background(),10*time.Second);defer cancel()
		if err:=server.Shutdown(shutdownCtx);err!=nil{logger.Error("API shutdown failed","error",err);os.Exit(1)}
	case err:=<-errCh:
		logger.Error("API server failed","error",err);os.Exit(1)
	}
}
func openStore()(*store.Store,error){
	path:=os.Getenv("MODERN_SCRIPT_DB")
	if path=="" { home,err:=os.UserHomeDir();if err!=nil{return nil,err};path=filepath.Join(home,".local","share","modern-script","modern-script.db") }
	if path=="" { return nil,fmt.Errorf("database path is empty") }
	return store.Open(path)
}
