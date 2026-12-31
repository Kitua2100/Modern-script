from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
import unittest


REPO = Path(__file__).resolve().parents[1]


class SetupCommandTests(unittest.TestCase):
    def run_setup(self, args, root):
        capture = root / "arguments.txt"
        bin_dir = root / "bin"
        bin_dir.mkdir(exist_ok=True)
        fake_python = bin_dir / "python3"
        fake_python.write_text(
            "#!/usr/bin/env bash\nprintf '%s\n' \"$@\" > \"$CAPTURE\"\n",
            encoding="utf-8",
        )
        fake_python.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
        env["CAPTURE"] = str(capture)
        result = subprocess.run(
            ["bash", str(REPO / "genz.sh"), "--setup", *args],
            text=True, capture_output=True, env=env,
        )
        recorded = capture.read_text(encoding="utf-8").splitlines() if capture.exists() else None
        return result, recorded

    def test_setup_without_validation_forwards_exact_arguments(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            clients = str(root / "clients.json")
            output = str(root / "candidate")
            result, recorded = self.run_setup([clients, output], root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(recorded, [
                str(REPO / "deployment/render-xray-ws.py"),
                "--prompt-domain", "--", clients, output,
            ])

    def test_setup_with_validation_forwards_validation_flag(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            clients = str(root / "clients.json")
            output = str(root / "candidate")
            result, recorded = self.run_setup(["--validate", clients, output], root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(recorded, [
                str(REPO / "deployment/render-xray-ws.py"),
                "--prompt-domain", "--validate", "--", clients, output,
            ])

    def test_setup_rejects_missing_or_extra_arguments(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            result, recorded = self.run_setup(["only-one.json"], root)
            self.assertEqual(result.returncode, 2)
            self.assertIsNone(recorded)
            self.assertIn("Usage:", result.stderr)

            extra_result, extra_recorded = self.run_setup(
                ["clients.json", "candidate", "unexpected"], root
            )
            self.assertEqual(extra_result.returncode, 2)
            self.assertIsNone(extra_recorded)
            self.assertIn("Usage:", extra_result.stderr)


if __name__ == "__main__":
    unittest.main()
