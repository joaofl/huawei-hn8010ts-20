#!/usr/bin/env python3
"""Minimal scripted telnet client for the HN8010Ts-20 CLI (no telnetlib on py3.13+).

Usage:
  ont_telnet.py [--host 192.168.100.1] --user U --pass P [cmd ...]
Each cmd is sent after the prompt; everything is printed and appended to
../evidence/YYYY-MM-DD-telnet.log. Password via --pass or ONT_TELNET_PASS env.
"""
import argparse, datetime, os, re, socket, sys, time

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240


def strip_iac(sock, data):
    out, i = bytearray(), 0
    while i < len(data):
        b = data[i]
        if b == IAC and i + 1 < len(data):
            cmd = data[i + 1]
            if cmd in (DO, DONT, WILL, WONT) and i + 2 < len(data):
                opt = data[i + 2]
                # refuse everything except SGA(3) and ECHO(1) which we accept from server
                if cmd == DO:
                    sock.sendall(bytes([IAC, WONT, opt]))
                elif cmd == WILL:
                    sock.sendall(bytes([IAC, DO if opt in (1, 3) else DONT, opt]))
                i += 3; continue
            if cmd == SB:
                j = data.find(bytes([IAC, SE]), i)
                i = j + 2 if j != -1 else len(data); continue
            i += 2; continue
        out.append(b); i += 1
    return bytes(out)


def read_until(sock, pats, timeout=8.0):
    sock.settimeout(0.3); buf = b""; end = time.time() + timeout
    while time.time() < end:
        try:
            d = sock.recv(4096)
            if not d: break
            buf += strip_iac(sock, d)
            if any(re.search(p, buf) for p in pats): break
        except socket.timeout:
            continue
    return buf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.100.1"); ap.add_argument("--port", type=int, default=23)
    ap.add_argument("--user", required=True); ap.add_argument("--pass", dest="pw", default=os.environ.get("ONT_TELNET_PASS"))
    ap.add_argument("cmds", nargs="*")
    a = ap.parse_args()
    logp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidence",
                        datetime.date.today().isoformat() + "-telnet.log")
    log = open(logp, "a")
    def emit(tag, b):
        s = b.decode("utf-8", "replace"); print(s, end="" if s.endswith("\n") else "\n"); log.write(f"--- {tag} {datetime.datetime.now().isoformat()}\n{s}\n")
    s = socket.create_connection((a.host, a.port), timeout=10)
    emit("banner", read_until(s, [rb"[Ll]ogin:", rb"[Uu]ser ?[Nn]ame:"]))
    s.sendall(a.user.encode() + b"\r\n")
    emit("after-user", read_until(s, [rb"[Pp]assword:"]))
    s.sendall((a.pw or "").encode() + b"\r\n")
    r = read_until(s, [rb"WAP>", rb"SU_WAP>", rb"[#$] ?$", rb"[Ff]ail", rb"[Ii]ncorrect", rb"[Ll]ogin:", rb"new password:"], 10)
    emit("after-pass", r.replace((a.pw or "").encode(), b"<pw>"))
    if re.search(rb"new password:", r):
        print("[!] CLI demands a password change - do that manually in an interactive telnet session.")
        s.close(); log.close(); return
    for c in a.cmds:
        if c == "^C":                       # send a literal Ctrl-C to stop a runaway command
            s.sendall(b"\x03")
            emit("ctrl-c", read_until(s, [rb"WAP>\s*$", rb"SU_WAP>\s*$", rb"[#$)] ?$"], 4))
            continue
        s.sendall(c.encode() + b"\r\n")
        out = read_until(s, [rb"WAP>\s*$", rb"SU_WAP>\s*$", rb"[#$] ?$", rb"[Pp]assword:", rb"[Cc]hallenge", rb"sage:|SAGE:|rong|nvalid|xisted"], 6)
        emit("cmd " + c, out)
        s.sendall(b"\x03")                  # Ctrl-C after each command to kill any runaway (e.g. continuous ping)
        read_until(s, [rb"WAP>\s*$", rb"SU_WAP>\s*$", rb"[#$] ?$"], 3)
    s.close(); log.close()


if __name__ == "__main__":
    main()
