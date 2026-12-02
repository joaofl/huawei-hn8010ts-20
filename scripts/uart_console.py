#!/usr/bin/env python3
"""Minimal UART console + logger (stdlib only, no pyserial needed).

Usage:
  uart_console.py [--dev /dev/ttyUSB0] [--baud 115200] [--listen]

  --listen   read-only: just log boot output (safe for first power-up /
             pin identification; nothing is sent to the ONT)
  default    interactive: keystrokes are sent to the ONT. Exit with Ctrl-].

Every byte received is logged to ../evidence/YYYY-MM-DD-HHMMSS-uart.log
with a timestamp per line, so each boot ends up in the knowledge base.
"""
import argparse, datetime, os, select, sys, termios, tty

BAUDS = {9600: termios.B9600, 38400: termios.B38400, 57600: termios.B57600,
         115200: termios.B115200, 230400: termios.B230400}

ap = argparse.ArgumentParser()
ap.add_argument("--dev", default="/dev/ttyUSB0")
ap.add_argument("--baud", type=int, default=115200, choices=sorted(BAUDS))
ap.add_argument("--listen", action="store_true")
a = ap.parse_args()

here = os.path.dirname(os.path.abspath(__file__))
logdir = os.path.join(here, "..", "evidence")
os.makedirs(logdir, exist_ok=True)
logpath = os.path.join(logdir, datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S-uart.log"))

fd = os.open(a.dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
attr = termios.tcgetattr(fd)
attr[0] = 0                                   # iflag: raw
attr[1] = 0                                   # oflag: raw
attr[2] = termios.CS8 | termios.CREAD | termios.CLOCAL   # 8N1, no flow control
attr[3] = 0                                   # lflag: raw
attr[4] = attr[5] = BAUDS[a.baud]
attr[6][termios.VMIN], attr[6][termios.VTIME] = 0, 0
termios.tcsetattr(fd, termios.TCSANOW, attr)
termios.tcflush(fd, termios.TCIOFLUSH)

stdin = sys.stdin.fileno()
old = termios.tcgetattr(stdin) if (not a.listen and os.isatty(stdin)) else None
if old:
    tty.setraw(stdin)

print(f"[uart] {a.dev} @ {a.baud} 8N1  log={logpath}  "
      f"{'LISTEN-ONLY' if a.listen else 'interactive, Ctrl-] to quit'}\r", file=sys.stderr)
log = open(logpath, "ab", buffering=0)
bol = True
try:
    while True:
        r, _, _ = select.select([fd] + ([stdin] if old else []), [], [])
        if fd in r:
            data = os.read(fd, 4096)
            os.write(sys.stdout.fileno(), data)
            out = bytearray()
            for b in data:
                if bol:
                    out += datetime.datetime.now().strftime("[%H:%M:%S.%f] ").encode()
                out.append(b)
                bol = b == 0x0A
            log.write(out)
        if old and stdin in r:
            k = os.read(stdin, 1024)
            if b"\x1d" in k:          # Ctrl-]
                break
            os.write(fd, k)
except KeyboardInterrupt:
    pass
finally:
    if old:
        termios.tcsetattr(stdin, termios.TCSADRAIN, old)
    os.close(fd)
    print(f"\r\n[uart] saved {logpath}", file=sys.stderr)
