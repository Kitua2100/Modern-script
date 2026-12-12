package auth

import (
	"context"
	"path/filepath"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/Kitua2100/Modern-script/internal/store"
)

func newSecurityService(t *testing.T)(*Service,int64){
	t.Helper();db,err:=store.Open(filepath.Join(t.TempDir(),"security.db"));if err!=nil{t.Fatal(err)};t.Cleanup(func(){_ = db.Close()})
	key:=make([]byte,32);for i:=range key{key[i]=byte(i+1)}
	s:=&Service{Store:db,MFAKey:key};a,err:=s.CreateFirstAdministrator(context.Background(),"securityadmin","a secure password for modern script 2026");if err!=nil{t.Fatal(err)};return s,a.ID
}
func TestMFARequiredForLoginAfterEnrollment(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	code,err:=totpCode(secret,time.Now().UTC());if err!=nil{t.Fatal(err)}
	if err=s.ConfirmMFA(ctx,id,code,s.MFAKey);err!=nil{t.Fatal(err)}
	if _,_,err=s.Authenticate(ctx,"securityadmin","a secure password for modern script 2026");err==nil{t.Fatal("login without MFA code succeeded")}
	if _,session,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",code);err!=nil||session.Token==""{t.Fatalf("MFA login failed: %v",err)}
}
func TestLocalPasswordRecoveryRevokesSessionsAndResetsMFA(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	code,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,code,s.MFAKey);err!=nil{t.Fatal(err)}
	_,session,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",code);if err!=nil{t.Fatal(err)}
	if err=s.ResetPasswordLocal(ctx,"securityadmin","a different secure password for recovery 2026");err!=nil{t.Fatal(err)}
	if _,err=s.AuthenticateSession(ctx,session.Token);err==nil{t.Fatal("password recovery did not revoke prior session")}
	if _,_,err=s.Authenticate(ctx,"securityadmin","a different secure password for recovery 2026");err!=nil{t.Fatalf("new password rejected: %v",err)}
	var enabled int;if err=s.Store.DB.QueryRow("SELECT mfa_enabled FROM administrators WHERE id=?",id).Scan(&enabled);err!=nil{t.Fatal(err)};if enabled!=0{t.Fatal("local recovery must reset MFA enrollment")}
}
func TestCannotRemoveLastAdministrator(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	if err:=s.SetAdministratorRole(ctx,id,id,"viewer");err==nil{t.Fatal("self demotion accepted")}
	if err:=s.SetAdministratorDisabled(ctx,id,id,true);err==nil{t.Fatal("self disable accepted")}
	if err:=s.SetAdministratorRole(ctx,id,id,"operator");err==nil{t.Fatal("last admin demotion accepted")}
}
func TestLoginLimiterBlocksAfterThreshold(t *testing.T){
	limiter:=NewLoginLimiter()
	req:=httptest.NewRequest("POST","http://example.test/login",nil)
	for i:=0;i<8;i++{if !limiter.Allow(req){t.Fatalf("blocked too early at %d",i)}}
	if limiter.Allow(req){t.Fatal("excess login attempt was allowed")}
}

func TestRecoveryCodesAreSingleUse(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	otp,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,otp,s.MFAKey);err!=nil{t.Fatal(err)}
	codes,err:=s.IssueRecoveryCodes(ctx,id,"a secure password for modern script 2026",otp);if err!=nil{t.Fatal(err)}
	if len(codes)!=10{t.Fatalf("got %d recovery codes",len(codes))}
	if _,_,err=s.AuthenticateWithFactors(ctx,"securityadmin","a secure password for modern script 2026","",codes[0]);err!=nil{t.Fatalf("first recovery login failed: %v",err)}
	if _,_,err=s.AuthenticateWithFactors(ctx,"securityadmin","a secure password for modern script 2026","",codes[0]);err==nil{t.Fatal("reused recovery code accepted")}
}
func TestPasswordChangeRevokesAllSessions(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	otp,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,otp,s.MFAKey);err!=nil{t.Fatal(err)}
	_,session,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",otp);if err!=nil{t.Fatal(err)}
	if err=s.ChangePassword(ctx,id,"a secure password for modern script 2026","a changed password for modern script 2026",otp);err!=nil{t.Fatal(err)}
	if _,err=s.AuthenticateSession(ctx,session.Token);err==nil{t.Fatal("password change left old session valid")}
	if _,_,err=s.AuthenticateWithMFA(ctx,"securityadmin","a changed password for modern script 2026",otp);err!=nil{t.Fatalf("new password failed: %v",err)}
}
func TestRevokeAllSessions(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	_,session,err:=s.Authenticate(ctx,"securityadmin","a secure password for modern script 2026");if err!=nil{t.Fatal(err)}
	if err=s.RevokeAllSessions(ctx,id);err!=nil{t.Fatal(err)}
	if _,err=s.AuthenticateSession(ctx,session.Token);err==nil{t.Fatal("global session revocation did not revoke token")}
}
