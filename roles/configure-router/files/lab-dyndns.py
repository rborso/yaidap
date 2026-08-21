#!/usr/bin/env python3
"""Minimal DynDNS HTTP updater for YAIDAP lab soaks.

Compatible with OpenWrt ddns-scripts generic update_url:
  http://host:port/nic/update?hostname=[DOMAIN]&myip=[IP]

Writes a marked block in /etc/hosts so host-network Pebble can resolve
challenge names, persists state under --state-dir, and serves DNS on UDP
and TCP (Pebble's -dnsserver client uses TCP).

Alias file lines may be exact names or a single wildcard like
``*.homelab.example.test`` (A records for the apex and every subdomain).
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import socket
import struct
import threading

HOSTS_BEGIN = "# BEGIN YAIDAP-DYNDNS"
HOSTS_END = "# END YAIDAP-DYNDNS"
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
WILDCARD_RE = re.compile(r"^\*\.([A-Za-z0-9.-]+)$")


def parse_alias_line(line: str) -> tuple[str, str] | None:
    name = line.strip().lower()
    if not name or name.startswith("#"):
        return None
    match = WILDCARD_RE.match(name)
    if match:
        return ("wildcard", match.group(1))
    if HOSTNAME_RE.match(name):
        return ("exact", name)
    return None


def load_aliases(path: str) -> tuple[list[str], list[str]]:
    exact: list[str] = []
    wildcards: list[str] = []
    if not os.path.isfile(path):
        return exact, wildcards
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            parsed = parse_alias_line(line)
            if parsed is None:
                continue
            kind, value = parsed
            if kind == "wildcard":
                if value not in wildcards:
                    wildcards.append(value)
                if value not in exact:
                    exact.append(value)
            elif value not in exact:
                exact.append(value)
    return exact, wildcards


def read_state(path: str) -> dict:
    if not os.path.isfile(path):
        return {"records": {}, "wildcards": {}}
    with open(path, encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError:
            return {"records": {}, "wildcards": {}}
    if not isinstance(data, dict):
        return {"records": {}, "wildcards": {}}
    records = data.get("records")
    wildcards = data.get("wildcards")
    if not isinstance(records, dict):
        records = {}
    if not isinstance(wildcards, dict):
        wildcards = {}
    return {"records": records, "wildcards": wildcards}


def write_state(path: str, state: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def rewrite_hosts(hosts_path: str, names: list[str], ip: str) -> None:
    try:
        with open(hosts_path, encoding="utf-8") as handle:
            original = handle.read()
    except FileNotFoundError:
        original = ""

    lines = original.splitlines()
    kept: list[str] = []
    skipping = False
    for line in lines:
        if line.strip() == HOSTS_BEGIN:
            skipping = True
            continue
        if line.strip() == HOSTS_END:
            skipping = False
            continue
        if not skipping:
            kept.append(line)

    block = [HOSTS_BEGIN]
    unique_names = []
    for name in names:
        if name.startswith("*.") or not HOSTNAME_RE.match(name):
            continue
        if name not in unique_names:
            unique_names.append(name)
    if unique_names:
        block.append(f"{ip} {' '.join(unique_names)}")
    block.append(HOSTS_END)

    body = "\n".join(kept).rstrip()
    rendered = (body + "\n\n" if body else "") + "\n".join(block) + "\n"
    tmp = hosts_path + ".yaidap.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(rendered)
    os.replace(tmp, hosts_path)


def encode_dns_name(name: str) -> bytes:
    out = b""
    for label in name.rstrip(".").split("."):
        encoded = label.encode("ascii")
        out += bytes([len(encoded)]) + encoded
    return out + b"\x00"


def parse_dns_qname(payload: bytes, offset: int) -> tuple[str, int]:
    labels = []
    jumped = False
    original = offset
    hops = 0
    while offset < len(payload) and hops < 16:
        length = payload[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:
            pointer = ((length & 0x3F) << 8) | payload[offset + 1]
            if not jumped:
                original = offset + 2
            offset = pointer
            jumped = True
            hops += 1
            continue
        offset += 1
        labels.append(payload[offset:offset + length].decode("ascii", "ignore"))
        offset += length
    qname = ".".join(labels).lower()
    return qname, (original if jumped else offset)


def build_dns_response(query: bytes, ip: str | None) -> bytes:
    if len(query) < 12:
        return b""
    txid = query[:2]
    qname, qend = parse_dns_qname(query, 12)
    if qend + 4 > len(query):
        return b""
    qtype, qclass = struct.unpack("!HH", query[qend:qend + 4])
    question = query[12:qend + 4]
    # Name exists: NOERROR. Missing AAAA/TXT/etc must be NODATA (empty answer),
    # never NXDOMAIN — Go/Pebble treat NXDOMAIN on AAAA as "the name does not exist".
    name_exists = bool(ip)
    answer = b""
    ancount = 0
    if name_exists and qtype in (1, 255) and qclass in (1, 255):
        answer = (
            encode_dns_name(qname)
            + struct.pack("!HHIH", 1, 1, 5, 4)
            + socket.inet_aton(ip)
        )
        ancount = 1
    rcode = 0 if name_exists else 3
    flags = struct.pack("!H", 0x8180 | rcode)
    counts = struct.pack("!HHHH", 1, ancount, 0, 0)
    return txid + flags + counts + question + answer


def wildcard_match(qname: str, suffix: str) -> bool:
    qname = qname.rstrip(".").lower()
    suffix = suffix.rstrip(".").lower()
    return qname == suffix or qname.endswith("." + suffix)


def resolve_name(qname: str, state: dict, exact: list[str], wildcards: list[str]) -> str:
    qname = qname.rstrip(".").lower()
    records = state.get("records") or {}
    stored_wildcards = state.get("wildcards") or {}
    ip = records.get(qname, "")
    if ip:
        return ip
    for suffix, mapped in stored_wildcards.items():
        if mapped and wildcard_match(qname, suffix):
            return mapped
    fallback = next((value for value in records.values() if value), "")
    if not fallback:
        return ""
    if qname in exact:
        return fallback
    for suffix in wildcards:
        if wildcard_match(qname, suffix):
            return fallback
    return ""


def answer_dns_query(query: bytes, state_file: str, aliases_file: str, peer: str) -> bytes:
    qname, qend = parse_dns_qname(query, 12)
    qtype = struct.unpack("!H", query[qend:qend + 2])[0] if qend + 2 <= len(query) else 0
    exact, wildcards = load_aliases(aliases_file)
    ip = resolve_name(qname, read_state(state_file), exact, wildcards)
    sys.stderr.write(f"dns query {qname} type={qtype} from {peer} ip={ip or '-'}\n")
    return build_dns_response(query, ip or None)


def recvall(sock: socket.socket, size: int) -> bytes | None:
    buf = b""
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def dns_udp_loop(bind: str, port: int, state_file: str, aliases_file: str) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((bind, port))
    print(f"yaidap-dyndns DNS/UDP listening on {bind}:{port}", flush=True)
    while True:
        data, addr = sock.recvfrom(512)
        try:
            sock.sendto(
                answer_dns_query(data, state_file, aliases_file, f"{addr[0]}:{addr[1]}/udp"),
                addr,
            )
        except Exception as exc:
            sys.stderr.write(f"dns udp error: {exc}\n")


def dns_tcp_client(
    conn: socket.socket, addr: tuple, state_file: str, aliases_file: str
) -> None:
    try:
        conn.settimeout(5)
        header = recvall(conn, 2)
        if not header:
            return
        (length,) = struct.unpack("!H", header)
        if length < 12 or length > 4096:
            return
        query = recvall(conn, length)
        if not query:
            return
        resp = answer_dns_query(query, state_file, aliases_file, f"{addr[0]}:{addr[1]}/tcp")
        if resp:
            conn.sendall(struct.pack("!H", len(resp)) + resp)
    except Exception as exc:
        sys.stderr.write(f"dns tcp error: {exc}\n")
    finally:
        conn.close()


def dns_tcp_loop(bind: str, port: int, state_file: str, aliases_file: str) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((bind, port))
    sock.listen(32)
    print(f"yaidap-dyndns DNS/TCP listening on {bind}:{port}", flush=True)
    while True:
        conn, addr = sock.accept()
        threading.Thread(
            target=dns_tcp_client,
            args=(conn, addr, state_file, aliases_file),
            daemon=True,
        ).start()


def authorized(handler: BaseHTTPRequestHandler, expected_user: str, expected_password: str) -> bool:
    if not expected_password:
        return True
    header = handler.headers.get("Authorization", "")
    user = ""
    password = ""
    if header.startswith("Basic "):
        import base64

        try:
            decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
            user, password = decoded.split(":", 1)
        except Exception:
            return False
    parsed = urlparse(handler.path)
    query = parse_qs(parsed.query)
    user = query.get("username", [user])[0]
    password = query.get("password", [password])[0]
    return user == expected_user and password == expected_password


def make_handler(args: argparse.Namespace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *log_args) -> None:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % log_args))

        def _send(self, code: int, body: str, content_type: str = "text/plain") -> None:
            payload = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            if code == 401:
                self.send_header("WWW-Authenticate", 'Basic realm="yaidap-dyndns"')
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/health", "/"):
                self._send(200, "ok\n")
                return
            if parsed.path == "/lookup":
                query = parse_qs(parsed.query)
                name = (query.get("name", [""])[0] or "").lower()
                exact, wildcards = load_aliases(args.aliases_file)
                ip = resolve_name(name, read_state(args.state_file), exact, wildcards)
                self._send(200, json.dumps({"name": name, "ip": ip}) + "\n", "application/json")
                return
            if parsed.path not in ("/nic/update", "/update"):
                self._send(404, "nohost\n")
                return
            if not authorized(self, args.username, args.password):
                self._send(401, "badauth\n")
                return
            query = parse_qs(parsed.query)
            hostname = (query.get("hostname", [""])[0] or "").lower()
            myip = (query.get("myip", [""])[0] or "").strip()
            if not HOSTNAME_RE.match(hostname):
                self._send(400, "nohost\n")
                return
            try:
                ipaddress.IPv4Address(myip)
            except ipaddress.AddressValueError:
                self._send(400, "nochg\n")
                return
            exact, wildcards = load_aliases(args.aliases_file)
            names = [hostname] + [item for item in exact if item != hostname]
            state = read_state(args.state_file)
            records = state.setdefault("records", {})
            stored_wildcards = state.setdefault("wildcards", {})
            changed = False
            for name in names:
                if records.get(name) != myip:
                    changed = True
                records[name] = myip
            for suffix in wildcards:
                if stored_wildcards.get(suffix) != myip:
                    changed = True
                stored_wildcards[suffix] = myip
                if records.get(suffix) != myip:
                    records[suffix] = myip
            write_state(args.state_file, state)
            rewrite_hosts(args.hosts_file, names, myip)
            self._send(200, f"{'good' if changed else 'nochg'} {myip}\n")

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8053)
    parser.add_argument("--username", default="yaidap")
    parser.add_argument("--password", default="")
    parser.add_argument("--state-dir", default="/var/lib/yaidap-dyndns")
    parser.add_argument("--hosts-file", default="/etc/hosts")
    parser.add_argument("--dns-bind", default="127.0.0.1")
    parser.add_argument("--dns-port", type=int, default=5353)
    args = parser.parse_args()
    os.makedirs(args.state_dir, exist_ok=True)
    args.state_file = os.path.join(args.state_dir, "state.json")
    args.aliases_file = os.path.join(args.state_dir, "aliases")
    if args.dns_port > 0:
        threading.Thread(
            target=dns_udp_loop,
            args=(args.dns_bind, args.dns_port, args.state_file, args.aliases_file),
            daemon=True,
        ).start()
        threading.Thread(
            target=dns_tcp_loop,
            args=(args.dns_bind, args.dns_port, args.state_file, args.aliases_file),
            daemon=True,
        ).start()
    server = ThreadingHTTPServer((args.bind, args.port), make_handler(args))
    print(f"yaidap-dyndns listening on {args.bind}:{args.port}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
