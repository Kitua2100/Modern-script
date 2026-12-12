package auth

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"regexp"
	"strings"
	"time"

	"github.com/Kitua2100/Modern-script/internal/store"
)

var usernamePattern=regexp.MustCompile(`^[a-zA-Z][a-zA-Z0-9_.-]{2,31}$`)
var ErrInvalidCredentials=errors.New("invalid username or password")
var ErrForbidden=errors.New("permission denied")
type Service struct { Store *store.Store; SessionTTL time.Duration; MFAKey []byte }
type Administrator struct { ID int64 `json:"id"`; Username string `json:"username"`; Role string `json:"role"` }
type Session struct { Token string; ExpiresAt time.Time }
var rolePermissions=map[string]map[string]bool{
	"administrator":{"admin.manage":true,"host.read":true,"operation.plan":true,"operation.apply":true,"operation.rollback":true,"audit.read":true},
	"operator":{"host.read":true,"operation.plan":true,"operation.apply":true,"operation.rollback":true},
	"viewer":{"host.read":true,"operation.plan":true},
}
func(s *Service)ttl()time.Duration{if s.SessionTTL<=0{return 8*time.Hour};return s.SessionTTL}
func(s *Service)CreateFirstAdministrator(ctx context.Context,u,p string)(Administrator,error){
	u=strings.TrimSpace(u);if !usernamePattern.MatchString(u){return Administrator{},fmt.Errorf("username must be 3-32 characters and use letters, digits, dot, underscore or hyphen")}
	h,err:=HashPassword(p);if err!=nil{return Administrator{},err}
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return Administrator{},err};defer tx.Rollback()
	var n int;if err=tx.QueryRowContext(ctx,"SELECT count(*) FROM administrators").Scan(&n);err!=nil{return Administrator{},err};if n!=0{return Administrator{},fmt.Errorf("bootstrap is closed: an administrator already exists")}
	res,err:=tx.ExecContext(ctx,"INSERT INTO administrators(username,password_hash,role) VALUES(?,?,'administrator')",u,h);if err!=nil{return Administrator{},err}
	id,err:=res.LastInsertId();if err!=nil{return Administrator{},err}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.bootstrap',?,'success')",id,u);err!=nil{return Administrator{},err}
	if err=tx.Commit();err!=nil{return Administrator{},err};return Administrator{ID:id,Username:u,Role:"administrator"},nil
}
func(s *Service)Authenticate(ctx context.Context,u,p string)(Administrator,Session,error){return s.AuthenticateWithMFA(ctx,u,p,"")}
func(s *Service)AuthenticateWithMFA(ctx context.Context,u,p,otp string)(Administrator,Session,error){return s.AuthenticateWithFactors(ctx,u,p,otp,"")}
func(s *Service)AuthenticateWithFactors(ctx context.Context,u,p,otp,recoveryCode string)(Administrator,Session,error){
	var a Administrator;var h string;var disabled,mfa int
	err:=s.Store.DB.QueryRowContext(ctx,"SELECT id,username,role,password_hash,disabled,mfa_enabled FROM administrators WHERE username=? COLLATE NOCASE",strings.TrimSpace(u)).Scan(&a.ID,&a.Username,&a.Role,&h,&disabled,&mfa)
	if err!=nil||disabled!=0||!VerifyPassword(h,p)||(mfa!=0&&!verifyTOTPForService(s,a.ID,otp)&&!s.ConsumeRecoveryCode(ctx,a.ID,recoveryCode)){
		_,_=s.Store.DB.ExecContext(ctx,"INSERT INTO audit_events(event_type,target,outcome) VALUES('auth.login',?,'denied')",u)
		return Administrator{},Session{},ErrInvalidCredentials
	}
	raw:=make([]byte,32);if _,err=rand.Read(raw);err!=nil{return Administrator{},Session{},err}
	token:=base64.RawURLEncoding.EncodeToString(raw);sum:=sha256.Sum256([]byte(token));expires:=time.Now().UTC().Add(s.ttl())
	_,err=s.Store.DB.ExecContext(ctx,"INSERT INTO sessions(token_hash,administrator_id,expires_at) VALUES(?,?,?)",hex.EncodeToString(sum[:]),a.ID,expires.Format(time.RFC3339Nano));if err!=nil{return Administrator{},Session{},err}
	_,_=s.Store.DB.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.login',?,'success')",a.ID,a.Username)
	return a,Session{Token:token,ExpiresAt:expires},nil
}
func verifyTOTPForService(s *Service,id int64,code string)bool{return s.VerifyMFA(context.Background(),id,code,s.MFAKey)}
func(s *Service)AuthenticateSession(ctx context.Context,token string)(Administrator,error){
	if token==""{return Administrator{},ErrInvalidCredentials}
	sum:=sha256.Sum256([]byte(token));var a Administrator;var expires string;var revoked sql.NullString
	err:=s.Store.DB.QueryRowContext(ctx,`SELECT a.id,a.username,a.role,se.expires_at,se.revoked_at FROM sessions se JOIN administrators a ON a.id=se.administrator_id WHERE se.token_hash=? AND a.disabled=0`,hex.EncodeToString(sum[:])).Scan(&a.ID,&a.Username,&a.Role,&expires,&revoked)
	if err!=nil||revoked.Valid{return Administrator{},ErrInvalidCredentials}
	t,err:=time.Parse(time.RFC3339Nano,expires);if err!=nil||!time.Now().UTC().Before(t){return Administrator{},ErrInvalidCredentials};return a,nil
}
func(s *Service)RevokeSession(ctx context.Context,token string)error{
	sum:=sha256.Sum256([]byte(token));hash:=hex.EncodeToString(sum[:])
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback()
	res,err:=tx.ExecContext(ctx,"UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE token_hash=? AND revoked_at IS NULL",hash);if err!=nil{return err}
	n,err:=res.RowsAffected();if err!=nil{return err};if n==0{return tx.Commit()}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) SELECT administrator_id,'auth.logout','','success' FROM sessions WHERE token_hash=?",hash);err!=nil{return err}
	return tx.Commit()
}
func(s *Service)Authorize(a Administrator,permission string)error{if !rolePermissions[a.Role][permission]{return ErrForbidden};return nil}
