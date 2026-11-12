#!/usr/bin/env python3
"""Bounded 7001 SIP receiver using Codex native subscription Voice over WebRTC."""
import argparse
from array import array
import asyncio
from collections import deque
import contextlib
from datetime import datetime, timezone
import fcntl
import json
import hashlib
import logging
import os
from pathlib import Path
import signal
import sys
import tempfile
import threading
import time

from pjsip_audio import build_command, check_ports, private_ipv4, port, devices
from native_codex import make_rpc, PhoneRealtimeSession
import sounddevice as sd


def named_device(name, direction):
    matches = [i for i, device in enumerate(sd.query_devices())
               if device["name"] == name and device[f"max_{direction}_channels"] >= 1]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one virtual audio device named {name}")
    return matches[0]


class VirtualAudio:
    """Use only the two named buses; leave system defaults and physical I/O alone."""
    def __init__(self, session, emit):
        self.session, self.emit = session, emit
        self.loop = asyncio.get_running_loop()
        self.enabled = False
        self.pending = bytearray()
        self.lock = threading.Lock()
        self.input_bytes = self.output_bytes = self.dropped_input = 0
        self.input_peak = self.output_peak = 0
        self.input_max_abs = 0
        self.capture = self.playback = None
        self.engine_ready = asyncio.Event()

    def feed(self, data):
        if not self.enabled:
            return
        try:
            self.session.feed_audio(data)
        except Exception:
            # Keep current live audio instead of accumulating a growing delay.
            self.session.discard_pending_input()
            self.dropped_input += 1

    def capture_callback(self, data, frames, timing, status):
        if self.enabled:
            pcm = bytes(data)
            self.input_bytes += len(pcm)
            if any(pcm):
                self.input_peak += 1
                samples = array("h", pcm)
                self.input_max_abs = max(self.input_max_abs, max(abs(n) for n in samples))
            self.loop.call_soon_threadsafe(self.feed, pcm)

    def playback_callback(self, target, frames, timing, status):
        with self.lock:
            count = min(len(target), len(self.pending))
            target[:count] = self.pending[:count]
            target[count:] = bytes(len(target) - count)
            del self.pending[:count]

    async def start(self):
        self.capture = sd.RawInputStream(
            device=named_device("BlackHole 2ch", "input"), samplerate=24000,
            channels=1, dtype="int16", blocksize=480, latency="low",
            callback=self.capture_callback)
        self.playback = sd.RawOutputStream(
            device=named_device("BlackHole 16ch", "output"), samplerate=24000,
            channels=1, dtype="int16", blocksize=480, latency="low",
            callback=self.playback_callback)
        self.playback.start()
        self.capture.start()
        self.enabled = True

    async def receive(self):
        while True:
            pcm = await self.session.recv_audio()
            self.output_bytes += len(pcm)
            if any(pcm):
                self.output_peak += 1
            if not self.enabled:
                continue
            with self.lock:
                self.pending.extend(pcm)
                # 500 ms at 24 kHz mono PCM16; stale output must not queue for
                # seconds and destroy interruption responsiveness.
                if len(self.pending) > 24000:
                    del self.pending[:-24000]

    async def data_events(self):
        while True:
            raw = await self.session.recv_data_event()
            try:
                event = json.loads(raw)
            except (ValueError, TypeError):
                continue
            kind = event.get("type", "")
            if kind == "session.started":
                self.engine_ready.set()
            if kind == "input_audio_buffer.speech_started":
                with self.lock:
                    self.pending.clear()
                self.session.drain_audio_nowait()
            # Only event types are retained; no user transcripts or audio.
            if kind in {"input_audio_buffer.speech_started", "response.done", "session.started", "turn.created", "turn.done"}:
                self.emit("native_event", kind=kind)

    async def close(self):
        self.enabled = False
        for stream in (self.capture, self.playback):
            if stream:
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(stream.abort)
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(stream.close)
        with self.lock:
            self.pending.clear()
        self.emit("audio_totals", input_bytes=self.input_bytes,
                  output_bytes=self.output_bytes, input_nonzero_chunks=self.input_peak,
                  output_nonzero_chunks=self.output_peak, input_max_abs=self.input_max_abs,
                  dropped_input=self.dropped_input)


class Receiver:
    def __init__(self, args):
        self.args = args
        self.workspace = args.workspace.resolve(strict=True)
        key = hashlib.sha256(os.fsencode(self.workspace)).hexdigest()[:16]
        self.state = args.state_dir / key
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.run = Path(tempfile.mkdtemp(prefix="receiver-", dir=self.state))
        self.rpc = make_rpc(self.workspace)
        self.process = None
        self.call = None
        self.stop = asyncio.Event()
        self.write_lock = asyncio.Lock()
        self.sequence = 0
        self.disconnected_sequence = -1
        self.thread_id = None
        self.first_incoming_at = None
        self.pid_file = self.state / "listener.json"
        self.warm_task = None

    def emit(self, event, **fields):
        row = {"at": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
        with (self.run / "events.jsonl").open("a") as output:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)

    async def command(self, text):
        async with self.write_lock:
            if self.process and self.process.returncode is None:
                self.process.stdin.write(text.encode())
                await self.process.stdin.drain()

    async def prepare(self):
        await self.rpc.start()
        identity = self.state / "thread-id"
        if identity.is_file():
            self.thread_id = identity.read_text().strip()
            await self.rpc.call("thread/resume", {
                "threadId": self.thread_id, "cwd": str(self.workspace), "excludeTurns": True})
        else:
            created = await self.rpc.call("thread/start", {
                "cwd": str(self.workspace),
                "developerInstructions": "This is the dedicated Cisco 8845 voice conversation. Reply concisely "
                    "in the caller's language. Keep the configured approval policy. "
                    "Report device state or deployment only from verified tool results."})
            self.thread_id = created["thread"]["id"]
            identity.write_text(self.thread_id + "\n")
            identity.chmod(0o600)
        self.emit("standby_ready", thread_id=self.thread_id,
                  physical_audio=False, system_audio_changed=False, gui_hotkeys=False)

    async def connect_voice(self):
        began=time.monotonic()
        session=PhoneRealtimeSession(self.rpc,self.thread_id,version="v3",timeout=18)
        session.set_input_buffer_limit(250)
        audio=VirtualAudio(session,self.emit)
        workers=[]
        try:
            await session.start(include_startup_context=False,
                                client_managed_handoffs=False,
                                initial_items=[{"role":"developer","text":
                                    "Reply briefly in the caller's language. Hanging up or losing "
                                    "audio ends the call only. Continue accepted Codex tasks. "
                                    "Cancel a task only at the caller's explicit request."}])
            workers=[asyncio.create_task(audio.receive()),asyncio.create_task(audio.data_events())]
            await asyncio.wait_for(audio.engine_ready.wait(),12)
            self.emit("native_engine_ready",elapsed_seconds=round(time.monotonic()-began,3))
            return session,audio,workers
        except BaseException:
            await self.close_voice((session,audio,workers))
            raise

    async def close_voice(self,bundle):
        # This closes only audio and the realtime session. The shared task
        # daemon and its ordinary Codex turns stay alive after the phone ends.
        session,audio,workers=bundle
        for task in workers:task.cancel()
        await asyncio.gather(*workers,return_exceptions=True)
        await audio.close()
        stopping=time.monotonic()
        try:
            await session.stop()
            self.emit("native_stopped",elapsed_seconds=round(time.monotonic()-stopping,3))
        except Exception as error:
            self.emit("native_stop_unconfirmed",error_type=type(error).__name__)

    def prepare_warm_voice(self):
        self.emit("warm_preparing",metered_connection=True,physical_audio=False)
        self.warm_task=asyncio.create_task(self.connect_voice())

    async def handle_call(self, sequence):
        began = time.monotonic()
        bundle=None
        try:
            await self.command("a\n180\n")
            self.emit("native_start_requested", call=sequence)
            if self.args.warm:
                if self.warm_task is None:self.prepare_warm_voice()
                bundle=await self.warm_task
                self.warm_task=None
            else:
                bundle=await self.connect_voice()
            session,audio,workers=bundle
            if session.peer.pc.connectionState != "connected":
                await self.close_voice(bundle)
                bundle=await self.connect_voice()
                session,audio,workers=bundle
            await audio.start()
            await self.command("a\n200\n")
            self.emit("native_ready_answer_requested", call=sequence,
                      elapsed_seconds=round(time.monotonic() - began, 3))
            await session.append_speech("Codex is ready.")
            print("[8845] Codex Voice is connected.", flush=True)
            async def server_events():
                while True:
                    event = await session.next_event()
                    if event.get("method") in {"thread/realtime/closed", "thread/realtime/error"}:
                        self.emit("native_remote_ended", call=sequence)
                        return
            workers.append(asyncio.create_task(server_events()))
            done,_=await asyncio.wait(workers,return_when=asyncio.FIRST_COMPLETED)
            for task in done:task.result()
            await self.command("h\n")
        except asyncio.CancelledError:
            self.emit("call_cancelled", call=sequence)
            raise
        except Exception as error:
            self.emit("call_failed", call=sequence, error_type=type(error).__name__,
                      error=str(error)[:300])
            await self.command("h\n")
        finally:
            if bundle is not None:
                await self.close_voice(bundle)
            if self.args.warm and not self.stop.is_set():
                self.prepare_warm_voice()

    async def read_sip(self):
        while line := await self.process.stdout.readline():
            text = line.decode(errors="replace")
            # pjsua logs both internal and application state transitions. Use
            # only the internal INCOMING and app-level CONFIRMED/DISCONNCTD.
            if "State changed from NULL to INCOMING" in text:
                if self.call and not self.call.done():
                    await self.command("a\n486\n")
                    self.emit("call_refused_busy")
                    continue
                self.sequence += 1
                self.emit("sip_incoming", call=self.sequence)
                self.call = asyncio.create_task(self.handle_call(self.sequence))
            elif "state changed to CONFIRMED" in text:
                self.emit("sip_confirmed", call=self.sequence)
            elif ("state changed to DISCONNECTED" in text
                  or "State changed from" in text and "to DISCONNECTED" in text):
                if self.disconnected_sequence == self.sequence:
                    continue
                self.disconnected_sequence = self.sequence
                self.emit("sip_disconnected", call=self.sequence)
                if self.call and not self.call.done() and not self.call.cancelling():
                    self.call.cancel()
        self.stop.set()

    async def run_receiver(self):
        mapping = devices()
        check_ports(self.args.bind_ip, self.args.sip_port, self.args.rtp_port)
        self.pid_file.write_text(json.dumps({"pid":os.getpid(), "run":str(self.run),
                                            "bind_ip":self.args.bind_ip,
                                            "warm":self.args.warm,
                                            "expires_at":time.time()+self.args.seconds})+"\n")
        self.pid_file.chmod(0o600)
        # Stop remains responsive even during controller initialization.
        preparation = asyncio.create_task(self.prepare())
        cancelled = asyncio.create_task(self.stop.wait())
        try:
            done, _ = await asyncio.wait({preparation,cancelled},return_when=asyncio.FIRST_COMPLETED)
            if cancelled in done:
                preparation.cancel()
                await asyncio.gather(preparation,return_exceptions=True)
                return
            await preparation
        finally:
            cancelled.cancel()
            await asyncio.gather(cancelled,return_exceptions=True)
        if self.args.warm:
            self.prepare_warm_voice()
        command = build_command(self.args.bind_ip, mapping, "PCMU", self.args.seconds,
                                self.run / "pjsua.log", False,
                                self.args.sip_port, self.args.rtp_port)
        self.process = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, limit=512*1024)
        reader = asyncio.create_task(self.read_sip())
        print(f"[8845] 7001 is listening for {self.args.seconds} seconds. Ctrl-C closes the window.", flush=True)
        self.emit("listener_ready", bind_ip=self.args.bind_ip, sip_port=self.args.sip_port)
        try:
            await asyncio.wait_for(self.stop.wait(), self.args.seconds)
        except TimeoutError:
            self.emit("window_expired")
        finally:
            self.stop.set()
            if self.call and not self.call.done() and not self.call.cancelling():
                self.call.cancel()
            if self.call:
                await asyncio.gather(self.call, return_exceptions=True)
            if self.warm_task:
                if not self.warm_task.done():self.warm_task.cancel()
                try:
                    warm_bundle=await self.warm_task
                except (asyncio.CancelledError,Exception):
                    warm_bundle=None
                if warm_bundle:await self.close_voice(warm_bundle)
            if self.process.returncode is None:
                self.process.terminate()
                try:
                    await asyncio.wait_for(self.process.wait(),5)
                except TimeoutError:
                    self.process.kill()
                    await self.process.wait()
            reader.cancel()
            await asyncio.gather(reader,return_exceptions=True)
            await self.rpc.close()
            self.emit("listener_stopped")


async def main_async(args):
    receiver = Receiver(args)
    with (receiver.state / "listener.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise SystemExit("A phone receiver is already open for this workspace.") from error
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, receiver.stop.set)
        try:
            await receiver.run_receiver()
        finally:
            await receiver.rpc.close()
            receiver.pid_file.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path,
                        help="working directory of the dedicated phone conversation")
    parser.add_argument("--state-dir", type=Path,
                        default=Path.home() / "Library/Application Support/Cisco Desk Hub/voice")
    parser.add_argument("--bind-ip",type=private_ipv4,required=True)
    parser.add_argument("--sip-port",type=port,default=15160)
    parser.add_argument("--rtp-port",type=port,default=24200)
    parser.add_argument("--seconds",type=int,default=600)
    parser.add_argument("--warm",action="store_true",
                        help="preconnect native Voice during the explicit listening window; consumes connected Voice time")
    args=parser.parse_args()
    if not 60 <= args.seconds <= 3600:
        parser.error("seconds must be 60..3600")
    os.umask(0o077)
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
