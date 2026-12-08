#!/usr/bin/env python3
"""Local TCP keepalive proxy for a MUD connection.

Point your client at this proxy instead of the game server. The proxy:
  * handles each client in its own thread, so a hung relay never blocks new ones
  * uses a connect timeout (no indefinite hang if the server is unreachable)
  * turns on SO_KEEPALIVE and TCP_USER_TIMEOUT (Linux): the kernel kills a
    socket whose sent data stays unacknowledged for that long (a half-open
    link), so the relay ends and the client sees a disconnect and reconnects
  * logs timestamped open/close lines with the close reason and byte counts

The game host and port are required arguments: nothing is hard-coded.
  python3 tools/keepalive-proxy.py --remote-host HOST --remote-port PORT
"""
import argparse
import os
import select
import socket
import sys
import threading
import time

LOG_LOCK = threading.Lock()


def log(msg):
    with LOG_LOCK:
        sys.stderr.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S %Z')}] [proxy] {msg}\n")
        sys.stderr.flush()


def enable_keepalive(sock, idle, intvl, cnt, user_timeout_ms):
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for opt, val in (
        (getattr(socket, "TCP_KEEPIDLE", None), idle),
        (getattr(socket, "TCP_KEEPINTVL", None), intvl),
        (getattr(socket, "TCP_KEEPCNT", None), cnt),
        (getattr(socket, "TCP_USER_TIMEOUT", None), user_timeout_ms),
    ):
        if opt is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, opt, val)
            except OSError:
                pass


def relay(client, remote, tag):
    """Copy bytes both ways until one side closes/errors. Returns (reason, up, down)."""
    up = down = 0
    sockets = [client, remote]
    while True:
        r, _, x = select.select(sockets, [], sockets, 60.0)
        if x:
            return "socket exception", up, down
        for s in r:
            other = remote if s is client else client
            side = "client" if s is client else "server"
            try:
                data = s.recv(65536)
            except OSError as e:
                return f"{side} recv error: {e}", up, down
            if not data:
                return f"{side} closed", up, down
            try:
                other.sendall(data)
            except OSError as e:
                return f"send to {'server' if side == 'client' else 'client'} failed: {e}", up, down
            if s is client:
                up += len(data)
            else:
                down += len(data)


def close_quietly(*socks):
    for s in socks:
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            s.close()
        except OSError:
            pass


def handle_client(client, addr, a):
    tag = f"client {addr[0]}:{addr[1]}"
    t0 = time.time()
    remote = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        enable_keepalive(remote, a.keepidle, a.keepintvl, a.keepcnt, a.user_timeout * 1000)
        remote.settimeout(a.connect_timeout)
        remote.connect((a.remote_host, a.remote_port))
        remote.settimeout(None)
        enable_keepalive(client, a.keepidle, a.keepintvl, a.keepcnt, a.user_timeout * 1000)
        log(f"{tag} connected -> {a.remote_host}:{a.remote_port} via local port {remote.getsockname()[1]}")
        reason, up, down = relay(client, remote, tag)
        log(f"{tag} closed after {time.time() - t0:.0f}s: {reason} (up {up}B, down {down}B)")
    except OSError as e:
        log(f"{tag} connect/relay error: {e}")
    finally:
        close_quietly(client, remote)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="localhost")
    ap.add_argument("--port", type=int, default=14242)
    ap.add_argument("--remote-host", required=True)
    ap.add_argument("--remote-port", type=int, required=True)
    ap.add_argument("--keepidle", type=int, default=60)
    ap.add_argument("--keepintvl", type=int, default=30)
    ap.add_argument("--keepcnt", type=int, default=5)
    ap.add_argument("--user-timeout", type=int, default=120, help="TCP_USER_TIMEOUT seconds")
    ap.add_argument("--connect-timeout", type=float, default=20.0)
    ap.add_argument("--pidfile", default="state/proxy.pid")
    a = ap.parse_args()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((a.listen, a.port))
    srv.listen(5)
    os.makedirs(os.path.dirname(a.pidfile) or ".", exist_ok=True)
    with open(a.pidfile, "w") as f:
        f.write(str(os.getpid()))
    log(f"listening on {a.listen}:{a.port} -> {a.remote_host}:{a.remote_port} "
        f"(keepalive idle={a.keepidle}s intvl={a.keepintvl}s cnt={a.keepcnt}, "
        f"user_timeout={a.user_timeout}s, threaded)")
    while True:
        try:
            client, addr = srv.accept()
        except KeyboardInterrupt:
            break
        except OSError as e:
            log(f"accept error: {e}")
            time.sleep(1)
            continue
        threading.Thread(target=handle_client, args=(client, addr, a), daemon=True).start()


if __name__ == "__main__":
    main()
