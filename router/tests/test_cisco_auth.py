from pathlib import Path
import os
import subprocess
import tempfile
import unittest


CGI = Path(__file__).resolve().parents[1] / "files/srv/cisco/www/cgi-bin/cisco-auth"


class CiscoAuthTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.state = Path(self.temporary.name)
        credentials = self.state / "cgi-auth"
        credentials.write_text("test-user\ntest-password\nSEP020000000020\n192.0.2.20\n")
        credentials.chmod(0o600)

    def tearDown(self):
        self.temporary.cleanup()

    def run_auth(self, query, remote="192.0.2.20"):
        env = os.environ.copy()
        env.update(
            QUERY_STRING=query,
            REMOTE_ADDR=remote,
            CISCO_STATE_DIR=str(self.state),
        )
        result = subprocess.run(
            ["/bin/sh", str(CGI)],
            env=env,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return result.stdout.split(b"\r\n\r\n", 1)[1].decode()

    def test_authorizes_only_the_provisioned_phone(self):
        self.assertEqual(
            self.run_auth(
                "UserID=test-user&Password=test-password&devicename=SEP020000000020"
            ),
            "AUTHORIZED",
        )

    def test_rejects_other_peers_devices_and_credentials(self):
        cases = (
            ("UserID=test-user&Password=test-password&devicename=SEP020000000020", "192.0.2.50"),
            ("UserID=test-user&Password=test-password&devicename=SEP000000000000", "192.0.2.20"),
            ("UserID=test-user&Password=wrong&devicename=SEP020000000020", "192.0.2.20"),
        )
        for query, remote in cases:
            with self.subTest(query=query, remote=remote):
                self.assertEqual(self.run_auth(query, remote), "UNAUTHORIZED")


if __name__ == "__main__":
    unittest.main()
