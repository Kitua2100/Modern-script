package httpapi

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"github.com/Kitua2100/Modern-script/internal/auth"
	"github.com/Kitua2100/Modern-script/internal/store"
)

func TestLoginMeAndLogout(t *testing.T) {
	db,err:=store.Open(filepath.Join(t.TempDir(),"http.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	svc:=&auth.Service{Store:db}
	if _,err=svc.CreateFirstAdministrator(context.Background(),"httpadmin","this is a strong test password 2026");err!=nil{t.Fatal(err)}
	mux:=NewMuxWithAuth(svc)
	body,_:=json.Marshal(map[string]string{"username":"httpadmin","password":"this is a strong test password 2026"})
	req:=httptest.NewRequest(http.MethodPost,"/api/v1/auth/login",bytes.NewReader(body));req.Header.Set("Content-Type","application/json")
	rec:=httptest.NewRecorder();mux.ServeHTTP(rec,req)
	if rec.Code!=http.StatusOK{t.Fatalf("login status=%d body=%s",rec.Code,rec.Body.String())}
	var login struct{Token string `json:"token"`};if err=json.Unmarshal(rec.Body.Bytes(),&login);err!=nil||login.Token==""{t.Fatalf("login response=%s err=%v",rec.Body.String(),err)}
	me:=httptest.NewRequest(http.MethodGet,"/api/v1/auth/me",nil);me.Header.Set("Authorization","Bearer "+login.Token);meRec:=httptest.NewRecorder();mux.ServeHTTP(meRec,me)
	if meRec.Code!=http.StatusOK{t.Fatalf("me status=%d",meRec.Code)}
	logout:=httptest.NewRequest(http.MethodPost,"/api/v1/auth/logout",nil);logout.Header.Set("Authorization","Bearer "+login.Token);logoutRec:=httptest.NewRecorder();mux.ServeHTTP(logoutRec,logout)
	if logoutRec.Code!=http.StatusNoContent{t.Fatalf("logout status=%d",logoutRec.Code)}
	after:=httptest.NewRecorder();mux.ServeHTTP(after,me)
	if after.Code!=http.StatusUnauthorized{t.Fatalf("revoked token status=%d",after.Code)}
}
func TestProtectedEndpointRejectsMissingToken(t *testing.T) {
	db,err:=store.Open(filepath.Join(t.TempDir(),"http.db"));if err!=nil{t.Fatal(err)};defer db.Close()
	rec:=httptest.NewRecorder();NewMuxWithAuth(&auth.Service{Store:db}).ServeHTTP(rec,httptest.NewRequest(http.MethodGet,"/api/v1/auth/me",nil))
	if rec.Code!=http.StatusUnauthorized{t.Fatalf("status=%d",rec.Code)}
}
