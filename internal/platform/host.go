package platform
import("bufio";"fmt";"os";"runtime";"strings")
type Host struct {
	ID string `json:"id"`
	Name string `json:"name"`
	Version string `json:"version"`
	VersionID string `json:"version_id"`
	PrettyName string `json:"pretty_name"`
	Architecture string `json:"architecture"`
	Supported bool `json:"supported"`
}
func Detect()(Host,error){h:=parseRelease("/etc/os-release");if h.ID==""{return Host{},fmt.Errorf("could not identify Linux distribution from /etc/os-release")};return h,nil}
func parseRelease(path string)Host{f,err:=os.Open(path);if err!=nil{return Host{}};defer f.Close();v:=map[string]string{};sc:=bufio.NewScanner(f);for sc.Scan(){line:=strings.TrimSpace(sc.Text());if line==""||strings.HasPrefix(line,"#"){continue};k,x,ok:=strings.Cut(line,"=");if ok{v[k]=strings.Trim(strings.TrimSpace(x),"\"'")}};if sc.Err()!=nil{return Host{}};id:=strings.ToLower(v["ID"]);return Host{ID:id,Name:v["NAME"],Version:v["VERSION"],VersionID:v["VERSION_ID"],PrettyName:v["PRETTY_NAME"],Architecture:runtime.GOARCH,Supported:id=="ubuntu"||id=="debian"}}
