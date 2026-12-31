package auth

import (
	"context"
	"database/sql"
		"fmt"
	"strings"
	"time"
)

type AdminRecord struct { ID int64 `json:"id"`; Username string `json:"username"`; Role string `json:"role"`; Disabled bool `json:"disabled"`; MFAEnabled bool `json:"mfa_enabled"` }
func(s *Service)ListAdministrators(ctx context.Context)([]AdminRecord,error){rows,err:=s.Store.DB.QueryContext(ctx,"SELECT id,username,role,disabled,mfa_enabled FROM administrators ORDER BY id");if err!=nil{return nil,err};defer rows.Close();out:=[]AdminRecord{};for rows.Next(){var a AdminRecord;var disabled,mfa int;if err=rows.Scan(&a.ID,&a.Username,&a.Role,&disabled,&mfa);err!=nil{return nil,err};a.Disabled=disabled!=0;a.MFAEnabled=mfa!=0;out=append(out,a)};return out,rows.Err()}
func(s *Service)SetAdministratorRole(ctx context.Context,actor,target int64,role string)error{if role!="administrator"&&role!="operator"&&role!="viewer"{return fmt.Errorf("invalid role")};if actor==target&&role!="administrator"{return fmt.Errorf("cannot demote your own administrator account")};tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback();var current string;if err=tx.QueryRowContext(ctx,"SELECT role FROM administrators WHERE id=?",target).Scan(&current);err!=nil{return err};if current=="administrator"&&role!="administrator"{var n int;if err=tx.QueryRowContext(ctx,"SELECT count(*) FROM administrators WHERE role='administrator' AND disabled=0").Scan(&n);err!=nil{return err};if n<=1{return fmt.Errorf("cannot remove the last active administrator")}};if _,err=tx.ExecContext(ctx,"UPDATE administrators SET role=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",role,target);err!=nil{return err};if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.role',?,'success')",actor,fmt.Sprintf("%d:%s",target,role));err!=nil{return err};return tx.Commit()}
func(s *Service)SetAdministratorDisabled(ctx context.Context,actor,target int64,disabled bool)error{if actor==target&&disabled{return fmt.Errorf("cannot disable your own account")};tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback();var role string;if err=tx.QueryRowContext(ctx,"SELECT role FROM administrators WHERE id=?",target).Scan(&role);err!=nil{return err};if role=="administrator"&&disabled{var n int;if err=tx.QueryRowContext(ctx,"SELECT count(*) FROM administrators WHERE role='administrator' AND disabled=0").Scan(&n);err!=nil{return err};if n<=1{return fmt.Errorf("cannot disable the last active administrator")}};v:=0;if disabled{v=1};if _,err=tx.ExecContext(ctx,"UPDATE administrators SET disabled=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",v,target);err!=nil{return err};if disabled{if _,err=tx.ExecContext(ctx,"UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE administrator_id=? AND revoked_at IS NULL",target);err!=nil{return err};if _,err=tx.ExecContext(ctx,"DELETE FROM password_recovery_codes WHERE administrator_id=?",target);err!=nil{return err}};if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.status',?,'success')",actor,fmt.Sprintf("%d:disabled=%t",target,disabled));err!=nil{return err};return tx.Commit()}
func(s *Service)ResetPasswordLocal(ctx context.Context,username,password string)error{h,err:=HashPassword(password);if err!=nil{return err};tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback();var id int64;if err=tx.QueryRowContext(ctx,"SELECT id FROM administrators WHERE username=? COLLATE NOCASE",strings.TrimSpace(username)).Scan(&id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"UPDATE administrators SET password_hash=?,mfa_enabled=0,mfa_secret=NULL,mfa_pending_secret=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?",h,id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE administrator_id=? AND revoked_at IS NULL",id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"DELETE FROM password_recovery_codes WHERE administrator_id=?",id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.password_reset',?,'success')",id,username);err!=nil{return err};return tx.Commit()}
func(s *Service)SetupMFA(ctx context.Context,id int64,password string,key []byte)(string,string,error){var hash,username string;if err:=s.Store.DB.QueryRowContext(ctx,"SELECT password_hash,username FROM administrators WHERE id=? AND disabled=0",id).Scan(&hash,&username);err!=nil{return "","",err};if !VerifyPassword(hash,password){return "","",ErrInvalidCredentials};secret,err:=newTOTPSecret();if err!=nil{return "","",err};enc,err:=encryptSecret(key,[]byte(secret));if err!=nil{return "","",err};if _,err=s.Store.DB.ExecContext(ctx,"UPDATE administrators SET mfa_pending_secret=? WHERE id=?",enc,id);err!=nil{return "","",err};return secret,totpURI(secret,username),nil}
func(s *Service)ConfirmMFA(ctx context.Context,id int64,code string,key []byte)error{
	var enc []byte
	if err:=s.Store.DB.QueryRowContext(ctx,"SELECT mfa_pending_secret FROM administrators WHERE id=?",id).Scan(&enc);err!=nil{return err}
	secret,err:=decryptSecret(key,enc);if err!=nil{return err}
	step,ok:=matchingTOTPStep(string(secret),code,nowUTC());if !ok{return fmt.Errorf("invalid authenticator code")}
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback()
	res,err:=tx.ExecContext(ctx,"UPDATE administrators SET mfa_secret=mfa_pending_secret,mfa_pending_secret=NULL,mfa_enabled=1,mfa_last_step=? WHERE id=? AND mfa_enabled=0 AND mfa_pending_secret=? AND mfa_last_step<?",step,id,enc,step);if err!=nil{return err};if changed,rowsErr:=res.RowsAffected();rowsErr!=nil{return rowsErr}else if changed!=1{return fmt.Errorf("MFA enrollment changed or authenticator code was already used")}
	if _,err=tx.ExecContext(ctx,"DELETE FROM password_recovery_codes WHERE administrator_id=?",id);err!=nil{return err}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.mfa_enabled','','success')",id);err!=nil{return err}
	return tx.Commit()
}
func(s *Service)VerifyMFA(ctx context.Context,id int64,code string,key []byte)bool{
	var enc []byte
	if s.Store.DB.QueryRowContext(ctx,"SELECT mfa_secret FROM administrators WHERE id=? AND mfa_enabled=1",id).Scan(&enc)!=nil{return false}
	secret,err:=decryptSecret(key,enc);if err!=nil{return false}
	step,ok:=matchingTOTPStep(string(secret),code,nowUTC());if !ok{return false}
	// Conditional update makes acceptance single-use even with concurrent requests.
	res,err:=s.Store.DB.ExecContext(ctx,"UPDATE administrators SET mfa_last_step=? WHERE id=? AND mfa_enabled=1 AND mfa_last_step<?",step,id,step)
	if err!=nil{return false};n,err:=res.RowsAffected();return err==nil&&n==1
}
func(s *Service)DisableMFA(ctx context.Context,id int64,password string,code string,key []byte)error{var hash string;if err:=s.Store.DB.QueryRowContext(ctx,"SELECT password_hash FROM administrators WHERE id=?",id).Scan(&hash);err!=nil{return err};if !VerifyPassword(hash,password)||!s.VerifyMFA(ctx,id,code,key){return ErrInvalidCredentials};tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback();if _,err=tx.ExecContext(ctx,"UPDATE administrators SET mfa_enabled=0,mfa_secret=NULL,mfa_pending_secret=NULL WHERE id=?",id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"DELETE FROM password_recovery_codes WHERE administrator_id=?",id);err!=nil{return err};if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'auth.mfa_disabled','','success')",id);err!=nil{return err};return tx.Commit()}
func nowUTC()time.Time{return time.Now().UTC()}

func(s *Service)CreateAdministrator(ctx context.Context,actor int64,username,password,role string)error{
	username=strings.TrimSpace(username);if !usernamePattern.MatchString(username){return fmt.Errorf("invalid username")}
	if role!="administrator"&&role!="operator"&&role!="viewer"{return fmt.Errorf("invalid role")}
	hash,err:=HashPassword(password);if err!=nil{return err}
	tx,err:=s.Store.DB.BeginTx(ctx,nil);if err!=nil{return err};defer tx.Rollback()
	if _,err=tx.ExecContext(ctx,"INSERT INTO administrators(username,password_hash,role) VALUES(?,?,?)",username,hash,role);err!=nil{return err}
	if _,err=tx.ExecContext(ctx,"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'administrator.created',?,'success')",actor,username);err!=nil{return err}
	return tx.Commit()
}
func(s *Service)AuditEvents(ctx context.Context,limit int)([]map[string]any,error){
	if limit<1||limit>200{limit=100}
	rows,err:=s.Store.DB.QueryContext(ctx,"SELECT id,actor_id,event_type,target,outcome,created_at FROM audit_events ORDER BY id DESC LIMIT ?",limit);if err!=nil{return nil,err};defer rows.Close()
	out:=[]map[string]any{};for rows.Next(){var id int64;var actor sql.NullInt64;var typ,target,outcome,created string;if err=rows.Scan(&id,&actor,&typ,&target,&outcome,&created);err!=nil{return nil,err};var a any;if actor.Valid{a=actor.Int64};out=append(out,map[string]any{"id":id,"actor_id":a,"event_type":typ,"target":target,"outcome":outcome,"created_at":created})};return out,rows.Err()
}
