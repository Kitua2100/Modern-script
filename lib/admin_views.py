"""Read-only dashboard and Telegram command authorization."""
def telegram_command(update, allowed_ids):
    message = update.get("message", {})
    sender = message.get("from", {}).get("id")
    chat = message.get("chat", {})
    if type(sender) is not int or sender not in allowed_ids or chat.get("type") != "private" or chat.get("id") != sender:
        return None
    command = message.get("text")
    return command if command in ("/status", "/help") else None

def dashboard_counts(db, now):
    return dict(db.execute("""SELECT CASE WHEN expires_at <= ? THEN 'expired'
        WHEN enabled=1 THEN 'enabled' ELSE 'disabled' END AS state, COUNT(*)
        FROM accounts GROUP BY state""",(now,)).fetchall())

def initialize_resellers(db):
    db.execute("CREATE TABLE IF NOT EXISTS reseller_assignments (username TEXT PRIMARY KEY, reseller TEXT NOT NULL)")

def reseller_accounts(db, reseller):
    if not isinstance(reseller,str) or not reseller:
        raise ValueError("Missing reseller identity")
    return db.execute("""SELECT a.username,a.protocol,a.expires_at,a.enabled
        FROM accounts a JOIN reseller_assignments r ON a.username=r.username
        WHERE r.reseller=? ORDER BY a.username""",(reseller,)).fetchall()
