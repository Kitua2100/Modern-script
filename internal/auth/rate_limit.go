package auth

import (
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"

	"github.com/Kitua2100/Modern-script/internal/store"
)

type loginWindow struct { started time.Time; count int; blockedUntil time.Time }
type LoginLimiter struct {
	mu sync.Mutex
	entries map[string]loginWindow
	limit int
	window,block time.Duration
	store *store.Store
}

// Passing the application store enables cross-process and restart-persistent
// throttling. The in-memory mode remains available for isolated unit tests.
func NewLoginLimiter(stores ...*store.Store)*LoginLimiter{
	l:=&LoginLimiter{entries:make(map[string]loginWindow),limit:8,window:5*time.Minute,block:10*time.Minute}
	if len(stores)>0{l.store=stores[0]}
	return l
}
func(l *LoginLimiter)Allow(r *http.Request)bool{
	key:=l.key(r)
	now:=time.Now().UTC()
	if l.store!=nil{
		tx,err:=l.store.DB.BeginTx(r.Context(),nil);if err!=nil{return false};defer tx.Rollback()
		var started,attempts,blocked int64
		err=tx.QueryRowContext(r.Context(),"SELECT window_started,attempts,blocked_until FROM login_rate_limits WHERE bucket_key=?",key).Scan(&started,&attempts,&blocked)
		if err==sql.ErrNoRows{
			var count int
			if err=tx.QueryRowContext(r.Context(),"SELECT count(*) FROM login_rate_limits").Scan(&count);err!=nil{return false}
			if count>=10000{
				if _,err=tx.ExecContext(r.Context(),"DELETE FROM login_rate_limits WHERE bucket_key IN (SELECT bucket_key FROM login_rate_limits ORDER BY updated_at ASC LIMIT 1000)");err!=nil{return false}
			}
			if _,err=tx.ExecContext(r.Context(),"INSERT INTO login_rate_limits(bucket_key,window_started,attempts,blocked_until) VALUES(?,?,1,0)",key,now.Unix());err!=nil{return false}
			return tx.Commit()==nil
		}
		if err!=nil{return false}
		if now.Unix()<blocked{return false}
		if now.Unix()-started>int64(l.window.Seconds()){started=now.Unix();attempts=0;blocked=0}
		attempts++
		if attempts>int64(l.limit){blocked=now.Add(l.block).Unix()}
		_,err=tx.ExecContext(r.Context(),"UPDATE login_rate_limits SET window_started=?,attempts=?,blocked_until=?,updated_at=CURRENT_TIMESTAMP WHERE bucket_key=?",started,attempts,blocked,key)
		if err!=nil{return false}
		if tx.Commit()!=nil{return false}
		return attempts<=int64(l.limit)
	}
	l.mu.Lock();defer l.mu.Unlock()
	if len(l.entries)>10000{for k,v:=range l.entries{if now.Sub(v.started)>2*l.window&&now.After(v.blockedUntil){delete(l.entries,k)}}}
	if _,exists:=l.entries[key];!exists&&len(l.entries)>=10000{oldest:="";var oldestAt time.Time;for k,v:=range l.entries{if oldest==""||v.started.Before(oldestAt){oldest=k;oldestAt=v.started}};delete(l.entries,oldest)}
	v:=l.entries[key];if now.Before(v.blockedUntil){return false}
	if v.started.IsZero()||now.Sub(v.started)>l.window{v=loginWindow{started:now}}
	v.count++;if v.count>l.limit{v.blockedUntil=now.Add(l.block)}
	l.entries[key]=v;return v.count<=l.limit
}
func(l *LoginLimiter)Success(r *http.Request){
	key:=l.key(r)
	if l.store!=nil{_,_=l.store.DB.ExecContext(r.Context(),"DELETE FROM login_rate_limits WHERE bucket_key=?",key);return}
	l.mu.Lock();delete(l.entries,key);l.mu.Unlock()
}
func(l *LoginLimiter)key(r *http.Request)string{
	host,_,err:=net.SplitHostPort(r.RemoteAddr);if err!=nil{host=r.RemoteAddr}
	raw:=strings.ToLower(clientHost(r,host))
	sum:=sha256.Sum256([]byte(raw))
	return hex.EncodeToString(sum[:])
}
func clientHost(r *http.Request,fallback string)string{
	remote,_,err:=net.SplitHostPort(r.RemoteAddr);if err!=nil{return fallback}
	ip:=net.ParseIP(remote);if ip==nil||!ip.IsLoopback(){return remote}
	if forwarded:=strings.TrimSpace(strings.Split(r.Header.Get("X-Forwarded-For"),",")[0]);forwarded!=""{if parsed:=net.ParseIP(forwarded);parsed!=nil{return parsed.String()}}
	return remote
}
