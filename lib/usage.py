"""Persistent usage accounting from trusted cumulative counter samples."""
def initialize_usage(db):
    db.execute("""CREATE TABLE IF NOT EXISTS usage (
        username TEXT PRIMARY KEY, total INTEGER NOT NULL DEFAULT 0,
        last_counter INTEGER NOT NULL, generation TEXT NOT NULL,
        quota INTEGER CHECK(quota > 0), connection_limit INTEGER CHECK(connection_limit > 0)
    )""")

def record_sample(db, username, counter, generation):
    if type(counter) is not int or not 0 <= counter <= 2**63-1 or not isinstance(generation,str) or not generation:
        raise ValueError("Invalid counter sample")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT total,last_counter,generation FROM usage WHERE username=?", (username,)).fetchone()
        if row is None:
            db.execute("INSERT INTO usage(username,total,last_counter,generation) VALUES (?,0,?,?)",(username,counter,generation))
            return 0
        total,last,old = row
        if old != generation or counter < last:
            raise ValueError("Counter discontinuity requires reconciliation")
        total += counter-last
        db.execute("UPDATE usage SET total=?,last_counter=? WHERE username=?",(total,counter,username))
        return total

def set_limits(db, username, quota, connection_limit):
    for value in (quota,connection_limit):
        if value is not None and (type(value) is not int or value <= 0):
            raise ValueError("Invalid limit")
    with db:
        if db.execute("UPDATE usage SET quota=?,connection_limit=? WHERE username=?",(quota,connection_limit,username)).rowcount != 1:
            raise ValueError("Missing usage record")

def admission_allowed(db, username, active_connections):
    if type(active_connections) is not int or active_connections < 0:
        raise ValueError("Invalid connection count")
    row = db.execute("SELECT total,quota,connection_limit FROM usage WHERE username=?",(username,)).fetchone()
    if row is None:
        return False
    total,quota,limit=row
    return (quota is None or total < quota) and (limit is None or active_connections < limit)
