"""Private SIP receiver helpers adapted from DialAgent (MIT)."""

import argparse
import ipaddress
import os
from pathlib import Path
import socket
import subprocess


def private_ipv4(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError as error:
        raise argparse.ArgumentTypeError(str(error))
    ranges = (ipaddress.IPv4Network("10.0.0.0/8"),
              ipaddress.IPv4Network("172.16.0.0/12"),
              ipaddress.IPv4Network("192.168.0.0/16"))
    if not any(address in network for network in ranges):
        raise argparse.ArgumentTypeError("bind IP must be an explicit RFC1918 IPv4 address")
    return str(address)


def port(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error))
    if not 1024 <= number <= 65534:
        raise argparse.ArgumentTypeError("port must be between 1024 and 65534")
    return number


def build_command(bind_ip, mapping, codec, seconds, log, auto_answer=False,
                  sip_port=15160, rtp_port=24200):
    command = [os.environ.get("PJSUA_BIN", "pjsua"), "--no-tcp", "--no-tones", "--no-vad",
               "--disable-stun", "--auto-update-nat=0",
               f"--bound-addr={bind_ip}", f"--ip-addr={bind_ip}",
               f"--id=sip:dialagent@{bind_ip}", f"--local-port={sip_port}",
               f"--rtp-port={rtp_port}", "--clock-rate=8000", "--ec-tail=0",
               "--max-calls=1", f"--duration={seconds}",
               "--dis-codec=*", f"--add-codec={codec}/8000",
               f"--capture-dev={mapping['Codex-to-Phone']}",
               f"--playback-dev={mapping['Phone-to-Codex']}",
               "--snd-clock-rate=48000", "--snd-auto-close=0",
               f"--log-file={log}", "--log-level=5", "--app-log-level=5",
               "--stdout-no-buf", "--no-color"]
    if auto_answer:
        command.append("--auto-answer=200")
    return command


def check_ports(bind_ip, sip_port, rtp_port):
    held = []
    try:
        for current in (sip_port, rtp_port, rtp_port + 1):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            held.append(sock)
            sock.bind((bind_ip, current))
    finally:
        for sock in held:
            sock.close()


def devices():
    binary = Path(os.environ.get("PJSIP_AUDIO_HELPER",
                            str(Path(__file__).resolve().parents[1] / "build/pj-audio-devices")))
    bus_names = {"BlackHole 2ch": "Phone-to-Codex", "BlackHole 16ch": "Codex-to-Phone"}
    result = subprocess.run([str(binary)], capture_output=True, text=True,
                            timeout=20, check=True)
    selected = {}
    for line in result.stdout.splitlines():
        if not line.startswith("DEVICE\t"):
            continue
        _, index, name, inputs, outputs = line.split("\t")
        if name in bus_names:
            role = bus_names[name]
            if role in selected or int(inputs) < 1 or int(outputs) < 1:
                raise RuntimeError(f"Ambiguous or unsuitable audio device: {name}")
            selected[role] = int(index)
    if len(selected) != 2:
        raise RuntimeError("Both named virtual devices must be available")
    return selected
