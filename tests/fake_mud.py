#!/usr/bin/env python3
"""A tiny local TEST DOUBLE for a MUD server (never talks to a real game).

Listens on localhost, records everything clients send and each connection into
a JSON-lines event file, and behaves per --mode:
  chatty : greets, sends the login text, then a line every second
  silent : greets and sends the login text once, then goes quiet (dead link)
  login  : like silent, but answers every 'score' with a line (live link)
usage: fake_mud.py --port-file F --events F --mode MODE [--max-seconds N]
"""
import argparse, json, socket, threading, time

ap = argparse.ArgumentParser()
ap.add_argument("--port-file", required=True)
ap.add_argument("--events", required=True)
ap.add_argument("--mode", default="silent")
ap.add_argument("--max-seconds", type=float, default=60)
a = ap.parse_args()
lock = threading.Lock()


def ev(kind, **kw):
    with lock:
        with open(a.events, "a") as f:
            f.write(json.dumps({"t": round(time.time(), 2), "ev": kind, **kw}) + "\n")


def handle(c, n):
    ev("connect", n=n)
    try:
        c.sendall(b"Test server ready.\r\nWelcome to the land of Middle-earth\r\n")
        c.settimeout(0.5)
        last = time.time()
        buf = b""
        while time.time() - t0 < a.max_seconds:
            try:
                d = c.recv(4096)
                if not d:
                    break
                buf += d
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.decode(errors="replace").strip()
                    ev("recv", n=n, line=line)
                    if a.mode == "login" and line == "score":
                        c.sendall(b"You are level 1.\r\n")
            except socket.timeout:
                pass
            if a.mode == "chatty" and time.time() - last >= 1:
                c.sendall(b"tick\r\n")
                last = time.time()
    except OSError:
        pass
    finally:
        ev("close", n=n)
        c.close()


t0 = time.time()
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("localhost", 0))
srv.listen(5)
srv.settimeout(0.5)
open(a.port_file, "w").write(str(srv.getsockname()[1]))
n = 0
while time.time() - t0 < a.max_seconds:
    try:
        c, _ = srv.accept()
    except socket.timeout:
        continue
    n += 1
    threading.Thread(target=handle, args=(c, n), daemon=True).start()
