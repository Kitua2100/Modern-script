package privhelper

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"golang.org/x/sys/unix"
)

const MaxContent = 1024*1024
type Request struct {
	Version int `json:"version"`
	Action string `json:"action"`
	Path string `json:"path"`
	ExpectedExists bool `json:"expected_exists"`
	ExpectedSHA256 string `json:"expected_sha256"`
	Content []byte `json:"content,omitempty"`
}
type Response struct { OK bool `json:"ok"`; Error string `json:"error,omitempty"` }
type Server struct { Socket,Root string; AllowedUID uint32; AllowedGID int }

func cleanPath(p string)error{
	if p==""||filepath.IsAbs(p)||strings.Contains(p,"\\")||strings.ContainsRune(p,0)||filepath.Clean(p)!=p{return fmt.Errorf("invalid relative path")}
	for _,part:=range strings.Split(p,"/"){if part==""||part=="."||part==".."{return fmt.Errorf("invalid path component")}}
	return nil
}
func rootFD(root string,allowedGID int)(int,error){
	abs,err:=filepath.Abs(root);if err!=nil{return -1,err}
	fd,err:=unix.Open(abs,unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW,0);if err!=nil{return -1,err}
	var st unix.Stat_t;if err=unix.Fstat(fd,&st);err!=nil{unix.Close(fd);return -1,err}
	if st.Mode&unix.S_IFMT!=unix.S_IFDIR||st.Uid!=0||int(st.Gid)!=allowedGID||st.Mode&0777!=0750{unix.Close(fd);return -1,fmt.Errorf("managed root must be a directory not writable by group or others")}
	return fd,nil
}
func parentFD(root int,path string,allowedGID int)(int,string,error){
	if err:=cleanPath(path);err!=nil{return -1,"",err}
	parts:=strings.Split(path,"/");name:=parts[len(parts)-1]
	fd,err:=unix.Dup(root)
	if err!=nil{return -1,"",err}
	// Walk one directory at a time using openat + O_NOFOLLOW. Unlike
	// openat2, this works on the Linux 5.4 kernels shipped by Ubuntu 20.04.
	// Every lookup remains anchored to an already-open directory descriptor,
	// so symlinks and path traversal cannot escape the managed root.
	for _,part:=range parts[:len(parts)-1] {
		next,openErr:=unix.Openat(fd,part,unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW,0)
		if openErr!=nil{unix.Close(fd);return -1,"",openErr}
		var st unix.Stat_t
		if openErr=unix.Fstat(next,&st);openErr!=nil{unix.Close(next);unix.Close(fd);return -1,"",openErr}
		if st.Mode&unix.S_IFMT!=unix.S_IFDIR||st.Uid!=0||int(st.Gid)!=allowedGID||st.Mode&0777!=0750 {
			unix.Close(next);unix.Close(fd);return -1,"",fmt.Errorf("parent directory ownership or permissions rejected")
		}
		unix.Close(fd)
		fd=next
	}
	return fd,name,nil
}
func current(parent int,name string,allowedGID int)([]byte,bool,error){
	fd,err:=unix.Openat(parent,name,unix.O_RDONLY|unix.O_CLOEXEC|unix.O_NOFOLLOW|unix.O_NONBLOCK,0)
	if err==unix.ENOENT{return nil,false,nil};if err!=nil{return nil,false,err}
	f:=os.NewFile(uintptr(fd),name);defer f.Close();var st unix.Stat_t
	if err=unix.Fstat(fd,&st);err!=nil{return nil,false,err};if st.Mode&unix.S_IFMT!=unix.S_IFREG||st.Uid!=0||int(st.Gid)!=allowedGID||st.Mode&0777!=0640{return nil,false,fmt.Errorf("target ownership or permissions rejected")}
	b,err:=io.ReadAll(io.LimitReader(f,MaxContent+1));if err!=nil{return nil,false,err};if len(b)>MaxContent{return nil,false,fmt.Errorf("target exceeds size limit")};return b,true,nil
}
func fileHash(b []byte)string{return fmt.Sprintf("%x",sha256Sum(b))}
func sha256Sum(b []byte)[]byte{h:=sha256.Sum256(b);return h[:]}
func atomicReplace(parent int,name string,b []byte,exists bool,allowedGID int)error{
	var rnd [16]byte;if _,err:=rand.Read(rnd[:]);err!=nil{return err};tmp:=fmt.Sprintf(".ms-helper-%x",rnd[:])
	fd,err:=unix.Openat(parent,tmp,unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW,0600);if err!=nil{return err}
	if err=unix.Fchown(fd,0,allowedGID);err!=nil{unix.Close(fd);_ = unix.Unlinkat(parent,tmp,0);return err}
	if err=unix.Fchmod(fd,0640);err!=nil{unix.Close(fd);_ = unix.Unlinkat(parent,tmp,0);return err}
	f:=os.NewFile(uintptr(fd),tmp);ok:=false;defer func(){_ = f.Close();if !ok{_ = unix.Unlinkat(parent,tmp,0)}}()
	if _,err=f.Write(b);err!=nil{return err};if err=f.Sync();err!=nil{return err};if err=f.Close();err!=nil{return err}
	if exists{err=unix.Renameat(parent,tmp,parent,name)}else{err=unix.Renameat2(parent,tmp,parent,name,unix.RENAME_NOREPLACE)}
	if err!=nil{return err};if err=unix.Fsync(parent);err!=nil{return err};ok=true;return nil
}
func(s *Server)Serve(ctx context.Context)error{
	root,err:=rootFD(s.Root,s.AllowedGID);if err!=nil{return fmt.Errorf("validate privileged managed root: %w",err)};defer unix.Close(root)
	socketDir:=filepath.Dir(s.Socket)
	dirfd,err:=unix.Open(socketDir,unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW,0);if err!=nil{return fmt.Errorf("open helper socket directory: %w",err)}
	var dst unix.Stat_t
	if err=unix.Fstat(dirfd,&dst);err!=nil{unix.Close(dirfd);return err}
	_ = unix.Close(dirfd)
	if dst.Uid!=0||int(dst.Gid)!=s.AllowedGID||dst.Mode&0777!=0750{return fmt.Errorf("helper socket directory ownership or permissions rejected")}
	var old unix.Stat_t
	if err=unix.Lstat(s.Socket,&old);err==nil{
		if old.Mode&unix.S_IFMT!=unix.S_IFSOCK||old.Uid!=0{return fmt.Errorf("refusing to remove unexpected existing helper socket path")}
		if err=unix.Unlink(s.Socket);err!=nil{return err}
	}else if err!=unix.ENOENT{return err}
	addr:=&net.UnixAddr{Name:s.Socket,Net:"unix"};ln,err:=net.ListenUnix("unix",addr);if err!=nil{return err};defer func(){ln.Close();_ = os.Remove(s.Socket)}()
	if err=os.Chown(s.Socket,0,s.AllowedGID);err!=nil{return err};if err=os.Chmod(s.Socket,0660);err!=nil{return err}
	sem:=make(chan struct{},8)
	var handlers sync.WaitGroup
	for{
		_ = ln.SetDeadline(time.Now().Add(time.Second))
		conn,acceptErr:=ln.AcceptUnix()
		if acceptErr!=nil{
			if ne,ok:=acceptErr.(net.Error);ok&&ne.Timeout(){
				select{case<-ctx.Done():_ = ln.Close();handlers.Wait();return nil;default:continue}
			}
			_ = ln.Close()
			handlers.Wait()
			return acceptErr
		}
		select{
		case sem<-struct{}{}:
			handlers.Add(1)
			go func(c *net.UnixConn){defer handlers.Done();defer func(){<-sem}();s.handle(c,root)}(conn)
		default:
			_ = conn.Close()
		}
	}
}
func(s *Server)handle(c *net.UnixConn,root int){
	defer c.Close()
	raw,err:=c.SyscallConn();if err!=nil{return};var cred *unix.Ucred
	if err=raw.Control(func(fd uintptr){cred,err=unix.GetsockoptUcred(int(fd),unix.SOL_SOCKET,unix.SO_PEERCRED)});err!=nil||cred==nil||cred.Uid!=s.AllowedUID||int(cred.Gid)!=s.AllowedGID{_ = json.NewEncoder(c).Encode(Response{Error:"peer credentials rejected"});return}
	_ = c.SetDeadline(time.Now().Add(5*time.Second))
	reader:=bufio.NewReader(io.LimitReader(c,MaxContent*2+8192));dec:=json.NewDecoder(reader);dec.DisallowUnknownFields()
	var req Request
	if err=dec.Decode(&req);err!=nil{_ = json.NewEncoder(c).Encode(Response{Error:"invalid request"});return}
	var extra any;if err=dec.Decode(&extra);err!=io.EOF{_ = json.NewEncoder(c).Encode(Response{Error:"one request only"});return}
	if req.Version!=1||req.Action!="replace"&&req.Action!="delete"||len(req.Content)>MaxContent{_ = json.NewEncoder(c).Encode(Response{Error:"unsupported request"});return}
	parent,name,err:=parentFD(root,req.Path,s.AllowedGID);if err!=nil{_ = json.NewEncoder(c).Encode(Response{Error:"path rejected"});return};defer unix.Close(parent)
	before,exists,err:=current(parent,name,s.AllowedGID);if err!=nil||exists!=req.ExpectedExists||fileHash(before)!=req.ExpectedSHA256{_ = json.NewEncoder(c).Encode(Response{Error:"target changed since reviewed plan"});return}
	if req.Action=="replace"{err=atomicReplace(parent,name,req.Content,exists,s.AllowedGID)}else{if !exists{err=fmt.Errorf("delete target does not exist")}else{err=unix.Unlinkat(parent,name,0);if err==nil{err=unix.Fsync(parent)}}}
	if err!=nil{_ = json.NewEncoder(c).Encode(Response{Error:"privileged file operation failed"});return}
	_ = json.NewEncoder(c).Encode(Response{OK:true})
}
func Apply(ctx context.Context,socket string,req Request)error{
	d:=net.Dialer{Timeout:3*time.Second};conn,err:=d.DialContext(ctx,"unix",socket);if err!=nil{return err};defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(6*time.Second))
	if err=json.NewEncoder(conn).Encode(req);err!=nil{return err}
	if err=conn.(*net.UnixConn).CloseWrite();err!=nil{return err}
	var resp Response;if err=json.NewDecoder(io.LimitReader(conn,4096)).Decode(&resp);err!=nil{return err};if !resp.OK{return fmt.Errorf("privileged helper rejected request: %s",resp.Error)};return nil
}
