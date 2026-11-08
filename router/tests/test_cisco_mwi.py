from pathlib import Path
import os
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MWI = ROOT / "files/usr/libexec/cisco-mwi"


class CiscoMwiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.state = self.root / "state"
        self.messages = self.state / "messages"
        self.messages.mkdir(parents=True)
        self.config = self.root / "manager-user.conf"
        self.config.write_text("[cisco]\nsecret=test-secret\n")
        self.capture = self.root / "request.txt"
        self.response = self.root / "response.txt"
        self.response.write_bytes(
            b"Response: Success\r\n\r\n"
            b"Response: Success\r\nMessage: Mailbox status updated\r\n\r\n"
        )
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        fake_nc = bin_dir / "nc"
        fake_nc.write_text(
            "#!/bin/sh\n"
            'cat > "$CAPTURE"\n'
            'cat "$RESPONSE"\n'
        )
        fake_nc.chmod(0o755)
        self.environment = os.environ.copy()
        self.environment.update(
            AMI_CONFIG=str(self.config),
            AMI_SETTLE_SECONDS="0",
            CAPTURE=str(self.capture),
            CISCO_STATE_DIR=str(self.state),
            PATH=f"{bin_dir}:{self.environment['PATH']}",
            RESPONSE=str(self.response),
        )

    def tearDown(self):
        self.temporary.cleanup()

    def add_message(self, message_id, *, sender, recipient, read):
        (self.messages / message_id).write_text(
            f"From: {sender}\nTo: {recipient}\nDate: 2026-11-08 20:00\n"
            f"Read: {read}\nText: Test\n"
        )

    def run_sync(self):
        return subprocess.run(
            ["/bin/sh", str(MWI), "sync"],
            env=self.environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def test_publishes_unread_and_read_inbound_counts(self):
        self.add_message("new-1", sender="1002", recipient="1001", read="no")
        self.add_message("new-2", sender="1003", recipient="1001", read="no")
        self.add_message("old-1", sender="1002", recipient="1001", read="yes")
        self.add_message("outbound", sender="1001", recipient="1002", read="no")
        (self.messages / "index").write_text("new-1\nnew-2\nold-1\noutbound\n")

        result = self.run_sync()

        self.assertEqual(result.returncode, 0, result.stderr.decode())
        request = self.capture.read_bytes()
        self.assertIn(b"Action: MWIUpdate\r\n", request)
        self.assertIn(b"Mailbox: 1001@desk\r\n", request)
        self.assertIn(b"OldMessages: 1\r\n", request)
        self.assertIn(b"NewMessages: 2\r\n", request)

    def test_reports_manager_error(self):
        (self.messages / "index").write_text("")
        self.response.write_bytes(
            b"Response: Success\r\n\r\n"
            b"Response: Error\r\nMessage: MWI unavailable\r\n\r\n"
        )

        result = self.run_sync()

        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
