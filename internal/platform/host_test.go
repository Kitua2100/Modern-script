package platform
import("os";"path/filepath";"testing")
func TestParseUbuntuRelease(t *testing.T){p:=filepath.Join(t.TempDir(),"os-release");if e:=os.WriteFile(p,[]byte("ID=ubuntu\nNAME=\"Ubuntu\"\nVERSION_ID=\"24.04\"\nPRETTY_NAME=\"Ubuntu 24.04 LTS\"\n"),0600);e!=nil{t.Fatal(e)};h:=parseRelease(p);if h.ID!="ubuntu"||h.VersionID!="24.04"||!h.Supported{t.Fatalf("host=%+v",h)}}
func TestDebianSupportedAndUnknownRejected(t *testing.T){for _,tc:=range []struct{id string;ok bool}{{"debian",true},{"arch",false}}{p:=filepath.Join(t.TempDir(),"os-release");_ = os.WriteFile(p,[]byte("ID="+tc.id+"\n"),0600);if got:=parseRelease(p).Supported;got!=tc.ok{t.Fatalf("%s supported=%v",tc.id,got)}}}
