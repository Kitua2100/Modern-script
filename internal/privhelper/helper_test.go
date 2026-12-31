package privhelper

import "testing"

func TestCleanPathRejectsTraversalAndAmbiguousPaths(t *testing.T){
	for _,p:=range []string{"","/etc/passwd","../escape","a/../b","a//b","a\\b","./x","a/."}{
		if err:=cleanPath(p);err==nil{t.Fatalf("unsafe path accepted: %q",p)}
	}
	for _,p:=range []string{"config.conf","services/nginx.conf","var/app/settings.json"}{
		if err:=cleanPath(p);err!=nil{t.Fatalf("valid path rejected %q: %v",p,err)}
	}
}
