import http.server
import json
import os
import socketserver
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

TFTP_ROOT = Path("/var/lib/tftpboot").resolve()
ANSWERS_ROOT = Path("/var/www/html/answers").resolve()
DISCOVERY_ROOT = Path("/var/www/html/discovery-data").resolve()
HEX = set("0123456789abcdef")


def normalize_mac(value):
    if not value:
        return ""
    lowered = str(value).lower()
    return "".join(ch for ch in lowered if ch in HEX)


def sanitize_token(value, fallback):
    if not value:
        return fallback
    normalized = []
    for char in str(value).lower():
        if char.isalnum() or char in ("-", "_"):
            normalized.append(char)
    if not normalized:
        return fallback
    return "".join(normalized)


def choose_answer_file(payload):
    interfaces = payload.get("network_interfaces", [])
    if isinstance(interfaces, list):
        for interface in interfaces:
            if not isinstance(interface, dict):
                continue
            for key in ("mac", "mac_address", "hwaddr"):
                mac = normalize_mac(interface.get(key))
                if not mac:
                    continue
                answer_file = ANSWERS_ROOT / f"{mac}.toml"
                if answer_file.exists():
                    return answer_file

    answer_files = sorted(ANSWERS_ROOT.glob("*.toml"))
    if len(answer_files) == 1:
        return answer_files[0]
    return None


class MyRequestHandler(http.server.BaseHTTPRequestHandler):
    def _send_text(self, status_code, text):
        body = text.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.send_header("Content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_payload(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(content_length)

    def _handle_webhook_request(self, requested_file):
        requested_file = str(requested_file).strip()
        if not requested_file:
            self._send_text(400, "missing pxe config path\n")
            return
        target_file = (TFTP_ROOT / requested_file).resolve()
        if not str(target_file).startswith(str(TFTP_ROOT)):
            self._send_text(400, "invalid path\n")
            return
        if target_file.is_dir():
            self._send_text(400, "path points to a directory\n")
            return
        if not target_file.exists():
            self._send_text(404, "pxe config not found\n")
            return

        lines = target_file.read_text(encoding="utf-8").splitlines(keepends=True)
        write_enabled = True
        rendered_lines = []
        for line in lines:
            if line.startswith("#INSTALL_START"):
                rendered_lines.append(line)
                write_enabled = False
                continue
            if line.startswith("#INSTALL_END"):
                rendered_lines.append(line)
                write_enabled = True
                continue
            if write_enabled:
                rendered_lines.append(line)

        # Legacy PXE profiles can keep "default install-label" even after the
        # install block is removed; force fallback to local boot when possible.
        requested_lower = requested_file.lower()
        if requested_lower.startswith("pxelinux.cfg/"):
            has_local_label = any(
                line.strip().lower().startswith("label local")
                for line in rendered_lines
            )
            if has_local_label:
                default_index = next(
                    (
                        index
                        for index, line in enumerate(rendered_lines)
                        if line.strip().lower().startswith("default ")
                    ),
                    None,
                )
                if default_index is None:
                    rendered_lines.insert(0, "default local\n")
                else:
                    prefix_len = len(rendered_lines[default_index]) - len(
                        rendered_lines[default_index].lstrip()
                    )
                    prefix = rendered_lines[default_index][:prefix_len]
                    rendered_lines[default_index] = f"{prefix}default local\n"

        target_file.write_text("".join(rendered_lines), encoding="utf-8")

        self._send_text(200, "pxe install entry removed\n")

    def do_GET(self):
        parsed_path = urlparse(self.path)
        if parsed_path.path == "/webhook":
            query = parse_qs(parsed_path.query)
            requested_file = query.get("path", [""])[0] or query.get("file", [""])[0] or ""
            self._handle_webhook_request(requested_file)
            return
        self._send_text(404, "not found\n")

    def do_POST(self):
        parsed_path = urlparse(self.path)

        if parsed_path.path == "/webhook":
            post_data = self._read_payload()
            payload_text = post_data.decode("utf-8").strip()
            requested_file = payload_text
            if "=" in payload_text:
                form_data = parse_qs(payload_text, keep_blank_values=True)
                requested_file = (
                    form_data.get("path", [""])[0]
                    or form_data.get("file", [""])[0]
                    or ""
                )
            if not requested_file:
                query = parse_qs(parsed_path.query)
                requested_file = (
                    query.get("path", [""])[0]
                    or query.get("file", [""])[0]
                    or ""
                )
            self._handle_webhook_request(requested_file)
            return

        if parsed_path.path == "/answer":
            query = parse_qs(parsed_path.query)
            queried_mac = normalize_mac(query.get("mac", [""])[0])
            if queried_mac:
                answer_file = ANSWERS_ROOT / f"{queried_mac}.toml"
            else:
                body = self._read_payload()
                try:
                    payload = json.loads(body.decode("utf-8") if body else "{}")
                except json.JSONDecodeError:
                    self._send_text(400, "invalid json payload\n")
                    return
                answer_file = choose_answer_file(payload)

            if not answer_file or not answer_file.exists():
                self._send_text(404, "no matching answer file\n")
                return

            answer_content = answer_file.read_text(encoding="utf-8")
            self._send_text(200, answer_content)
            return

        if parsed_path.path == "/discovery":
            query = parse_qs(parsed_path.query)
            host = sanitize_token(query.get("host", [""])[0], "unknown-host")
            mac = normalize_mac(query.get("mac", [""])[0]) or "unknown-mac"
            payload = self._read_payload()
            if not payload:
                self._send_text(400, "empty payload\n")
                return

            DISCOVERY_ROOT.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            archive_name = f"{timestamp}__{host}__{mac}.tgz"
            archive_path = (DISCOVERY_ROOT / archive_name).resolve()
            if not str(archive_path).startswith(str(DISCOVERY_ROOT)):
                self._send_text(400, "invalid discovery archive path\n")
                return

            archive_path.write_bytes(payload)
            self._send_text(200, f"stored {archive_name}\n")
            return

        self._send_text(404, "not found\n")


if __name__ == "__main__":
    PORT = int(os.getenv("TEMPXE_API_PORT", "18080"))
    BIND = os.getenv("TEMPXE_BIND_IP") or "0.0.0.0"
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((BIND, PORT), MyRequestHandler) as httpd:
        print(f"Serving at port {PORT} on {BIND}")
        httpd.serve_forever()
