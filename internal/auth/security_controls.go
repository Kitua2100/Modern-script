package auth

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/base32"
	"encoding/hex"
	"fmt"
	"strings"
)

func recoveryHash(code string)string{normalized:=strings.ToUpper(strings.ReplaceAll(strings.ReplaceAll(strings.TrimSpace(code),"-","")," ",""));sum:=sha256.Sum256([]byte(normalized));return hex.EncodeToString(sum[:])}
func(s *Service)IssueRecoveryCodes(ctx context.Context,id int64,password,otp string)([]string,error){
	var hash string;if err:=s.Store.DB.QueryRowContext(ctx,"SELECT password_hash FROM administrators WHERE id=? AND disabled=0 AND mfa_enabled=1",id).Scan(&hash);err!=nil{return nil,err}
	if !VerifyPassword(hash,password)||!s.VerifyMFA(ctx,id,otp,s.MFAKey){return nil,ErrInvalidCredentials}
	codes:=make([]string,10);tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return nil,err};defer tx.Rollback()
	if _,err=tx.ExecContext(ctx,"DELETE FROM password_recovery_codes WHERE administrator_id=?",id);err!=nil{return nil,err}
	for i:=range codes{raw:=make([]byte,10);if _,err=rand.Read(raw);err!=nil{return nil,err};code:=base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(raw);codes[i]=code;if _,err=tx.ExecContext(ctx,"INSERT INTO password_recovery_codes(administrator_id,code_hash) VALUES(?,?)",id,recoveryHash(code));err!=nil{return nil,err}}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.recovery_codes_issued','','success')",id);err!=nil{return nil,err}
	if err=tx.Commit();err!=nil{return nil,err};return codes,nil
}
func(s *Service)ConsumeRecoveryCode(ctx context.Context,id int64,code string)bool{
	if strings.TrimSpace(code)==""{return false}
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return false};defer tx.Rollback()
	res,err:=tx.ExecContext(ctx,"UPDATE password_recovery_codes SET used_at=CURRENT_TIMESTAMP WHERE administrator_id=? AND code_hash=? AND used_at IS NULL",id,recoveryHash(code));if err!=nil{return false}
	n,err:=res.RowsAffected();if err!=nil||n!=1{return false}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.recovery_code_used','','success')",id);err!=nil{return false}
	return tx.Commit()==nil
}
func(s *Service)ChangePassword(ctx context.Context,id int64,currentPassword,newPassword,otp,recoveryCode string)error{
	var hash string;var mfa int;if err:=s.Store.DB.QueryRowContext(ctx,"SELECT password_hash,mfa_enabled FROM administrators WHERE id=? AND disabled=0",id).Scan(&hash,&mfa);err!=nil{return err}
	if !VerifyPassword(hash,currentPassword){return ErrInvalidCredentials}
	if mfa!=0&&!s.VerifyMFA(ctx,id,otp,s.MFAKey)&&!s.ConsumeRecoveryCode(ctx,id,recoveryCode){return ErrInvalidCredentials}
	newHash,err:=HashPassword(newPassword);if err!=nil{return err}
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback()
	if _,err=tx.ExecContext(ctx,"UPDATE administrators SET password_hash=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",newHash,id);err!=nil{return err}
	if _,err=tx.ExecContext(ctx,"UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE administrator_id=? AND revoked_at IS NULL",id);err!=nil{return err}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.password_changed','','success')",id);err!=nil{return err}
	return tx.Commit()
}
func(s *Service)RevokeAllSessions(ctx context.Context,id int64)error{
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback()
	if _,err=tx.ExecContext(ctx,"UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE administrator_id=? AND revoked_at IS NULL",id);err!=nil{return err}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.sessions_revoked','','success')",id);err!=nil{return fmt.Errorf("record session revocation: %w",err)}
	return tx.Commit()
}
var _ sql.Result
