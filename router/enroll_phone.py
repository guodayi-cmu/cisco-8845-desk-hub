"""Render an Enterprise SIP SEP profile for a Cisco 8845."""

import xml.etree.ElementTree as ET

LOCALES = {
    "en_US": None,
    "zh_CN": ("Chinese_China", "zh-CN", "14.3(1.9900)CHS"),
    "zh_TW": ("Chinese_Taiwan", "zh-TW", "14.3(1.9900)CHT"),
}


def element(parent, name, value=None, **attrs):
    node = ET.SubElement(parent, name, attrs)
    if value is not None:
        node.text = str(value)
    return node


def fields(parent, values):
    for name, value in values.items():
        element(parent, name, value)


def profile(password, server, *, service_keys=False, inbox=False,
            user_locale="en_US", timezone="UTC", cisco_timezone="Coordinated Universal Time"):
    base = f"http://{server}:8089/cgi-bin/phone"
    services_url = base + "?page=menu"
    messages_url = base + "?page=messages-inbox" if inbox else ""
    authentication_url = f"http://{server}:8089/cgi-bin/cisco-auth" if inbox else ""
    speed_dials = [("600", "Echo test"), ("1002", "Softphone"), ("601", "Tone test")]
    root = ET.Element("device")
    fields(root, {"fullConfig": "true", "deviceProtocol": "SIP", "ipAddressMode": 0})
    pool = element(root, "devicePool")
    clock = element(pool, "dateTimeSetting")
    fields(clock, {"dateTemplate": "D/M/Y", "timeZone": cisco_timezone, "olsonTimeZone": timezone})
    ntp = element(element(clock, "ntps"), "ntp")
    fields(ntp, {"name": server, "ntpMode": "unicast"})
    manager = element(element(element(element(pool, "callManagerGroup"), "members"), "member", priority="0"), "callManager")
    fields(element(manager, "ports"), {"sipPort": 5060, "securedSipPort": 5061})
    element(manager, "processNodeName", server)

    sip = element(root, "sipProfile")
    fields(element(sip, "sipProxies"), {"registerWithProxy": "true"})
    fields(element(sip, "sipCallFeatures"), {
        "cnfJoinEnabled": "true", "callForwardURI": "x-cisco-serviceuri-cfwdall",
        "rfc2543Hold": "false", "callHoldRingback": 2, "localCfwdEnable": "true",
        "semiAttendedTransfer": "true", "dndControl": 1, "remoteCcEnable": "true",
    })
    fields(element(sip, "sipStack"), {
        "sipInviteRetx": 6, "sipRetx": 10, "timerInviteExpires": 180,
        "timerRegisterExpires": 3600, "timerRegisterDelta": 5, "timerKeepAliveExpires": 120,
        "timerSubscribeExpires": 120, "timerSubscribeDelta": 5, "timerT1": 500, "timerT2": 4000,
        "maxRedirects": 10, "remotePartyID": "false", "userInfo": "None",
    })
    fields(sip, {
        "autoAnswerTimer": 0, "autoAnswerAltBehavior": "false", "autoAnswerOverride": "true",
        "transferOnhookEnabled": "false", "enableVad": "false", "preferredCodec": "none",
        "dtmfAvtPayload": 101, "dtmfDbLevel": 3, "dtmfOutofBand": "avt",
        "alwaysUsePrimeLine": "true", "alwaysUsePrimeLineVoiceMail": "true", "kpml": 0,
        "natEnabled": "false", "natAddress": "", "phoneLabel": "Cisco 8845",
        "stutterMsgWaiting": 2, "callStats": "false", "silentPeriodBetweenCallWaitingBursts": 10,
        "disableLocalSpeedDialConfig": "false", "startMediaPort": 16384, "stopMediaPort": 32766,
        "voipControlPort": 5060, "dscpForAudio": 184, "dscpVideo": 136,
        "dialTemplate": "dialplan.xml",
    })
    lines = element(sip, "sipLines")
    line = element(lines, "line", button="1", lineIndex="1")
    fields(line, {"featureID": 9, "featureLabel": "1001", "name": "1001", "displayName": "Cisco 8845",
                  "contact": "1001", "proxy": "USECALLMANAGER", "port": 5060})
    element(element(line, "autoAnswer"), "autoAnswerEnabled", 0)
    fields(line, {"callWaiting": 1, "authName": "1001", "authPassword": password, "sharedLine": "false",
                  "messageWaitingLampPolicy": 3, "ringSettingIdle": 4, "ringSettingActive": 5,
                  "maxNumCalls": 2, "busyTrigger": 2})
    if service_keys:
        shortcuts = (("Weather", "weather"), ("Calendar", "calendar"),
                     ("Mac status", "mac"), ("Messages", "messages"))
        for button, (label, page) in enumerate(shortcuts, 2):
            fields(element(lines, "line", button=str(button)), {
                "featureID": 20, "featureLabel": label, "serviceURI": f"{base}?page={page}",
            })
    else:
        for button, (number, label) in enumerate(speed_dials, 2):
            fields(element(lines, "line", button=str(button)),
                   {"featureID": 2, "featureLabel": label, "speedDialNumber": number})

    fields(element(root, "commonProfile"), {"phonePassword": "", "backgroundImageAccess": "true", "callLogBlfEnabled": 0})
    # 8845 capabilities; no 8865-only Wi-Fi, USB or KEM settings are copied.
    fields(element(root, "vendorConfig"), {
        "disableSpeaker": "false", "disableSpeakerAndHeadset": "false", "pcPort": 0,
        "settingsAccess": 1, "voiceVlanAccess": 0, "videoCapability": 1, "ciscoCamera": 1,
        "bluetooth": 1, "bluetoothProfile": "0,1", "btpbap": 1, "bthfu": 1,
        "webAccess": 0, "sshAccess": 0, "g722CodecSupport": 2,
        # Outside a scheduled always-lit period the display can sleep after use.
        "daysDisplayNotActive": "1,2,3,4,5,6,7", "displayIdleTimeout": "00:02",
        "displayOnWhenIncomingCall": 1, "rtcp": 1, "videoRtcp": 1,
    })
    fields(root, {"networkLocale": "United_States", "deviceSecurityMode": 1,
                  "authenticationURL": authentication_url, "directoryURL": "", "idleURL": "", "idleTimeout": 0,
                  "informationURL": "", "messagesURL": messages_url, "servicesURL": services_url,
                  "transportLayerProtocol": 1, "phonePersonalization": 1,
                  "advertiseG722Codec": 1, "encrConfig": "false"})
    services = element(root, "phoneServices")
    element(services, "provisioning", 0)
    entry = element(services, "phoneService", type="0", category="0")
    fields(entry, {"name": "Desk Hub", "url": services_url, "vendor": "", "version": ""})
    if inbox:
        entry = element(services, "phoneService", type="2", category="0")
        fields(entry, {"name": "Inbox", "url": messages_url, "vendor": "", "version": ""})
    if user_locale != "en_US":
        name, tag, version = LOCALES[user_locale]
        fields(element(root, "userLocale"), {
            "name": name, "uid": 1, "langCode": tag, "version": version, "winCharSet": "utf-8",
        })
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
