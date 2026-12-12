package auth

import (
	"net"
	"net/http"
	"strings"
	"sync"
	"time"
)

type loginWindow struct { started time.Time; count int; blockedUntil time.Time }
type LoginLimiter struct { mu sync.Mutex; entries map[string]loginWindow; limit int; window,block time.Duration }
func NewLoginLimiter()*LoginLimiter{return &LoginLimiter{entries:make(map[string]loginWindow),limit:8,window:5*time.Minute,block:10*time.Minute}}
func(l *LoginLimiter)Allow(r *http.Request)bool{
	host,_,err:=net.SplitHostPort(r.RemoteAddr);if err!=nil{host=r.RemoteAddr}
	key:=strings.ToLower(clientHost(r,host))
	now:=time.Now()
	l.mu.Lock();defer l.mu.Unlock()
	if len(l.entries)>10000{for k,v:=range l.entries{if now.Sub(v.started)>2*l.window&&now.After(v.blockedUntil){delete(l.entries,k)}}}
	if _,exists:=l.entries[key];!exists&&len(l.entries)>=10000{oldest:="";var oldestAt time.Time;for k,v:=range l.entries{if oldest==""||v.started.Before(oldestAt){oldest=k;oldestAt=v.started}};delete(l.entries,oldest)}
	v:=l.entries[key]
	if now.Before(v.blockedUntil){return false}
	if v.started.IsZero()||now.Sub(v.started)>l.window{v=loginWindow{started:now}}
	v.count++;if v.count>l.limit{v.blockedUntil=now.Add(l.block)}
	l.entries[key]=v
	return v.count<=l.limit
}
func(l *LoginLimiter)Success(r *http.Request){host,_,err:=net.SplitHostPort(r.RemoteAddr);if err!=nil{host=r.RemoteAddr};l.mu.Lock();delete(l.entries,strings.ToLower(clientHost(r,host)));l.mu.Unlock()}

func clientHost(r *http.Request,fallback string)string{
	remote,_,err:=net.SplitHostPort(r.RemoteAddr);if err!=nil{return fallback}
	ip:=net.ParseIP(remote);if ip==nil||!ip.IsLoopback(){return remote}
	if forwarded:=strings.TrimSpace(strings.Split(r.Header.Get("X-Forwarded-For"),",")[0]);forwarded!=""{if parsed:=net.ParseIP(forwarded);parsed!=nil{return parsed.String()}}
	return remote
}
