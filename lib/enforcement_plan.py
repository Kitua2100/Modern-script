"""Read-only enforcement decisions; callers must implement protocol revocation."""
import time

def expiry_actions(db, now=None):
    now = int(time.time()) if now is None else now
    return [{"username":u,"protocol":p,"action":"revoke"} for u,p in db.execute(
        "SELECT username,protocol FROM accounts WHERE expires_at <= ? OR enabled=0 ORDER BY username",(now,))]

def online_summary(samples, now, max_age=30):
    if type(max_age) is not int or max_age <= 0:
        raise ValueError("Invalid freshness window")
    result={}
    for username,count,observed in samples:
        if type(count) is not int or count < 0 or not 0 <= now-observed <= max_age:
            result[username]=None
        elif username in result:
            raise ValueError("Duplicate observation")
        else:
            result[username]=count
    return result
