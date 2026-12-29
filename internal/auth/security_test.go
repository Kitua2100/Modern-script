package auth

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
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
	nextCode,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	if _,session,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",nextCode);err!=nil||session.Token==""{t.Fatalf("MFA login failed: %v",err)}
	if _,_,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",nextCode);err==nil{t.Fatal("replayed TOTP was accepted")}
}
func TestLocalPasswordRecoveryRevokesSessionsAndResetsMFA(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	code,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,code,s.MFAKey);err!=nil{t.Fatal(err)}
	nextCode,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	_,session,err:=s.AuthenticateWithMFA(ctx,"securityadmin","a secure password for modern script 2026",nextCode);if err!=nil{t.Fatal(err)}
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
	nextOTP,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	codes,err:=s.IssueRecoveryCodes(ctx,id,"a secure password for modern script 2026",nextOTP);if err!=nil{t.Fatal(err)}
	if len(codes)!=10{t.Fatalf("got %d recovery codes",len(codes))}
	if _,_,err=s.AuthenticateWithFactors(ctx,"securityadmin","a secure password for modern script 2026","",codes[0]);err!=nil{t.Fatalf("first recovery login failed: %v",err)}
	if _,_,err=s.AuthenticateWithFactors(ctx,"securityadmin","a secure password for modern script 2026","",codes[0]);err==nil{t.Fatal("reused recovery code accepted")}
}
func TestPasswordChangeRevokesAllSessions(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	otp,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,otp,s.MFAKey);err!=nil{t.Fatal(err)}
	token:="pre-existing-session-token"
	sessionHash:=sha256.Sum256([]byte(token))
	expires:=time.Now().UTC().Add(time.Hour).Format(time.RFC3339Nano)
	if _,err=s.Store.DB.Exec("INSERT INTO sessions(token_hash,administrator_id,expires_at) VALUES(?,?,?)",hex.EncodeToString(sessionHash[:]),id,expires);err!=nil{t.Fatal(err)}
	session:=Session{Token:token}
	nextOTP,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	if err=s.ChangePassword(ctx,id,"a secure password for modern script 2026","a changed password for modern script 2026",nextOTP);err!=nil{t.Fatal(err)}
	if _,err=s.AuthenticateSession(ctx,session.Token);err==nil{t.Fatal("password change left old session valid")}
	var changedHash string
	if err=s.Store.DB.QueryRow("SELECT password_hash FROM administrators WHERE id=?",id).Scan(&changedHash);err!=nil||!VerifyPassword(changedHash,"a changed password for modern script 2026"){t.Fatalf("password was not changed: %v",err)}
}
func TestRevokeAllSessions(t *testing.T){
	s,id:=newSecurityService(t);ctx:=context.Background()
	_,session,err:=s.Authenticate(ctx,"securityadmin","a secure password for modern script 2026");if err!=nil{t.Fatal(err)}
	if err=s.RevokeAllSessions(ctx,id);err!=nil{t.Fatal(err)}
	if _,err=s.AuthenticateSession(ctx,session.Token);err==nil{t.Fatal("global session revocation did not revoke token")}
}


func TestDurableLoginLimiterSurvivesNewInstance(t *testing.T) {
	db,err:=store.Open(filepath.Join(t.TempDir(),"durable-limit.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	req:=httptest.NewRequest("POST","http://example.test/login",nil)
	first:=NewLoginLimiter(db)
	for i:=0;i<8;i++{if !first.Allow(req){t.Fatalf("blocked early at %d",i)}}
	second:=NewLoginLimiter(db)
	if second.Allow(req){t.Fatal("new limiter instance forgot the previous attempts")}
}

func TestMFAConfirmationCounterCannotBeReplayed(t *testing.T) {
	s,id:=newSecurityService(t);ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey);if err!=nil{t.Fatal(err)}
	code,_:=totpCode(secret,time.Now().UTC());if err=s.ConfirmMFA(ctx,id,code,s.MFAKey);err!=nil{t.Fatal(err)}
	if s.VerifyMFA(ctx,id,code,s.MFAKey){t.Fatal("TOTP used during enrollment was accepted again")}
	next,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	if !s.VerifyMFA(ctx,id,next,s.MFAKey){t.Fatal("new TOTP step was rejected")}
	if s.VerifyMFA(ctx,id,next,s.MFAKey){t.Fatal("same TOTP step was accepted twice")}
}

func TestConcurrentMFAReplayHasSingleWinner(t *testing.T) {
	s,id:=newSecurityService(t)
	ctx:=context.Background()
	secret,_,err:=s.SetupMFA(ctx,id,"a secure password for modern script 2026",s.MFAKey)
	if err!=nil{t.Fatal(err)}
	enrollmentCode,_:=totpCode(secret,time.Now().UTC())
	if err=s.ConfirmMFA(ctx,id,enrollmentCode,s.MFAKey);err!=nil{t.Fatal(err)}
	code,_:=totpCode(secret,time.Unix((time.Now().Unix()/30+1)*30,0))
	start:=make(chan struct{})
	results:=make(chan bool,2)
	for i:=0;i<2;i++{go func(){<-start;results<-s.VerifyMFA(ctx,id,code,s.MFAKey)}()}
	close(start)
	wins:=0
	for i:=0;i<2;i++{if <-results{wins++}}
	if wins!=1{t.Fatalf("accepted same TOTP counter %d times; want exactly one",wins)}
}


func TestConcurrentMFAEnrollmentConfirmationHasSingleWinner(t *testing.T) {
	s, id := newSecurityService(t)
	ctx := context.Background()
	secret, _, err := s.SetupMFA(ctx, id, "a secure password for modern script 2026", s.MFAKey)
	if err != nil {
		t.Fatal(err)
	}
	code, err := totpCode(secret, time.Now().UTC())
	if err != nil {
		t.Fatal(err)
	}
	start := make(chan struct{})
	results := make(chan error, 2)
	for i := 0; i < 2; i++ {
		go func() {
			<-start
			results <- s.ConfirmMFA(ctx, id, code, s.MFAKey)
		}()
	}
	close(start)
	successes := 0
	for i := 0; i < 2; i++ {
		if <-results == nil {
			successes++
		}
	}
	if successes != 1 {
		t.Fatalf("same enrollment code succeeded %d times; want exactly one", successes)
	}
}
