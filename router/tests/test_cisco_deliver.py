from pathlib import Path
import os
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DELIVER = ROOT / "files/usr/libexec/cisco-deliver"


class CiscoDeliverTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.config = self.root / "manager-user.conf"
        self.config.write_text("[cisco]\nsecret=test-secret\n")
        self.capture = self.root / "request.txt"
        self.response = self.root / "response.txt"
        self.response.write_bytes(b"Response: Success\r\n\r\n")
        self.fake_nc = self.bin_dir / "nc"
        self.fake_nc.write_text(
            "#!/bin/sh\n"
            'cat > "$CAPTURE"\n'
            'cat "$RESPONSE"\n'
        )
        self.fake_nc.chmod(0o755)
        self.environment = os.environ.copy()
        self.environment.update(
            AMI_CONFIG=str(self.config),
            AMI_SETTLE_SECONDS="0",
            CAPTURE=str(self.capture),
            PATH=f"{self.bin_dir}:{self.environment['PATH']}",
            RESPONSE=str(self.response),
        )

    def tearDown(self):
        self.temporary.cleanup()

    def run_deliver(self, target="1002", body="Hello desk"):
        return subprocess.run(
            ["/bin/sh", str(DELIVER), target, body],
            env=self.environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def test_sends_manager_message_without_command_shell(self):
        self.response.write_bytes(
            b"Response: Success\r\n\r\n"
            b"Response: Success\r\nMessage: Message successfully sent\r\n\r\n"
        )
        result = self.run_deliver(body="Hello $HOME; `touch nope`")

        self.assertEqual(result.returncode, 0, result.stderr.decode())
        request = self.capture.read_bytes()
        self.assertIn(b"Action: MessageSend\r\n", request)
        self.assertIn(b"Destination: pjsip:1002\r\n", request)
        self.assertIn(b"To: sip:1002@192.0.2.1\r\n", request)
        self.assertIn(b"From: sip:1001@192.0.2.1\r\n", request)
        self.assertIn(b"Body: Hello $HOME; `touch nope`\r\n", request)

    def test_reports_delivery_error(self):
        self.response.write_bytes(
            b"Response: Success\r\n\r\n"
            b"Response: Error\r\nMessage: Endpoint offline\r\n\r\n"
        )
        result = self.run_deliver()

        self.assertNotEqual(result.returncode, 0)

    def test_rejects_unknown_destination_before_opening_ami(self):
        result = self.run_deliver(target="1999")

        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.capture.exists())


if __name__ == "__main__":
    unittest.main()
