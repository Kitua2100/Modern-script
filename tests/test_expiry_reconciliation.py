from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lib.accounts import initialize
from lib.ssh_ownership import initialize_ownership
from premium import premium_expiry

reconcile = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "deployment" / "manage-ssh.py")
)["reconcile_keys"]


class ExpiryTest(unittest.TestCase):
    def test_utc_date_and_duration(self):
        self.assertEqual(premium_expiry("2028-02-29", 1835395200), 1835481600)
        self.assertEqual(premium_expiry("2", 100), 172900)
        for invalid in ("2027-02-29", "2028-02-28", "0"):
            with self.assertRaises(ValueError):
                premium_expiry(invalid, 1835395200)

    def test_only_inactive_verified_keys_are_removed(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        initialize_ownership(db)
        cases = (
            ("active", 200, 1), ("expired", 100, 1),
            ("disabled", 200, 0), ("conflict", 100, 1), ("deleted", None, 0),
        )
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            uids = {}
            for uid, (name, expiry, enabled) in enumerate(cases, start=1000):
                uids[name] = uid
                db.execute("INSERT INTO ssh_ownership VALUES (?, ?, ?)", (name, "msvpn_" + name, uid))
                if expiry is not None:
                    db.execute("INSERT INTO accounts VALUES (?, 'ssh', 'premium', ?, ?, 1)",
                               (name, expiry, enabled))
                (directory / ("msvpn_" + name)).touch()
            db.commit()

            def identity(name):
                return {"name": "msvpn_" + name, "uid": uids[name],
                        "status": "conflict" if name == "conflict" else "policy-compatible"}

            with patch.dict(reconcile.__globals__, {
                "inspect_identity": identity, "require_root_path": lambda path: None,
                "disconnect_workers": lambda targets: len(targets),
            }):
                self.assertEqual(reconcile(db, directory, 100), (3, ["conflict"], 3))
                self.assertEqual(reconcile(db, directory, 100), (0, ["conflict"], 3))
            self.assertEqual(sorted(p.name for p in directory.iterdir()),
                             ["msvpn_active", "msvpn_conflict"])
