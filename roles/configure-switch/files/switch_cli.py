#!/usr/bin/env python3
"""One-shot CLI over SSH for a Cisco SG300 (pexpect).

Replaces the interactive session Ansible cannot drive on this firmware: the unit
accepts a single SSH session at a time and paging/`configure terminal` context is
easiest over a real PTY.

Input JSON on stdin:
  {"host": ..., "user": ..., "password": ...,
   "paging": "terminal datadump", "save": true,
   "config_lines": ["hostname x", ...],     # pasted in configure-terminal mode
   "exec_lines": ["show vlan", ...]}        # run after `end`

Output JSON on stdout:
  {"ok": bool, "applied": n, "rejected": {"line": ..., "output": ...} | null,
   "exec": {cmd: output}, "transcript_tail": "..."}

Exit code 0 = ok, 2 = a config line was rejected, 1 = session/log-in failure.
"""
from __future__ import annotations

import io
import json
import re
import sys

import pexpect

LEGACY_SSH = [
    "-tt",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ConnectTimeout=10",
    # SG300 firmware only speaks legacy algorithms; opt back in for this session.
    "-o", "KexAlgorithms=+diffie-hellman-group-exchange-sha1,diffie-hellman-group1-sha1",
    "-o", "HostKeyAlgorithms=+ssh-rsa",
    "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
    "-o", "Ciphers=+aes128-cbc,3des-cbc",
    "-o", "PreferredAuthentications=password,keyboard-interactive",
]
PROMPT = re.compile(r"[\r\n][\w.@()/-]*[#>]\s*$|[\w.@()/-]+\(config[a-z-]*\)#\s*$")
MORE = re.compile(r"--More--|\(q\)uit")
# Management-IP and save operations ask for confirmation on this firmware.
CONFIRM = re.compile(r"\[?\s*[Yy]\s*/\s*[Nn]\s*\]?\s*$|\[\x1b\[1mN\x1b\[0m\]")
REJECT = re.compile(r"%\s*(Unrecognized|Incomplete|Ambiguous|Invalid input|Error)", re.I)


def read(child, timeout=60, confirm: bool = True) -> str:
    """Read until a prompt. Answers paging and [Y/N] confirmations (we are
    explicitly applying/maintaining config, so Y is the intended answer)."""
    chunks: list[str] = []
    while True:
        idx = child.expect([PROMPT, MORE, CONFIRM, pexpect.TIMEOUT, pexpect.EOF], timeout=timeout)
        chunks.append(child.before or "")
        if idx == 1:
            child.send(" ")
            continue
        if idx == 2:
            if not confirm:
                raise RuntimeError(f"unexpected confirmation prompt: {''.join(chunks)[-300:]}")
            child.sendline("y")
            chunks.append("<confirmed y>")
            continue
        if idx in (3, 4):
            # Asynchronous syslog/AAA lines can land right after the prompt, so a
            # strict end-of-buffer match never fires. Accept if a prompt is present.
            text = "".join(chunks)
            if idx == 3 and re.search(r"[\w.@()/-]+(\(config[a-z-]*\))?[#>]", text[-160:]):
                return text
            raise TimeoutError(text[-300:])
        return "".join(chunks)


def execute(spec: dict) -> dict:
    child = pexpect.spawn("ssh", LEGACY_SSH + [f"{spec['user']}@{spec['host']}"],
                          timeout=45, encoding="utf-8", codec_errors="replace", dimensions=(80, 200))
    log = io.StringIO()
    child.logfile_read = log
    result: dict = {"ok": False, "applied": 0, "rejected": None, "exec": {}}
    try:
        idx = child.expect([r"[Pp]assword:", PROMPT, pexpect.EOF], timeout=25)
        if idx == 0:
            child.sendline(spec["password"])
            child.expect(PROMPT, timeout=25)
        elif idx != 1:
            raise RuntimeError("login failed")
        if spec.get("paging"):
            child.sendline(spec["paging"])
            try:
                read(child, timeout=15)
            except TimeoutError:
                pass  # EXEC-only on some firmware; not fatal
        if spec.get("config_lines"):
            child.sendline(spec.get("enter_config", "configure terminal"))
            read(child)
            for line in spec["config_lines"]:
                child.sendline(line)
                out = read(child, timeout=90)
                if REJECT.search(out):
                    result.setdefault("rejected_lines", []).append(
                        {"line": line, "output": out.strip()}
                    )
                    if not spec.get("collect_rejects"):
                        result["rejected"] = {"line": line, "output": out.strip()}
                        child.sendline("end")
                        try:
                            read(child, timeout=30)
                        except TimeoutError:
                            pass
                        child.close(force=True)
                        result["transcript_tail"] = log.getvalue()[-1500:]
                        return result
                    continue
                result["applied"] += 1
            child.sendline(spec.get("exit_config", "end"))
            read(child)
        for cmd in spec.get("exec_lines") or []:
            child.sendline(cmd)
            result["exec"][cmd] = read(child, timeout=120).strip()
        if spec.get("save") and spec.get("config_lines"):
            child.sendline(spec.get("save_cmd", "copy running-config startup-config"))
            idx = child.expect([r"[Yy]/[Nn]", PROMPT], timeout=60)
            if idx == 0:
                child.sendline("y")
                read(child, timeout=240)
            result["saved"] = True
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001 - report, never traceback into Ansible
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["transcript_tail"] = log.getvalue().replace(spec["password"], "<PASS>")[-2500:]
        child.close(force=True)
    return result


if __name__ == "__main__":
    outcome = execute(json.loads(sys.stdin.read()))
    print(json.dumps(outcome))
    if outcome.get("rejected"):
        sys.exit(2)
    sys.exit(0 if outcome.get("ok") else 1)
