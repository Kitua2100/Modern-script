"""Validate candidate configurations without starting or restarting services."""
import json
import os
import subprocess
import tempfile

def validate_xray(config, executable="/usr/local/bin/xray"):
    if not os.path.isabs(executable):
        raise ValueError("Absolute executable path required")
    with tempfile.TemporaryDirectory() as directory:
        path=os.path.join(directory,"config.json")
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as stream:
            json.dump(config,stream)
        result=subprocess.run([executable,"run","-test","-config",path],capture_output=True,timeout=30)
        if result.returncode:
            raise ValueError("Xray rejected candidate configuration")
    return True

def xray_document(inbounds):
    ports=set()
    tags=set()
    for item in inbounds:
        if item.get("listen") != "127.0.0.1" or item["port"] in ports or item["tag"] in tags:
            raise ValueError("Unsafe or conflicting inbound")
        ports.add(item["port"])
        tags.add(item["tag"])
    return {"log":{"loglevel":"warning"},"inbounds":inbounds,"outbounds":[{"protocol":"freedom","tag":"direct"}]}
