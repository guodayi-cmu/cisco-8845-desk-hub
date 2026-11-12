# Third-party notices

- [ha-codex-voice](https://github.com/AurelioB/ha-codex-voice/tree/065413f517ee9150b5bdce47cd685212db169bf9), MIT. The selected WebRTC, audio, and JSON-RPC modules are in `voice/vendor/bridge` with [their license](voice/vendor/HA-CODEX-VOICE-LICENSE).
- [DialAgent](https://github.com/zhnq/DialAgent), MIT. The PJSIP device enumerator and portions of the SIP receiver helper come from DialAgent. See [its license](voice/vendor/DIALAGENT-LICENSE).
- [mjtomei/voip](https://github.com/mjtomei/voip/blob/main/docs/ON-DEMAND-VOICE.md) documents the independent call and task service lifetimes that informed the integration.
- The calendar parser uses [golang-ical](https://github.com/arran4/golang-ical) and [rrule-go](https://github.com/teambition/rrule-go), fetched by Go. The voice process installs aiortc, sounddevice, and websockets separately.

Cisco, OpenWrt, Asterisk, Linphone, Codex, and BlackHole are named for interoperability. This project is independent of their maintainers.
