package httpapi

import (
	"encoding/json"
	"errors"
	"net"
	"net/http"
	"strings"
	"time"

	"github.com/Kitua2100/Modern-script/internal/auth"
)

type healthResponse struct { Status string `json:"status"`; Time string `json:"time"` }
type loginRequest struct { Username string `json:"username"`; Password string `json:"password"` }
type authResponse struct { Administrator auth.Administrator `json:"administrator"`; Token string `json:"token,omitempty"`; ExpiresAt time.Time `json:"expires_at,omitempty"` }

func NewMux() *http.ServeMux { return newMux(nil) }
func NewMuxWithAuth(service *auth.Service) *http.ServeMux { return newMux(service) }
func newMux(service *auth.Service) *http.ServeMux {
	mux:=http.NewServeMux()
	mux.HandleFunc("GET /healthz",healthHandler)
	mux.HandleFunc("GET /readyz",healthHandler)
	if service!=nil {
		mux.HandleFunc("POST /api/v1/auth/login",loginHandler(service))
		mux.Handle("GET /api/v1/auth/me",authenticated(service,http.HandlerFunc(meHandler)))
		mux.Handle("POST /api/v1/auth/logout",authenticated(service,http.HandlerFunc(logoutHandler(service))))
	}
	return securityHeaders(mux)
}
func securityHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){
		w.Header().Set("Cache-Control","no-store")
		w.Header().Set("X-Content-Type-Options","nosniff")
		w.Header().Set("Referrer-Policy","no-referrer")
		w.Header().Set("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")
		next.ServeHTTP(w,r)
	})
}
func healthHandler(w http.ResponseWriter,_ *http.Request){writeJSON(w,http.StatusOK,healthResponse{Status:"ok",Time:time.Now().UTC().Format(time.RFC3339)})}
func loginHandler(service *auth.Service) http.HandlerFunc {
	return func(w http.ResponseWriter,r *http.Request){
		if r.Header.Get("Content-Type")!="application/json" { writeError(w,http.StatusUnsupportedMediaType,"content type must be application/json");return }
		r.Body=http.MaxBytesReader(w,r.Body,4096)
		var input loginRequest
		dec:=json.NewDecoder(r.Body);dec.DisallowUnknownFields()
		if err:=dec.Decode(&input);err!=nil { writeError(w,http.StatusBadRequest,"invalid request");return }
		if strings.TrimSpace(input.Username)==""||input.Password=="" { writeError(w,http.StatusBadRequest,"username and password are required");return }
		a,s,err:=service.Authenticate(r.Context(),input.Username,input.Password)
		if err!=nil { writeError(w,http.StatusUnauthorized,"invalid credentials");return }
		writeJSON(w,http.StatusOK,authResponse{Administrator:a,Token:s.Token,ExpiresAt:s.ExpiresAt})
	}
}
type contextKey string
const administratorKey contextKey="modern-script-administrator"
func authenticated(service *auth.Service,next http.Handler)http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){
		header:=r.Header.Get("Authorization")
		if !strings.HasPrefix(header,"Bearer ")||len(header)<=7 { writeError(w,http.StatusUnauthorized,"authentication required");return }
		a,err:=service.AuthenticateSession(r.Context(),strings.TrimSpace(strings.TrimPrefix(header,"Bearer ")))
		if err!=nil { writeError(w,http.StatusUnauthorized,"authentication required");return }
		next.ServeHTTP(w,r.WithContext(withAdministrator(r,a)))
	})
}
func withAdministrator(r *http.Request,a auth.Administrator)*http.Request{return r.WithContext(contextWithValue(r,a))}
func contextWithValue(r *http.Request,a auth.Administrator)*context.Context{ctx:=context.WithValue(r.Context(),administratorKey,a);return &ctx}
func administratorFrom(r *http.Request)auth.Administrator{v,_:=r.Context().Value(administratorKey).(auth.Administrator);return v}
func meHandler(w http.ResponseWriter,r *http.Request){writeJSON(w,http.StatusOK,authResponse{Administrator:administratorFrom(r)})}
func logoutHandler(service *auth.Service)http.HandlerFunc{return func(w http.ResponseWriter,r *http.Request){token:=strings.TrimSpace(strings.TrimPrefix(r.Header.Get("Authorization"),"Bearer "));if err:=service.RevokeSession(r.Context(),token);err!=nil{writeError(w,http.StatusInternalServerError,"could not revoke session");return};w.WriteHeader(http.StatusNoContent)}}
func writeJSON(w http.ResponseWriter,status int,value any){w.Header().Set("Content-Type","application/json; charset=utf-8");w.WriteHeader(status);_ = json.NewEncoder(w).Encode(value)}
func writeError(w http.ResponseWriter,status int,message string){writeJSON(w,status,map[string]string{"error":message})}
var _ = errors.Is
var _ = net.ParseIP
