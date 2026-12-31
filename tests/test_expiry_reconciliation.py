import sqlite3
import unittest
from unittest.mock import patch

from lib.accounts import initialize
from lib.ssh_ownership import initialize_ownership
from lib.ssh_passwords import reconcile_accounts
from premium import premium_expiry


class ExpiryTest(unittest.TestCase):
    def test_utc_date_and_duration(self):
        self.assertEqual(premium_expiry("2028-02-29", 1835395200), 1835481600)
        self.assertEqual(premium_expiry("2", 100), 172900)
        for invalid in ("2027-02-29", "2028-02-28", "0"):
            with self.assertRaises(ValueError):
                premium_expiry(invalid, 1835395200)

    def test_reconciliation_locks_only_inactive_verified_accounts(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        initialize_ownership(db)
        cases = (
            ("active", 200, 1), ("expired", 100, 1),
            ("disabled", 200, 0), ("conflict", 100, 1), ("deleted", None, 0),
        )
        identities = {}
        for uid, (username, expiry, enabled) in enumerate(cases, start=1000):
            identities[username] = {"name": "msvpn_" + username, "uid": uid}
            db.execute("INSERT INTO ssh_ownership VALUES (?, ?, ?)",
                       (username, "msvpn_" + username, uid))
            if expiry is not None:
                db.execute("INSERT INTO accounts VALUES (?, 'ssh', 'premium', ?, ?, 1)",
                           (username, expiry, enabled))
        db.commit()

        def owned(_db, username):
            if username == "conflict":
                raise ValueError("ownership mismatch")
            return identities[username]["name"], {
                **identities[username], "status": "policy-compatible"
            }

        with patch("lib.ssh_passwords._root"), \
             patch("lib.ssh_passwords._owned", side_effect=owned), \
             patch("lib.ssh_passwords._is_locked", return_value=False), \
             patch("lib.ssh_passwords._run") as run, \
             patch("lib.ssh_passwords.disconnect_workers", side_effect=lambda uids: len(uids)):
            result = reconcile_accounts(db, now=100)

        self.assertEqual(result, (3, ["conflict"], 3))
        self.assertEqual(run.call_count, 3)
