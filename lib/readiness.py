"""Read-only integration readiness report."""
import shutil
import os

def readiness():
    return {name: bool(shutil.which(name)) for name in
            ("python3","ssh","sshd","useradd","groupadd","xray","openvpn","wg","nginx","certbot","systemctl")}

def show_readiness():
    print("Dependency presence only; not a service health check.")
    for name, present in readiness().items():
        print(name, "available" if present else "missing")
    print("Administrator:", os.geteuid() == 0)
