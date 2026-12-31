package httpapi

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/store"
)

func TestLoginMeAndLogoutUsesHttpOnlyCookieAndCSRF(t *testing.T) {
	db,err:=store.Open(filepath.Join(t.TempDir(),"http.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	svc:=&auth.Service{Store:db}
	if _,err=svc.CreateFirstAdministrator(context.Background(),"httpadmin","this is a strong test password 2026");err!=nil{t.Fatal(err)}
	handler:=NewServer(Config{Auth:svc,LoginLimiter:auth.NewLoginLimiter(),SecureCookies:false,RequireMFA:true}).Handler()
	body,_:=json.Marshal(map[string]string{"username":"httpadmin","password":"this is a strong test password 2026"})
	req:=httptest.NewRequest(http.MethodPost,"http://example.test/api/v1/auth/login",bytes.NewReader(body));req.Header.Set("Origin","http://example.test");req.Header.Set("Content-Type","application/json")
	rec:=httptest.NewRecorder();handler.ServeHTTP(rec,req)
	if rec.Code!=http.StatusOK{t.Fatalf("login status=%d body=%s",rec.Code,rec.Body.String())}
	if strings.Contains(rec.Body.String(),"\"token\""){t.Fatal("session token leaked into response body")}
	var sessionCookie,csrfCookie *http.Cookie
	for _,cookie:=range rec.Result().Cookies(){switch cookie.Name{case "modern_script_session":sessionCookie=cookie;case "modern_script_csrf":csrfCookie=cookie}}
	if sessionCookie==nil||!sessionCookie.HttpOnly{t.Fatal("session cookie must be HttpOnly")}
	if csrfCookie==nil||csrfCookie.HttpOnly{t.Fatal("CSRF cookie must be readable by the dashboard")}
	me:=httptest.NewRequest(http.MethodGet,"http://example.test/api/v1/auth/me",nil);me.AddCookie(sessionCookie);meRec:=httptest.NewRecorder();handler.ServeHTTP(meRec,me)
	if meRec.Code!=http.StatusOK{t.Fatalf("me status=%d body=%s",meRec.Code,meRec.Body.String())}
	host:=httptest.NewRequest(http.MethodGet,"http://example.test/api/v1/host",nil);host.AddCookie(sessionCookie);hostRec:=httptest.NewRecorder();handler.ServeHTTP(hostRec,host)
	if hostRec.Code!=http.StatusForbidden{t.Fatalf("host should require MFA, got %d",hostRec.Code)}
	logout:=httptest.NewRequest(http.MethodPost,"http://example.test/api/v1/auth/logout",strings.NewReader("{}"));logout.Header.Set("Origin","http://example.test");logout.Header.Set("Content-Type","application/json");logout.Header.Set("X-CSRF-Token",csrfCookie.Value);logout.AddCookie(sessionCookie);logout.AddCookie(csrfCookie)
	logoutRec:=httptest.NewRecorder();handler.ServeHTTP(logoutRec,logout)
	if logoutRec.Code!=http.StatusNoContent{t.Fatalf("logout status=%d body=%s",logoutRec.Code,logoutRec.Body.String())}
	after:=httptest.NewRequest(http.MethodGet,"http://example.test/api/v1/auth/me",nil);after.AddCookie(sessionCookie);afterRec:=httptest.NewRecorder();handler.ServeHTTP(afterRec,after)
	if afterRec.Code!=http.StatusUnauthorized{t.Fatalf("revoked session status=%d",afterRec.Code)}
}
func TestLoginRejectsCrossOriginAndRateLimits(t *testing.T){
	db,err:=store.Open(filepath.Join(t.TempDir(),"limit.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	svc:=&auth.Service{Store:db};handler:=NewServer(Config{Auth:svc,LoginLimiter:auth.NewLoginLimiter(),SecureCookies:false}).Handler()
	body:=[]byte(`{"username":"missing","password":"incorrect password"}`)
	cross:=httptest.NewRequest(http.MethodPost,"http://example.test/api/v1/auth/login",bytes.NewReader(body));cross.Header.Set("Origin","http://attacker.test");cross.Header.Set("Content-Type","application/json")
	crossRec:=httptest.NewRecorder();handler.ServeHTTP(crossRec,cross);if crossRec.Code!=http.StatusForbidden{t.Fatalf("cross-origin login status=%d",crossRec.Code)}
	for i:=0;i<8;i++{req:=httptest.NewRequest(http.MethodPost,"http://example.test/api/v1/auth/login",bytes.NewReader(body));req.Header.Set("Origin","http://example.test");req.Header.Set("Content-Type","application/json");rec:=httptest.NewRecorder();handler.ServeHTTP(rec,req);if rec.Code!=http.StatusUnauthorized{t.Fatalf("attempt %d status=%d",i,rec.Code)}}
	req:=httptest.NewRequest(http.MethodPost,"http://example.test/api/v1/auth/login",bytes.NewReader(body));req.Header.Set("Origin","http://example.test");req.Header.Set("Content-Type","application/json");rec:=httptest.NewRecorder();handler.ServeHTTP(rec,req);if rec.Code!=http.StatusTooManyRequests{t.Fatalf("rate limit status=%d",rec.Code)}
}
func TestProtectedEndpointRejectsMissingSession(t *testing.T){
	db,err:=store.Open(filepath.Join(t.TempDir(),"protected.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	rec:=httptest.NewRecorder();NewMuxWithAuth(&auth.Service{Store:db}).ServeHTTP(rec,httptest.NewRequest(http.MethodGet,"/api/v1/auth/me",nil))
	if rec.Code!=http.StatusUnauthorized{t.Fatalf("status=%d",rec.Code)}
}
