# Codex Voice on extension 7001

Asterisk accepts 7001 from authenticated extension 1001 and forwards it to PJSIP on the Mac. Two BlackHole devices carry call audio in both directions. The receiver opens a native Codex Voice session over WebRTC. A separate local Codex app-server runs the tasks.

## Prepare the Mac

Use Python 3.11 or later, the macOS command line developer tools, and a Codex installation and account with native Voice access. Install the BlackHole 2ch and 16ch devices from their distributor. The receiver looks up both devices by name and leaves system audio defaults in place.

From the repository root, install the dependencies and build the device enumerator.

```sh
brew install pjproject pkgconf portaudio
python3 -m venv .venv
.venv/bin/pip install -r voice/requirements.txt
sh voice/build_audio_helper.sh
```

Sign in to Codex on the Mac. The receiver uses `CODEX_BIN` if set, then searches `PATH`, then tries the CLI bundled with the ChatGPT app. Set `PJSUA_BIN` if `pjsua` is outside `PATH`. [Codex App Server](https://learn.chatgpt.com/docs/app-server)

## Provision and dial

1. Give the Mac a stable address on the router's private LAN. Add `--voice-ip 10.70.0.30` to the bundle command using that address. Install the result and reload the phone profile so the new dial template takes effect. A fresh bundle rotates the SIP passwords. [OpenWrt updates](../docs/openwrt.md#updates-and-recovery)
2. Restrict UDP `15160` and `24200–24201` on the Mac to traffic from the PBX. Extension authentication takes place on Asterisk. The Mac receiver has no second SIP authentication step.
3. Keep the Mac awake and start a listening window. Use an existing workspace directory and the same LAN address used in the bundle.

   ```sh
   .venv/bin/python voice/native_receiver.py \
     --bind-ip 10.70.0.30 --workspace /path/to/workspace --seconds 600
   ```

4. When the terminal reports that the receiver is listening, dial **7001** from **1001**. Wait for the greeting and speak.

The default window lasts ten minutes. `--seconds` accepts 60–3600. A normal window opens Voice on the first incoming call. For faster pickup, add `--warm` to preconnect. The idle preconnection consumes connected Voice time. The bundle routes to SIP port `15160`.

## Hang up and reconnect

![Voice call and task lifecycle](../docs/images/codex-voice-flow.png)

Hanging up closes the current Voice session. Ctrl-C or the window timeout also closes the receiver's link to the task service. Accepted tasks continue while the Mac and the local task service stay running. When you call again with the same workspace, the receiver resumes that workspace's saved phone conversation.

The thread identifier lives under `~/Library/Application Support/Cisco Desk Hub/voice/` by default. The receiver also writes `events.jsonl` and a PJSIP log under each receiver run directory. Keep these files private because they can include call metadata and local identifiers.

## Check the connection

```sh
.venv/bin/python voice/native_codex.py probe
```

The probe opens a short native Voice session on the signed-in account. It uses no handset or physical microphone and writes `build/native-probe.json` by default. For a call that reaches the Mac but does not answer, look for `sip_incoming`, `native_engine_ready` and `sip_confirmed` in the receiver events. [Troubleshooting](../docs/troubleshooting.md#codex-voice)
