from pathlib import Path
import signal
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lib import ssh_sessions


class SSHSessionTest(unittest.TestCase):
    def test_only_matching_openssh_workers_receive_a_signal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for pid, uid, program in (
                (100, 1001, "/usr/sbin/sshd"),
                (101, 1002, "/usr/sbin/sshd"),
                (102, 1001, "/usr/bin/sleep"),
                (103, 0, "/usr/sbin/sshd"),
            ):
                process = root / str(pid)
                process.mkdir()
                (process / "status").write_text(f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
                (process / "exe").symlink_to(program)

            with patch.object(ssh_sessions, "Path", return_value=root), \
                 patch.object(ssh_sessions.os, "pidfd_open", side_effect=lambda pid: pid, create=True), \
                 patch.object(ssh_sessions.os, "close") as close, \
                 patch.object(ssh_sessions.signal, "pidfd_send_signal", create=True) as send:
                self.assertEqual(ssh_sessions.disconnect_workers({1001}), 1)
                send.assert_called_once_with(100, signal.SIGTERM)
                self.assertEqual({call.args[0] for call in close.call_args_list}, {100, 102})

    def test_system_uid_is_rejected(self):
        with self.assertRaises(ValueError):
            ssh_sessions.disconnect_workers({0})
