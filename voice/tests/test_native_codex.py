import asyncio
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_codex import PhoneRealtimeSession, make_rpc
from native_receiver import named_device,Receiver


class Subscription:
    def __init__(self):self.closed=False
    def close(self):self.closed=True


class Rpc:
    def __init__(self,fail=False):self.calls=[];self.subscription=Subscription();self.fail=fail
    def subscribe(self):return self.subscription
    async def call(self,method,params,**kwargs):
        self.calls.append((method,params))
        await asyncio.sleep(0)
        if self.fail:raise RuntimeError("simulated stop failure")
        return {}


class Peer:
    def __init__(self):self.closes=0
    async def close(self):
        await asyncio.sleep(.01)
        self.closes+=1


class NativeLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def receiver(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        return Receiver(SimpleNamespace(warm=False, workspace=Path(temporary),
                                        state_dir=Path(temporary) / "state"))

    async def test_hangup_during_negotiation_explicitly_stops_native_session_once(self):
        rpc=Rpc();peer=Peer();session=PhoneRealtimeSession(rpc,"phone",peer=peer)
        session._phone_start_attempted=True
        self.assertFalse(session._started)
        await asyncio.gather(session.stop(),session.stop())
        self.assertEqual(rpc.calls,[("thread/realtime/stop",{"threadId":"phone"})])
        self.assertEqual(peer.closes,1)
        self.assertTrue(rpc.subscription.closed)

    async def test_remote_stop_failure_still_finishes_local_peer_cleanup(self):
        rpc=Rpc(fail=True);peer=Peer();session=PhoneRealtimeSession(rpc,"phone",peer=peer)
        session._phone_start_attempted=True
        with self.assertRaises(RuntimeError):await session.stop()
        self.assertEqual(peer.closes,1)
        self.assertTrue(rpc.subscription.closed)

    async def test_handset_hangup_leaves_task_connection_open(self):
        receiver = self.receiver()
        receiver.emit = lambda *args, **kwargs: None
        receiver.rpc = SimpleNamespace(close=AsyncMock())
        session = SimpleNamespace(stop=AsyncMock())
        audio = SimpleNamespace(close=AsyncMock())
        async def audio_worker():
            await asyncio.Future()
        worker = asyncio.create_task(audio_worker())
        await receiver.close_voice((session, audio, [worker]))
        session.stop.assert_awaited_once()
        audio.close.assert_awaited_once()
        self.assertTrue(worker.cancelled())
        receiver.rpc.close.assert_not_awaited()

    def test_phone_owns_transport_instead_of_task_process(self):
        # Regression for window expiry/stop killing an in-flight backing turn.
        command = make_rpc().command
        self.assertTrue(command[1].endswith("/voice/native_transport.py"))
        self.assertNotIn("app-server", command)

    async def test_sip_duplicate_disconnect_does_not_cancel_cleanup_twice(self):
        receiver=self.receiver()
        stream=asyncio.StreamReader()
        stream.feed_data(b"State changed from NULL to INCOMING\nCall 0 state changed to CONFIRMED\nState changed from CONFIRMED to DISCONNECTED\nCall 0 state changed to DISCONNECTED\n")
        stream.feed_eof()
        receiver.process=SimpleNamespace(stdout=stream)
        async def fake_call(_):await asyncio.Future()
        receiver.handle_call=fake_call
        await receiver.read_sip()
        self.assertEqual(receiver.call.cancelling(),1)
        await asyncio.gather(receiver.call,return_exceptions=True)

    def test_missing_virtual_device_never_falls_back_to_physical_microphone(self):
        with patch("native_receiver.sd.query_devices",return_value=[
            {"name":"MacBook Air Microphone","max_input_channels":1,"max_output_channels":0}]):
            with self.assertRaises(RuntimeError):named_device("BlackHole 2ch","input")


if __name__=="__main__":unittest.main()
