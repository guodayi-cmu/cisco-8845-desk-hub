"""Native Codex subscription Voice through the existing open-source WebRTC bridge.

No GUI shortcut, separate ASR/TTS service, API key, or system audio change.
The selected MIT upstream modules are pinned under references/repos.
"""
import argparse
import asyncio
import json
import logging
import os
import shutil
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(__file__).resolve().parent / "vendor"
sys.path.insert(0, str(UPSTREAM))
from bridge.app_server import CodexAppServer
from bridge.realtime import RealtimeSession

BUNDLED_CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
CODEX = os.environ.get("CODEX_BIN") or shutil.which("codex") or str(BUNDLED_CODEX)
DAEMON_SOCKET = Path(os.environ.get("CODEX_DAEMON_SOCKET",
    str(Path.home() / ".codex/app-server-control/app-server-control.sock")))


async def ensure_task_daemon():
    # The official command is idempotent and checks the running daemon; socket
    # existence alone cannot distinguish a healthy service from a stale file.
    process = await asyncio.create_subprocess_exec(
        str(CODEX), "app-server", "daemon", "start",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        await asyncio.wait_for(process.communicate(), 45)
    except BaseException:
        if process.returncode is None:
            process.terminate()
            await process.wait()
        raise
    if process.returncode != 0 or not DAEMON_SOCKET.exists():
        raise RuntimeError("Could not start the local Codex task service")


class PhoneCodexServer(CodexAppServer):
    """Keep the user's existing Codex configuration and approval policy.

    Upstream's HTTP Home Assistant service forbids ANY configured MCP. This
    local phone adapter has no HTTP service and keeps the user's existing MCP
    configuration. It retains upstream's rejection of interactive approvals;
    it never silently approves a permission request from a call.
    """
    async def call(self, method, params=None, **kwargs):
        if method == "initialize":
            params = dict(params or {})
            params["clientInfo"] = {"name": "cisco_8845_phone",
                                    "title": "Cisco 8845 Voice", "version": "0.2.0"}
        return await super().call(method, params, **kwargs)

    async def start(self):
        await ensure_task_daemon()
        await super().start()

    async def assert_no_configured_mcp_servers(self):
        # This is the local adapter's explicit difference from the upstream
        # Home Assistant service; do not modify global config or permissions.
        return


def make_rpc(cwd=ROOT):
    # The owned subprocess is now only a JSONL/Unix-WebSocket transport. Closing
    # a phone window kills this relay, never the daemon executing Codex tasks.
    return PhoneCodexServer([sys.executable, str(Path(__file__).with_name("native_transport.py")),
                            "--socket", str(DAEMON_SOCKET)],
                            cwd=cwd, request_timeout=45, tool_timeout=30)


class PhoneRealtimeSession(RealtimeSession):
    """Explicitly stop even if hangup interrupts the initial start RPC."""
    async def start(self, **kwargs):
        self._phone_start_attempted = True
        return await super().start(**kwargs)

    async def stop(self):
        task = getattr(self, "_phone_stop_task", None)
        if task is None:
            task = self._phone_stop_task = asyncio.create_task(self._phone_stop())
        return await asyncio.shield(task)

    async def _phone_stop(self):
        # Upstream only sends stop after its complete WebRTC handshake. A
        # telephone can hang up during negotiation, so always address the
        # attempted session explicitly; this RPC cannot start another call.
        self._started = False
        async def remote_stop():
            if getattr(self, "_phone_start_attempted", False):
                await self.rpc.call("thread/realtime/stop",
                                    {"threadId": self.thread_id}, timeout=5)
        results=await asyncio.gather(remote_stop(), super().stop(),return_exceptions=True)
        for result in results:
            if isinstance(result,BaseException):raise result


async def probe(output):
    rpc = make_rpc()
    session = None
    report = {"kind": "native-codex-webrtc", "physical_microphone": False,
              "gui_hotkeys": False, "separate_speech_service": False}
    began = time.monotonic()
    try:
        await rpc.start()
        report["controller_start_seconds"] = round(time.monotonic() - began, 3)
        created = await rpc.call("thread/start", {"cwd": str(ROOT), "ephemeral": True})
        thread_id = created["thread"]["id"]
        report["thread_prepare_seconds"] = round(time.monotonic() - began, 3)
        session = PhoneRealtimeSession(rpc, thread_id, timeout=35, version="v3")
        session.set_input_buffer_limit(500)
        connected = time.monotonic()
        await session.start(include_startup_context=False,
                            client_managed_handoffs=False)
        report["native_connect_seconds"] = round(time.monotonic() - connected, 3)
        report["connected"] = True
        await asyncio.sleep(0.4)
    except Exception as error:
        report["connected"] = False
        report["error_type"] = type(error).__name__
        report["error"] = str(error)[:500]
    finally:
        if session:
            stopping = time.monotonic()
            await session.stop()
            report["stop_seconds"] = round(time.monotonic() - stopping, 3)
        await rpc.close()
        report["elapsed_seconds"] = round(time.monotonic() - began, 3)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("connected") else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("probe",))
    parser.add_argument("--output", type=Path,
                        default=ROOT / "build/native-probe.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    return asyncio.run(probe(args.output))


if __name__ == "__main__":
    raise SystemExit(main())
