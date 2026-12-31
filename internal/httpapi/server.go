package httpapi

import (
	"context"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"mime"
	"net"
	"strconv"
	"strings"
	"time"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/operations"
	"github.com/Kitua2100/Modern-script/internal/platform"
)

type Config struct { Auth *auth.Service; Operations *operations.Engine; LoginLimiter *auth.LoginLimiter; SecureCookies bool; RequireMFA bool }
type Server struct { cfg Config; mux *http.ServeMux }
type contextKey string
const administratorKey contextKey="modern-script-administrator"
const sessionCookie="__Host-modern_script_session"
const csrfCookie="__Host-modern_script_csrf"
type loginRequest struct { Username string `json:"username"`; Password string `json:"password"`; OTP string `json:"otp"`; RecoveryCode string `json:"recovery_code"` }
type operationRequest struct { Path string `json:"path"`; Content string `json:"content"`; Confirm bool `json:"confirm"`; ExpectedPath string `json:"expected_path"`; ExpectedCurrentSHA256 string `json:"expected_current_sha256"`; ExpectedProposedSHA256 string `json:"expected_proposed_sha256"` }
type adminCreateRequest struct { Username string `json:"username"`; Password string `json:"password"`; Role string `json:"role"` }
type adminUpdateRequest struct { Role string `json:"role"`; Disabled *bool `json:"disabled"` }
type mfaSetupRequest struct { Password string `json:"password"` }
type mfaCodeRequest struct { Code string `json:"code"`; Password string `json:"password"` }
type passwordChangeRequest struct { CurrentPassword string `json:"current_password"`; NewPassword string `json:"new_password"`; OTP string `json:"otp"` }
type recoveryCodesRequest struct { Password string `json:"password"`; OTP string `json:"otp"` }

func NewMux() http.Handler { return NewServer(Config{}).Handler() }
func NewMuxWithAuth(service *auth.Service) http.Handler { return NewServer(Config{Auth:service,LoginLimiter:auth.NewLoginLimiter(service.Store),SecureCookies:true}).Handler() }
func NewServer(cfg Config)*Server{if cfg.LoginLimiter==nil{if cfg.Auth!=nil{cfg.LoginLimiter=auth.NewLoginLimiter(cfg.Auth.Store)}else{cfg.LoginLimiter=auth.NewLoginLimiter()}};s:=&Server{cfg:cfg,mux:http.NewServeMux()};s.routes();return s}
func(s *Server)Handler()http.Handler{return s.securityHeaders(s.mux)}
func(s *Server)routes(){
	m:=s.mux;m.HandleFunc("GET /healthz",s.health);m.HandleFunc("GET /readyz",s.health)
	if s.cfg.Auth==nil{return}
	m.HandleFunc("POST /api/v1/auth/login",s.login)
	m.Handle("GET /api/v1/auth/me",s.requireAuth(http.HandlerFunc(s.me)))
	m.Handle("POST /api/v1/auth/logout",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.logout))))
	m.Handle("POST /api/v1/auth/logout-all",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.logoutAll))))
	m.Handle("POST /api/v1/auth/password",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.changePassword))))
	m.Handle("GET /api/v1/host",s.requirePermission("host.read",http.HandlerFunc(s.host)))
	m.Handle("POST /api/v1/operations/plan",s.requirePermission("operation.plan",s.requireCSRF(http.HandlerFunc(s.plan))))
	m.Handle("POST /api/v1/operations/apply",s.requirePermission("operation.apply",s.requireCSRF(http.HandlerFunc(s.apply))))
	m.Handle("POST /api/v1/operations/{id}/rollback",s.requirePermission("operation.rollback",s.requireCSRF(http.HandlerFunc(s.rollback))))
	m.Handle("GET /api/v1/audit",s.requirePermission("audit.read",http.HandlerFunc(s.audit)))
	m.Handle("GET /api/v1/admins",s.requirePermission("admin.manage",http.HandlerFunc(s.admins)))
	m.Handle("POST /api/v1/admins",s.requirePermission("admin.manage",s.requireCSRF(http.HandlerFunc(s.createAdmin))))
	m.Handle("PATCH /api/v1/admins/{id}",s.requirePermission("admin.manage",s.requireCSRF(http.HandlerFunc(s.updateAdmin))))
	m.Handle("POST /api/v1/security/mfa/setup",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.mfaSetup))))
	m.Handle("POST /api/v1/security/mfa/confirm",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.mfaConfirm))))
	m.Handle("POST /api/v1/security/mfa/recovery-codes",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.issueRecoveryCodes))))
	m.Handle("POST /api/v1/security/mfa/disable",s.requireAuth(s.requireCSRF(http.HandlerFunc(s.mfaDisable))))
}
func(s *Server)securityHeaders(next http.Handler)http.Handler{return http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){w.Header().Set("Cache-Control","no-store");w.Header().Set("X-Content-Type-Options","nosniff");w.Header().Set("Referrer-Policy","no-referrer");w.Header().Set("Permissions-Policy","camera=(), microphone=(), geolocation=()");w.Header().Set("Content-Security-Policy","default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'");w.Header().Set("X-Frame-Options","DENY");next.ServeHTTP(w,r)})}
func(s *Server)health(w http.ResponseWriter,_ *http.Request){writeJSON(w,200,map[string]any{"status":"ok","time":time.Now().UTC()})}
func(s *Server)login(w http.ResponseWriter,r *http.Request){
	if !sameOrigin(r){writeError(w,403,"request origin rejected");return}
	if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many login attempts; try again later");return}
	var in loginRequest;if err:=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return}
	if strings.TrimSpace(in.Username)==""||in.Password==""{writeError(w,400,"username and password are required");return}
	a,sess,err:=s.cfg.Auth.AuthenticateWithFactors(r.Context(),in.Username,in.Password,in.OTP,in.RecoveryCode);if err!=nil{writeError(w,401,"invalid credentials or authenticator code");return}
	s.cfg.LoginLimiter.Success(r)
	csrf,err:=randomToken(32);if err!=nil{writeError(w,500,"could not create session");return}
	s.setCookie(w,s.sessionName(),sess.Token,true,sess.ExpiresAt);s.setCookie(w,s.csrfName(),csrf,false,sess.ExpiresAt)
	writeJSON(w,200,map[string]any{"administrator":a,"expires_at":sess.ExpiresAt,"csrf_token":csrf})
}
func(s *Server)me(w http.ResponseWriter,r *http.Request){a:=administratorFrom(r);var mfa bool;_ = s.cfg.Auth.Store.DB.QueryRowContext(r.Context(),"SELECT mfa_enabled FROM administrators WHERE id=?",a.ID).Scan(&mfa);writeJSON(w,200,map[string]any{"administrator":a,"mfa_enabled":mfa})}
func(s *Server)logout(w http.ResponseWriter,r *http.Request){c,_:=r.Cookie(s.sessionName());if c!=nil{_ = s.cfg.Auth.RevokeSession(r.Context(),c.Value)};s.clearCookie(w,s.sessionName(),true);s.clearCookie(w,s.csrfName(),false);w.WriteHeader(http.StatusNoContent)}
func(s *Server)logoutAll(w http.ResponseWriter,r *http.Request){if err:=s.cfg.Auth.RevokeAllSessions(r.Context(),administratorFrom(r).ID);err!=nil{writeError(w,500,"could not revoke sessions");return};s.clearCookie(w,s.sessionName(),true);s.clearCookie(w,s.csrfName(),false);w.WriteHeader(http.StatusNoContent)}
func(s *Server)changePassword(w http.ResponseWriter,r *http.Request){if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many credential verification attempts; try again later");return};var in passwordChangeRequest;if err:=decodeJSON(w,r,&in,8192);err!=nil{writeError(w,400,"invalid request");return};if err:=s.cfg.Auth.ChangePassword(r.Context(),administratorFrom(r).ID,in.CurrentPassword,in.NewPassword,in.OTP);err!=nil{writeError(w,400,"password change rejected; check the current password, MFA code and new password policy");return};s.cfg.LoginLimiter.Success(r);s.clearCookie(w,s.sessionName(),true);s.clearCookie(w,s.csrfName(),false);w.WriteHeader(http.StatusNoContent)}
func(s *Server)host(w http.ResponseWriter,_ *http.Request){h,err:=platform.Detect();if err!=nil{writeError(w,500,"host detection failed");return};writeJSON(w,200,h)}
func(s *Server)plan(w http.ResponseWriter,r *http.Request){if s.cfg.Operations==nil{writeError(w,503,"operation engine is not configured");return};var in operationRequest;if err:=decodeJSON(w,r,&in,2*1024*1024);err!=nil{writeError(w,400,"invalid request");return};p,err:=s.cfg.Operations.Plan(r.Context(),operations.Request{Type:"managed-file.replace",Path:in.Path,Content:[]byte(in.Content)});if err!=nil{writeError(w,400,err.Error());return};writeJSON(w,200,p)}
func(s *Server)apply(w http.ResponseWriter,r *http.Request){if s.cfg.Operations==nil{writeError(w,503,"operation engine is not configured");return};var in operationRequest;if err:=decodeJSON(w,r,&in,2*1024*1024);err!=nil{writeError(w,400,"invalid request");return};if !in.Confirm{writeError(w,400,"explicit confirmation is required");return};if in.ExpectedPath==""||in.ExpectedPath!=in.Path||in.ExpectedCurrentSHA256==""||in.ExpectedProposedSHA256==""{writeError(w,400,"reviewed target path and current/proposed SHA-256 values are required");return};a:=administratorFrom(r);id,err:=s.cfg.Operations.Apply(r.Context(),a.ID,operations.Request{Type:"managed-file.replace",Path:in.Path,Content:[]byte(in.Content),ExpectedPath:in.ExpectedPath,ExpectedCurrentSHA256:in.ExpectedCurrentSHA256,ExpectedProposedSHA256:in.ExpectedProposedSHA256},true);if err!=nil{writeError(w,400,err.Error());return};writeJSON(w,201,map[string]string{"operation_id":id,"status":"applied"})}
func(s *Server)rollback(w http.ResponseWriter,r *http.Request){if s.cfg.Operations==nil{writeError(w,503,"operation engine is not configured");return};a:=administratorFrom(r);if err:=s.cfg.Operations.Rollback(r.Context(),a.ID,r.PathValue("id"));err!=nil{writeError(w,400,err.Error());return};writeJSON(w,200,map[string]string{"status":"rolled_back"})}
func(s *Server)audit(w http.ResponseWriter,r *http.Request){limit,_:=strconv.Atoi(r.URL.Query().Get("limit"));items,err:=s.cfg.Auth.AuditEvents(r.Context(),limit);if err!=nil{writeError(w,500,"could not load audit log");return};writeJSON(w,200,map[string]any{"events":items})}
func(s *Server)admins(w http.ResponseWriter,r *http.Request){items,err:=s.cfg.Auth.ListAdministrators(r.Context());if err!=nil{writeError(w,500,"could not load administrators");return};writeJSON(w,200,map[string]any{"administrators":items})}
func(s *Server)createAdmin(w http.ResponseWriter,r *http.Request){var in adminCreateRequest;if err:=decodeJSON(w,r,&in,8192);err!=nil{writeError(w,400,"invalid request");return};a:=administratorFrom(r);if err:=s.cfg.Auth.CreateAdministrator(r.Context(),a.ID,in.Username,in.Password,in.Role);err!=nil{writeError(w,400,err.Error());return};w.WriteHeader(201)}
func(s *Server)updateAdmin(w http.ResponseWriter,r *http.Request){id,err:=strconv.ParseInt(r.PathValue("id"),10,64);if err!=nil||id<1{writeError(w,400,"invalid administrator id");return};var in adminUpdateRequest;if err=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return};actor:=administratorFrom(r);if in.Role!=""{if err=s.cfg.Auth.SetAdministratorRole(r.Context(),actor.ID,id,in.Role);err!=nil{writeError(w,400,err.Error());return}};if in.Disabled!=nil{if err=s.cfg.Auth.SetAdministratorDisabled(r.Context(),actor.ID,id,*in.Disabled);err!=nil{writeError(w,400,err.Error());return}};w.WriteHeader(204)}
func(s *Server)mfaSetup(w http.ResponseWriter,r *http.Request){if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many security verification attempts; try again later");return};var in mfaSetupRequest;if err:=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return};a:=administratorFrom(r);secret,uri,err:=s.cfg.Auth.SetupMFA(r.Context(),a.ID,in.Password,s.cfg.Auth.MFAKey);if err!=nil{writeError(w,401,"password verification failed or MFA unavailable");return};s.cfg.LoginLimiter.Success(r);writeJSON(w,200,map[string]string{"secret":secret,"otpauth_url":uri})}
func(s *Server)mfaConfirm(w http.ResponseWriter,r *http.Request){if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many authenticator attempts; try again later");return};var in mfaCodeRequest;if err:=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return};if len(in.Code)!=6{writeError(w,400,"six-digit authenticator code required");return};if err:=s.cfg.Auth.ConfirmMFA(r.Context(),administratorFrom(r).ID,in.Code,s.cfg.Auth.MFAKey);err!=nil{writeError(w,400,"invalid authenticator code");return};s.cfg.LoginLimiter.Success(r);writeJSON(w,200,map[string]string{"status":"mfa_enabled"})}
func(s *Server)issueRecoveryCodes(w http.ResponseWriter,r *http.Request){if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many security verification attempts; try again later");return};var in recoveryCodesRequest;if err:=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return};codes,err:=s.cfg.Auth.IssueRecoveryCodes(r.Context(),administratorFrom(r).ID,in.Password,in.OTP);if err!=nil{writeError(w,401,"password or authenticator code rejected");return};s.cfg.LoginLimiter.Success(r);writeJSON(w,200,map[string]any{"codes":codes,"warning":"Each code can be used once. Store these codes offline; they will not be shown again."})}
func(s *Server)mfaDisable(w http.ResponseWriter,r *http.Request){if !s.cfg.LoginLimiter.Allow(r){writeError(w,429,"too many security verification attempts; try again later");return};var in mfaCodeRequest;if err:=decodeJSON(w,r,&in,4096);err!=nil{writeError(w,400,"invalid request");return};if err:=s.cfg.Auth.DisableMFA(r.Context(),administratorFrom(r).ID,in.Password,in.Code,s.cfg.Auth.MFAKey);err!=nil{writeError(w,401,"password or authenticator code rejected");return};s.cfg.LoginLimiter.Success(r);writeJSON(w,200,map[string]string{"status":"mfa_disabled"})}
func(s *Server)requireAuth(next http.Handler)http.Handler{return http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){c,err:=r.Cookie(s.sessionName());if err!=nil||c.Value==""{writeError(w,401,"authentication required");return};a,err:=s.cfg.Auth.AuthenticateSession(r.Context(),c.Value);if err!=nil{writeError(w,401,"authentication required");return};next.ServeHTTP(w,r.WithContext(context.WithValue(r.Context(),administratorKey,a)))})}
func(s *Server)requirePermission(permission string,next http.Handler)http.Handler{return s.requireAuth(http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){a:=administratorFrom(r);if err:=s.cfg.Auth.Authorize(a,permission);err!=nil{_,_=s.cfg.Auth.Store.DB.ExecContext(r.Context(),"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'authorization.denied',?,'denied')",a.ID,permission);writeError(w,403,"permission denied");return};if s.cfg.RequireMFA{var enabled int;if err:=s.cfg.Auth.Store.DB.QueryRowContext(r.Context(),"SELECT mfa_enabled FROM administrators WHERE id=?",a.ID).Scan(&enabled);err!=nil||enabled!=1{_,_=s.cfg.Auth.Store.DB.ExecContext(r.Context(),"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'authorization.mfa_required',?,'denied')",a.ID,permission);writeError(w,403,"MFA enrollment is required before using management functions");return}};next.ServeHTTP(w,r)}))}
func(s *Server)requireCSRF(next http.Handler)http.Handler{return http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){if !sameOrigin(r){s.recordCSRFRejection(r);writeError(w,403,"request origin rejected");return};c,err:=r.Cookie(s.csrfName());token:=r.Header.Get("X-CSRF-Token");if err!=nil||token==""||c.Value==""||!constantEqual(c.Value,token){s.recordCSRFRejection(r);writeError(w,403,"CSRF validation failed");return};next.ServeHTTP(w,r)})}
func sameOrigin(r *http.Request)bool{origin:=r.Header.Get("Origin");if origin==""{return false};return strings.EqualFold(strings.TrimRight(origin,"/"),schemeFor(r)+"://"+r.Host)}
func schemeFor(r *http.Request)string{if r.TLS!=nil{return "https"};host,_,err:=net.SplitHostPort(r.RemoteAddr);if err==nil{ip:=net.ParseIP(host);if ip!=nil&&ip.IsLoopback()&&strings.EqualFold(r.Header.Get("X-Forwarded-Proto"),"https"){return "https"}};return "http"}
func constantEqual(a,b string)bool{if len(a)!=len(b){return false};var v byte;for i:=range a{v|=a[i]^b[i]};return v==0}
func randomToken(n int)(string,error){b:=make([]byte,n);if _,err:=rand.Read(b);err!=nil{return "",err};return base64.RawURLEncoding.EncodeToString(b),nil}
func(s *Server)sessionName()string{if s.cfg.SecureCookies{return sessionCookie};return "modern_script_session"}
func(s *Server)csrfName()string{if s.cfg.SecureCookies{return csrfCookie};return "modern_script_csrf"}
func(s *Server)setCookie(w http.ResponseWriter,name,value string,httpOnly bool,expires time.Time){http.SetCookie(w,&http.Cookie{Name:name,Value:value,Path:"/",Expires:expires,MaxAge:int(time.Until(expires).Seconds()),HttpOnly:httpOnly,Secure:s.cfg.SecureCookies,SameSite:http.SameSiteStrictMode})}
func(s *Server)clearCookie(w http.ResponseWriter,name string,httpOnly bool){http.SetCookie(w,&http.Cookie{Name:name,Value:"",Path:"/",MaxAge:-1,HttpOnly:httpOnly,Secure:s.cfg.SecureCookies,SameSite:http.SameSiteStrictMode})}
func administratorFrom(r *http.Request)auth.Administrator{a,_:=r.Context().Value(administratorKey).(auth.Administrator);return a}
func decodeJSON(w http.ResponseWriter,r *http.Request,dst any,limit int64)error{mediaType,_,mediaErr:=mime.ParseMediaType(r.Header.Get("Content-Type"));if mediaErr!=nil||mediaType!="application/json"{return errors.New("content type must be application/json")};r.Body=http.MaxBytesReader(w,r.Body,limit);dec:=json.NewDecoder(r.Body);dec.DisallowUnknownFields();if err:=dec.Decode(dst);err!=nil{return err};if err:=dec.Decode(new(any));err!=io.EOF{return fmt.Errorf("request must contain one JSON value")};return nil}
func writeJSON(w http.ResponseWriter,status int,value any){w.Header().Set("Content-Type","application/json; charset=utf-8");w.WriteHeader(status);_ = json.NewEncoder(w).Encode(value)}
func writeError(w http.ResponseWriter,status int,message string){writeJSON(w,status,map[string]string{"error":message})}

func(s *Server)recordCSRFRejection(r *http.Request){a:=administratorFrom(r);if a.ID>0{_,_=s.cfg.Auth.Store.DB.ExecContext(r.Context(),"INSERT INTO audit_events(actor_id,event_type,target,outcome) VALUES(?,'security.csrf_denied',?,'denied')",a.ID,r.URL.Path)}}
