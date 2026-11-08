import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


CGI_DIR = Path(__file__).resolve().parents[1] / "files/srv/cisco/www/cgi-bin"


class DashboardCgiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.state = root / "state"
        self.runtime = root / "runtime"
        self.calendar = root / "calendar"
        for directory in (
            self.state / "status",
            self.state / "messages",
            self.state / "settings",
            self.runtime,
            self.calendar,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self.store = root / "store"
        self.store.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in\n"
            "  command) printf '42-7\\n' ;;\n"
            "  config) printf '%s\\n' \"$3\" > \"$CISCO_STATE_DIR/settings/$2\" ;;\n"
            "  read-message) sed 's/^Read: no$/Read: yes/' "
            "\"$CISCO_STATE_DIR/messages/$2\" > \"$CISCO_STATE_DIR/messages/$2.new\"; "
            "mv \"$CISCO_STATE_DIR/messages/$2.new\" \"$CISCO_STATE_DIR/messages/$2\" ;;\n"
            "esac\n"
        )
        self.store.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update(
            CALENDAR_DIR=str(self.calendar),
            CISCO_STATE_DIR=str(self.state),
            CISCO_STATUS_DIR=str(self.runtime),
            CISCO_STORE=str(self.store),
        )

    def tearDown(self):
        self.temporary.cleanup()

    def run_cgi(self, name, *, method="GET", body="", headers=None):
        environment = self.env.copy()
        environment["REQUEST_METHOD"] = method
        environment["CONTENT_LENGTH"] = str(len(body.encode()))
        environment.update(headers or {})
        result = subprocess.run(
            ["/bin/sh", str(CGI_DIR / name)],
            env=environment,
            input=body.encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        return result.stdout.split(b"\r\n\r\n", 1)[1]

    def test_api_returns_structured_live_state(self):
        now = int(time.time())
        (self.runtime / "pbx-status").write_text(
            "PBX: running\n1001: registered, reachable\n"
        )
        (self.state / "status" / "mac_epoch").write_text(f"{now}\n")
        (self.state / "status" / "mac-summary").write_text("Mac running 2.0 hours\n")
        (self.state / "status" / "mac.txt").write_text("Mac running 2.0 hours\nLoad 0.20\n")
        (self.state / "status" / "weather_epoch").write_text(f"{now}\n")
        (self.state / "status" / "weather.json").write_text(
            '{"current":{"temperature_2m":29,"weather_code":2}}\n'
        )
        (self.calendar / "meta_epoch").write_text(f"{now}\n")
        (self.calendar / "status").write_text("ok\n")
        (self.calendar / "snapshot.json").write_text('{"events":[]}\n')
        (self.state / "messages" / "index").write_text("msg-1\n")
        (self.state / "messages" / "msg-1").write_text(
            "From: 1003\nTo: 1001\nDate: 2026-11-08 18:00\n"
            "Read: no\nText: Hello \"desk\"\n"
        )
        (self.state / "settings" / "reminders_enabled").write_text("0\n")
        (self.state / "settings" / "reminder_lead").write_text("5\n")

        payload = json.loads(self.run_cgi("hub-api"))

        self.assertTrue(payload["phone"]["online"])
        self.assertEqual(payload["endpoints"]["1001"], "registered, reachable")
        self.assertTrue(payload["mac"]["fresh"])
        self.assertEqual(payload["weather"]["data"]["current"]["weather_code"], 2)
        self.assertEqual(payload["calendar"]["status"], "ok")
        self.assertEqual(payload["messages"][0]["text"], 'Hello "desk"')

    def test_action_rejects_unmarked_requests(self):
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=reminders-enable",
            )
        )
        self.assertFalse(output["ok"])

    def test_action_updates_reminder_config(self):
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=reminders-lead-10",
                headers={"HTTP_ORIGIN": "http://192.0.2.1:8089"},
            )
        )
        self.assertTrue(output["ok"])
        self.assertEqual((self.state / "settings" / "reminder_lead").read_text(), "10\n")

    def test_action_accepts_same_origin_when_uhttpd_drops_custom_header(self):
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=reminders-lead-15",
                headers={"HTTP_ORIGIN": "http://192.0.2.1:8089"},
            )
        )
        self.assertTrue(output["ok"])
        self.assertEqual((self.state / "settings" / "reminder_lead").read_text(), "15\n")

    def test_action_rejects_foreign_origin_without_marker(self):
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=reminders-enable",
                headers={"HTTP_ORIGIN": "https://example.com"},
            )
        )
        self.assertFalse(output["ok"])

    def test_browser_can_mark_inbound_message_as_read(self):
        message = self.state / "messages" / "msg-1"
        message.write_text(
            "From: 1003\nTo: 1001\nDate: 2026-11-08 18:00\n"
            "Read: no\nText: Hello\n"
        )
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=message-read&id=msg-1",
                headers={"HTTP_ORIGIN": "http://192.0.2.1:8089"},
            )
        )

        self.assertTrue(output["ok"])
        self.assertIn("Read: yes\n", message.read_text())

    def test_browser_cannot_mark_outbound_message_as_read(self):
        message = self.state / "messages" / "outbound"
        message.write_text(
            "From: 1001\nTo: 1002\nDate: 2026-11-08 18:00\n"
            "Read: no\nText: Hello\n"
        )
        output = json.loads(
            self.run_cgi(
                "hub-action",
                method="POST",
                body="action=message-read&id=outbound",
                headers={"HTTP_ORIGIN": "http://192.0.2.1:8089"},
            )
        )

        self.assertFalse(output["ok"])
        self.assertIn("Read: no\n", message.read_text())


if __name__ == "__main__":
    unittest.main()
