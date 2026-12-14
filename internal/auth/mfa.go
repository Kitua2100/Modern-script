package auth

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha1"
	"encoding/base32"
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

func LoadOrCreateKey(path string) ([]byte,error) {
	if err:=os.MkdirAll(filepath.Dir(path),0700);err!=nil{return nil,err}
	if info,err:=os.Lstat(path);err==nil&&info.Mode()&os.ModeSymlink!=0{return nil,fmt.Errorf("MFA key must not be a symlink")}
	if b,err:=os.ReadFile(path);err==nil {
		info,e:=os.Stat(path);if e!=nil{return nil,e};if info.Mode().Perm()&0077!=0{return nil,fmt.Errorf("MFA key permissions must be 0600")}
		if len(b)!=32{return nil,fmt.Errorf("MFA key must contain 32 bytes")};return b,nil
	} else if !os.IsNotExist(err){return nil,err}
	key:=make([]byte,32);if _,err:=rand.Read(key);err!=nil{return nil,err}
	f,err:=os.OpenFile(path,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if err!=nil{return nil,err}
	if _,err=f.Write(key);err!=nil{_ = f.Close();return nil,err};if err=f.Sync();err!=nil{_ = f.Close();return nil,err};if err=f.Close();err!=nil{return nil,err}
	return key,nil
}
func encryptSecret(key,plain []byte)([]byte,error){block,err:=aes.NewCipher(key);if err!=nil{return nil,err};g,err:=cipher.NewGCM(block);if err!=nil{return nil,err};nonce:=make([]byte,g.NonceSize());if _,err=rand.Read(nonce);err!=nil{return nil,err};return append(nonce,g.Seal(nil,nonce,plain,nil)...),nil}
func decryptSecret(key,data []byte)([]byte,error){block,err:=aes.NewCipher(key);if err!=nil{return nil,err};g,err:=cipher.NewGCM(block);if err!=nil{return nil,err};if len(data)<g.NonceSize(){return nil,fmt.Errorf("invalid encrypted MFA secret")};return g.Open(nil,data[:g.NonceSize()],data[g.NonceSize():],nil)}
func newTOTPSecret()(string,error){b:=make([]byte,20);if _,err:=rand.Read(b);err!=nil{return "",err};return base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(b),nil}
func totpCode(secret string,at time.Time)(string,error){raw,err:=base32.StdEncoding.WithPadding(base32.NoPadding).DecodeString(strings.ToUpper(secret));if err!=nil{return "",err};counter:=uint64(at.Unix()/30);msg:=make([]byte,8);binary.BigEndian.PutUint64(msg,counter);m:=hmac.New(sha1.New,raw);_,_=m.Write(msg);sum:=m.Sum(nil);off:=sum[len(sum)-1]&0x0f;v:=(binary.BigEndian.Uint32(sum[off:off+4])&0x7fffffff)%1000000;return fmt.Sprintf("%06d",v),nil}

// matchingTOTPStep returns the exact accepted counter so callers can persist it
// and reject reuse, including reuse during the +/- one-step clock-skew window.
func matchingTOTPStep(secret,code string,now time.Time)(int64,bool){
	if len(code)!=6{return 0,false}
	current:=now.Unix()/30
	for d:=int64(-1);d<=1;d++{
		step:=current+d;if step<0{continue}
		want,err:=totpCode(secret,time.Unix(step*30,0).UTC())
		if err==nil&&hmac.Equal([]byte(want),[]byte(code)){return step,true}
	}
	return 0,false
}
func verifyTOTP(secret,code string,now time.Time)bool{_,ok:=matchingTOTPStep(secret,code,now);return ok}
func totpURI(secret,username string)string{return "otpauth://totp/Modern%20Script:"+username+"?secret="+secret+"&issuer=Modern%20Script&algorithm=SHA1&digits=6&period=30"}
