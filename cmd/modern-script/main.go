package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/operations"
	"github.com/Kitua2100/Modern-script/internal/platform"
	"github.com/Kitua2100/Modern-script/internal/store"
	"golang.org/x/term"
)

func main() { if err := run(os.Args[1:]); err != nil { fmt.Fprintln(os.Stderr, "error:", err); os.Exit(1) } }

func run(args []string) error {
	if len(args)==0 { return usage() }
	ctx:=context.Background()
	switch args[0] {
	case "version":
		fmt.Println("Modern Script pre-alpha"); return nil
	case "host":
		h,err:=platform.Detect(); if err!=nil{return err}
		fmt.Printf("OS: %s\nVersion: %s\nArchitecture: %s\nSupported: %t\n",h.PrettyName,h.VersionID,h.Architecture,h.Supported); return nil
	case "db":
		if len(args)<2||args[1]!="migrate"{return usage()}
		db,err:=openStore();if err!=nil{return err};defer db.Close()
		fmt.Println("Database migrations are current.");return nil
	case "admin":
		if len(args)<2{return usage()}
		db,err:=openStore();if err!=nil{return err};defer db.Close()
		svc,err:=newAuthService(db);if err!=nil{return err}
		switch args[1] {
		case "bootstrap":
			fmt.Print("Administrator username: ");var username string
			if _,err=fmt.Scanln(&username);err!=nil{return err}
			fmt.Print("Password (input hidden): ");password,readErr:=term.ReadPassword(int(os.Stdin.Fd()));fmt.Println();if readErr!=nil{return readErr}
			a,err:=svc.CreateFirstAdministrator(ctx,username,string(password));if err!=nil{return err}
			fmt.Printf("Created administrator %q (role: %s).\n",a.Username,a.Role);return nil
		case "login":
			fmt.Print("Username: ");var username string
			if _,err=fmt.Scanln(&username);err!=nil{return err}
			fmt.Print("Password (input hidden): ");password,readErr:=term.ReadPassword(int(os.Stdin.Fd()));fmt.Println();if readErr!=nil{return readErr}
			fmt.Print("Authenticator code (leave blank if MFA is not enabled): ");var otp string;_,_ = fmt.Scanln(&otp)
			fmt.Print("One-time recovery code (if needed): ");var recovery string;_,_ = fmt.Scanln(&recovery)
			a,session,err:=svc.AuthenticateWithFactors(ctx,username,string(password),strings.TrimSpace(otp),strings.TrimSpace(recovery));if err!=nil{return err}
			fmt.Printf("Authenticated as %s (%s). Session expires %s UTC.\n",a.Username,a.Role,session.ExpiresAt.Format("2006-01-02 15:04:05"))
			fmt.Println("Set MODERN_SCRIPT_TOKEN to this session token for subsequent CLI commands:")
			fmt.Println(session.Token);return nil
		case "reset-password":
			fmt.Print("Administrator username: ");var username string;if _,err=fmt.Scanln(&username);err!=nil{return err}
			fmt.Print("New password (input hidden): ");password,readErr:=term.ReadPassword(int(os.Stdin.Fd()));fmt.Println();if readErr!=nil{return readErr}
			if err=svc.ResetPasswordLocal(ctx,username,string(password));err!=nil{return err};fmt.Println("Password reset. All existing sessions for this administrator were revoked.");return nil
		default:return usage()
		}
	case "operation":
		if len(args)<2{return usage()}
		db,err:=openStore();if err!=nil{return err};defer db.Close()
		svc,err:=newAuthService(db);if err!=nil{return err}
		actor,err:=svc.AuthenticateSession(ctx,os.Getenv("MODERN_SCRIPT_TOKEN"));if err!=nil{return fmt.Errorf("login first with 'admin login' and set MODERN_SCRIPT_TOKEN: %w",err)}
		root:=os.Getenv("MODERN_SCRIPT_MANAGED_ROOT");if root==""{return fmt.Errorf("MODERN_SCRIPT_MANAGED_ROOT must point to a dedicated, non-system managed directory")}
		engine:=operations.Engine{Store:db,Root:root}
		switch args[1] {
		case "plan","apply":
			fs:=flag.NewFlagSet("operation "+args[1],flag.ContinueOnError)
			path:=fs.String("path","","relative target path under managed root")
			contentFile:=fs.String("content-file","","file containing replacement content")
			confirm:=fs.Bool("confirm",false,"confirm this exact planned operation")
			if err=fs.Parse(args[2:]);err!=nil{return err}
			if *path==""||*contentFile==""{return fmt.Errorf("--path and --content-file are required")}
			permission:="operation.plan";if args[1]=="apply"{permission="operation.apply"}
			if err=svc.Authorize(actor,permission);err!=nil{return err}
			body,err:=os.ReadFile(*contentFile);if err!=nil{return err}
			req:=operations.Request{Type:"managed-file.replace",Path:*path,Content:body}
			plan,err:=engine.Plan(ctx,req);if err!=nil{return err}
			fmt.Printf("Operation: %s\nTarget: %s\nExists: %t\nCurrent SHA-256: %s\nProposed SHA-256: %s\nBytes: %d\n",plan.Type,plan.Path,plan.Exists,plan.CurrentSHA256,plan.ProposedSHA256,plan.Bytes)
			if args[1]=="plan"{fmt.Println("Dry run only; no files were changed.");return nil}
			if !*confirm{return fmt.Errorf("no changes made: rerun with --confirm after reviewing the plan")}
			req.ExpectedPath=plan.Path
			req.ExpectedCurrentSHA256=plan.CurrentSHA256
			req.ExpectedProposedSHA256=plan.ProposedSHA256
			id,err:=engine.Apply(ctx,actor.ID,req,true);if err!=nil{return err};fmt.Println("Applied operation ID:",id);return nil
		case "rollback":
			fs:=flag.NewFlagSet("operation rollback",flag.ContinueOnError);id:=fs.String("id","","operation ID")
			if err=fs.Parse(args[2:]);err!=nil{return err};if *id==""{return fmt.Errorf("--id is required")}
			if err=svc.Authorize(actor,"operation.rollback");err!=nil{return err}
			if err=engine.Rollback(ctx,actor.ID,*id);err!=nil{return err};fmt.Println("Rollback completed.");return nil
		default:return usage()
		}
	default:return usage()
	}
}

func newAuthService(db *store.Store)(*auth.Service,error){p:=os.Getenv("MODERN_SCRIPT_DB");if p==""{home,err:=os.UserHomeDir();if err!=nil{return nil,err};p=filepath.Join(home,".local","share","modern-script","modern-script.db")};key,err:=auth.LoadOrCreateKey(filepath.Join(filepath.Dir(p),"mfa.key"));if err!=nil{return nil,err};return &auth.Service{Store:db,MFAKey:key},nil}

func openStore()(*store.Store,error){p:=os.Getenv("MODERN_SCRIPT_DB");if p==""{home,err:=os.UserHomeDir();if err!=nil{return nil,err};p=filepath.Join(home,".local","share","modern-script","modern-script.db")};if strings.TrimSpace(p)==""{return nil,fmt.Errorf("database path is empty")};return store.Open(p)}
func usage()error{fmt.Fprint(os.Stderr,`Modern Script CLI
Usage:
  modern-script version
  modern-script host
  modern-script db migrate
  modern-script admin bootstrap|login|reset-password
  modern-script operation plan --path RELATIVE --content-file FILE
  modern-script operation apply --path RELATIVE --content-file FILE --confirm
  modern-script operation rollback --id OPERATION_ID

Environment:
  MODERN_SCRIPT_DB                 SQLite database path
  MODERN_SCRIPT_TOKEN              opaque session token from 'admin login'
  MODERN_SCRIPT_MANAGED_ROOT       dedicated directory managed by typed operations
`);return fmt.Errorf("invalid command")}
