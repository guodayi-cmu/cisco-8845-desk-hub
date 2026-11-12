# Codex Voice on extension 7001

The Asterisk dialplan forwards calls from authenticated extension 1001 to PJSIP on a Mac. Two named BlackHole virtual devices carry call audio in both directions. The receiver connects to native Codex Voice over WebRTC and uses a separate, locally managed Codex app-server for tasks.

Use a Mac with a compatible Codex CLI and an account with native Codex Voice access. Keep the Mac awake and connected to the router. Allow UDP 15160 and 24200–24201 on the Mac only from the PBX using a firewall or an isolated network. A direct SIP connection to the receiver otherwise has no second authentication step.

1. Install Python 3.11 or later, the macOS command line developer tools, and PJSIP. Install BlackHole **2ch** and **16ch** using the distributors' installers. Avoid changing either system audio default.
2. Install the build and runtime requirements from the repository root.

   ```sh
   brew install pjproject pkgconf portaudio
   python3 -m venv .venv
   .venv/bin/pip install -r voice/requirements.txt
   sh voice/build_audio_helper.sh
   ```

3. Sign in to Codex on the Mac. If your Codex or PJSUA executable is outside `PATH`, set `CODEX_BIN` or `PJSUA_BIN` to its absolute path. Generate and install the OpenWrt bundle with `--voice-ip MAC_LAN_IP`. The SEP profile must reload its new dial template to recognize 7001.
4. Start a listening window from the repository root. Replace the sample IP and choose the directory Codex is allowed to work in.

   ```sh
   .venv/bin/python voice/native_receiver.py \
     --bind-ip 10.70.0.30 --workspace /path/to/workspace --seconds 600
   ```

Dial 7001 from the 8845. The standard mode initializes a voice connection when the call comes in. Add `--warm` for faster pickup and a voice connection that stays open during the waiting window. That waiting time uses the account's connected Voice time.

Hanging up stops the current voice session. Ctrl-C or the listen timeout closes the receiver's connection to the task service. Already accepted tasks continue while the Mac and Codex task service remain running. The receiver opens the same voice conversation for that workspace the next time. Conversation state stays under the Mac user's application-support directory.

Run `.venv/bin/python voice/native_codex.py probe` to check native WebRTC without opening the physical microphone or using the phone. This starts a short Voice session with your signed-in account.

[Codex App Server documentation](https://learn.chatgpt.com/docs/app-server) and [the implementation's dependencies](../THIRD_PARTY_NOTICES.md).
