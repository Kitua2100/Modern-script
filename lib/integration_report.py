"""Report pending expiry actions and transport prerequisites without mutation."""
from lib.enforcement_plan import expiry_actions
from lib.readiness import readiness
from lib.vpn_transport import tls_plan
from pathlib import Path

def integration_report(db, domain=None):
    report={"dependencies":readiness(),"pending_revocations":expiry_actions(db),"ssh_password_lifecycle":"integrated","other_protocol_live_enforcement":False}
    if domain:
        plan=tls_plan(domain)
        report["tls_files_present"]=all(Path(plan[k]).is_file() for k in ("certificate","private_key"))
    return report
