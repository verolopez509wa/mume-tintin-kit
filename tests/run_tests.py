#!/usr/bin/env python3
"""Test suite for mume-tintin-kit. Standard library only. Needs tintin++ (tt++).

It never contacts a real MUD: connection tests use tests/fake_mud.py, a local
test double on localhost. Run from anywhere:  python3 tests/run_tests.py
"""
import fcntl, glob, json, os, pty, re, select, shutil, signal, socket, struct
import subprocess, sys, tempfile, termios, time

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
ANSI = re.compile(r"\x1b\[[0-9;?<>=]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[=>]")
BAD = re.compile(r"ERROR|WARNING|NOT FOUND|MISSING|UNDEFINED|INVALID|SYNTAX|FATAL|Segmentation", re.I)
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + (("  -- " + detail) if (detail and not ok) else ""), flush=True)


def clean(text):
    return ANSI.sub("", text).replace("\r", "")


def run_tt(script_args, seconds, inputs=(), extra_cwd=None):
    """Run tt++ in a pty for `seconds`, typing `inputs` [(t, text)]. Returns cleaned output."""
    m, s = pty.openpty()
    fcntl.ioctl(s, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 160, 0, 0))
    env = dict(os.environ, TERM="xterm")
    p = subprocess.Popen(["tt++", "-G"] + script_args, stdin=s, stdout=s, stderr=s,
                         cwd=extra_cwd or KIT, env=env, start_new_session=True)
    os.close(s)
    out = b""
    t0 = time.time()
    pending = sorted(inputs)
    while time.time() - t0 < seconds and p.poll() is None:
        while pending and time.time() - t0 >= pending[0][0]:
            os.write(m, pending.pop(0)[1].encode())
        r, _, _ = select.select([m], [], [], 0.2)
        if r:
            try:
                d = os.read(m, 65536)
            except OSError:
                break
            if not d:
                break
            out += d
    if p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
    p.wait()
    os.close(m)
    return clean(out.decode(errors="replace"))


class FakeMud:
    def __init__(self, tmp, mode, seconds=40):
        self.ev = os.path.join(tmp, "events.jsonl")
        pf = os.path.join(tmp, "port")
        self.p = subprocess.Popen([PY, os.path.join(KIT, "tests", "fake_mud.py"), "--port-file", pf,
                                   "--events", self.ev, "--mode", mode, "--max-seconds", str(seconds)])
        for _ in range(50):
            if os.path.exists(pf) and open(pf).read().strip():
                break
            time.sleep(0.1)
        self.port = int(open(pf).read())

    def events(self):
        if not os.path.exists(self.ev):
            return []
        return [json.loads(l) for l in open(self.ev) if l.strip()]

    def received(self):
        return [e["line"] for e in self.events() if e["ev"] == "recv"]

    def connections(self):
        return len([e for e in self.events() if e["ev"] == "connect"])

    def stop(self):
        self.p.kill()
        self.p.wait()


def write_config(tmp, port, **over):
    v = dict(mume_host="localhost", mume_port=str(port), mume_state_dir=os.path.join(tmp, "state"),
             mume_reconnect_delay="1", mume_wd_limit="3", mume_wd_every="1",
             mume_ka_score_every="2", mume_ka_info_every="3", mume_pause_clear_after="3")
    v.update(over)
    path = os.path.join(tmp, "config.tin")
    with open(path, "w") as f:
        for k, val in v.items():
            f.write("#var %s {%s}\n" % (k, val))
    return path


def kit_run(tmp, mode, seconds, inputs=(), pre=None, **over):
    srv = FakeMud(tmp, mode, seconds + 8)
    cfg = write_config(tmp, srv.port, **over)
    if pre:
        pre(tmp)
    out = run_tt(["-e", "#var mume_config {%s}" % cfg, "tin/main.tin"], seconds, inputs)
    time.sleep(0.5)
    log = ""
    lp = os.path.join(tmp, "state", "connect.log")
    if os.path.exists(lp):
        log = open(lp).read()
    srv.stop()
    return srv, out, log


# ---------------------------------------------------------------- tests
def test_tintin_installed():
    exe = shutil.which("tt++")
    check("tintin++ is installed (tt++ on PATH)", exe, "install it, see README")
    if exe:
        v = subprocess.run(["tt++", "-V"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        check("tt++ -V reports a version", "TinTin++" in (v.stdout + v.stderr), v.stdout + v.stderr)


def test_harness_detects_errors():
    with tempfile.TemporaryDirectory() as t:
        bad = os.path.join(t, "bad.tin")
        open(bad, "w").write("#read {does/not/exist.tin}\n#nop broken\n#end\n")
        out = run_tt([bad], 5)
        check("load-checker flags a deliberately broken file (control)", BAD.search(out), out[-200:])


def test_load_every_tin():
    with tempfile.TemporaryDirectory() as t:
        cfg = write_config(t, 1)
        files = sorted(glob.glob(os.path.join(KIT, "tin", "*.tin")))
        files += [os.path.join(KIT, "config.example.tin")]
        for f in files:
            rel = os.path.relpath(f, KIT)
            h = os.path.join(t, "h.tin")
            pre = "" if rel.endswith(("main.tin", "config.example.tin")) else \
                "#read {%s}\n#read {tin/reconnect.tin}\n" % cfg
            if rel.endswith("main.tin"):
                pre = "#var mume_no_connect 1\n#var mume_config {%s}\n" % cfg
            open(h, "w").write(pre + "#read {%s}\n#showme LOADED_OK\n#end\n" % rel)
            out = run_tt([h], 6)
            bad = [l for l in out.splitlines() if BAD.search(l)]
            check("loads with no errors: " + rel, "LOADED_OK" in out and not bad, "; ".join(bad[:3]) or out[-200:])


def split_statements(body):
    """Split on ; and newlines, but not inside braces."""
    out, cur, depth = [], "", 0
    for c in body:
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if c in ";\n" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
    out.append(cur)
    return [x.strip() for x in out if x.strip() and not x.strip().startswith("#nop")]


def brace_groups(text, start):
    """Return list of (content) brace groups following position start, up to 3."""
    groups, i, depth, cur = [], start, 0, None
    while i < len(text) and len(groups) < 3:
        c = text[i]
        if c == "{":
            if depth == 0:
                cur = i + 1
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                groups.append(text[cur:i])
        elif depth == 0 and c == "\n":
            break
        i += 1
    return groups


def test_no_auto_combat_lint():
    verbs = re.compile(r"^(kill|hit|bash|flee|rescue|assist|disengage|backstab|cast|berserk|wimpy|protect|k|f)\b", re.I)
    problems, n = [], 0
    allowed = re.compile(r"^(#showme|#bell|#line ignore #showme|#var|#delay|#system|#undelay|#format|#math|#script|#zap|#if|#send|#read|#gts|\}|\{)")
    for f in sorted(glob.glob(os.path.join(KIT, "tin", "*.tin"))):
        text = open(f).read()
        base = os.path.basename(f)
        for m in re.finditer(r"^#(action|ticker|event)\b", text, re.M):
            n += 1
            groups = brace_groups(text, m.end())
            body = groups[1] if len(groups) > 1 else ""
            for st in split_statements(body):
                if verbs.match(st):
                    problems.append("%s: %s body sends a combat command: %s" % (base, m.group(1), st[:60]))
                if base in ("manual.tin", "travel.tin") and m.group(1) == "action" and not re.match(r"^(#showme|#bell|#line ignore #showme)", st):
                    problems.append("%s: action does more than print: %s" % (base, st[:60]))
    check("no #action/#ticker/#event sends a combat command (%d checked); manual/travel actions only print" % n, not problems, "; ".join(problems[:3]))
    manual = open(os.path.join(KIT, "tin", "manual.tin")).read()
    check("manual.tin defines combat aliases (zh zk zb zf) for manual use", all("#alias {%s}" % a in manual for a in ("zh", "zk", "zb", "zf")))


def test_nop_semicolons():
    bad = []
    for f in glob.glob(os.path.join(KIT, "tin", "*.tin")) + [os.path.join(KIT, "config.example.tin")]:
        for i, l in enumerate(open(f), 1):
            if re.match(r"\s*#nop\b.*;", l):
                bad.append("%s:%d" % (os.path.basename(f), i))
    check("no semicolon inside a #nop comment (tintin would run the rest as commands)", not bad, ", ".join(bad))


def test_watchdog_dry_run():
    with tempfile.TemporaryDirectory() as t:
        srv, out, log = kit_run(t, "silent", 12)
        n = srv.connections()
        check("watchdog: silent server link is dropped and re-opened (>=2 connections)", n >= 2, "connections=%d\n%s" % (n, log))
        check("watchdog: log records 'zapping dead link' then a reconnect",
              re.search(r"watchdog: no server output.*zapping dead link(.|\n)*reconnect: connecting", log), log)
        check("watchdog: only the expected commands reached the server (none)", srv.received() == [] or set(srv.received()) <= {"score", "info", "brief", "change linkdrop 0", "change spam description off"}, str(srv.received()))


def test_watchdog_quiet_when_healthy():
    with tempfile.TemporaryDirectory() as t:
        srv, out, log = kit_run(t, "chatty", 8)
        check("watchdog: healthy chatty link is not dropped (1 connection)", srv.connections() == 1 and "watchdog:" not in log, "connections=%d\n%s" % (srv.connections(), log))


def test_pause_flag_blocks_watchdog():
    def pre(t):
        pass
    with tempfile.TemporaryDirectory() as t:
        srv = FakeMud(t, "silent", 20)
        cfg = write_config(t, srv.port)
        state = os.path.join(t, "state")
        os.makedirs(state, exist_ok=True)

        def touch_later():
            time.sleep(1.5)
            open(os.path.join(state, "paused"), "w").close()
        import threading
        th = threading.Thread(target=touch_later)
        th.start()
        out = run_tt(["-e", "#var mume_config {%s}" % cfg, "tin/main.tin"], 9)
        th.join()
        log = open(os.path.join(state, "connect.log")).read() if os.path.exists(os.path.join(state, "connect.log")) else ""
        n = srv.connections()
        srv.stop()
        check("pause flag: watchdog does not drop the link while paused", n == 1 and "watchdog:" not in log, "connections=%d\n%s" % (n, log))


def test_pause_flag_blocks_connect():
    def pre(t):
        os.makedirs(os.path.join(t, "state"), exist_ok=True)
        open(os.path.join(t, "state", "paused"), "w").close()
    with tempfile.TemporaryDirectory() as t:
        srv, out, log = kit_run(t, "chatty", 4, pre=pre)
        check("pause flag: reconnect logic stays logged out (0 connections)", srv.connections() == 0 and "pause flag present" in log, "connections=%d\n%s" % (srv.connections(), log))


def test_keepalive_and_brief():
    with tempfile.TemporaryDirectory() as t:
        srv, out, log = kit_run(t, "login", 11)
        rx = srv.received()
        for cmd in ("brief", "change linkdrop 0", "change spam description off"):
            check("login settings sent after the login text: " + cmd, cmd in rx, str(rx))
        check("keepalive: 'score' sent repeatedly (>=2)", rx.count("score") >= 2, str(rx))
        check("keepalive: 'info' sent on its own timer", "info" in rx, str(rx))
        check("keepalive: nothing else was sent", set(rx) <= {"brief", "change linkdrop 0", "change spam description off", "score", "info"}, str(rx))


def test_travel_and_manual_aliases():
    with tempfile.TemporaryDirectory() as t:
        srv, out, log = kit_run(t, "login", 9, inputs=[(3, "go_inn\n"), (4, "zs\n"), (5, "zk orc\n")], mume_ka_score_every="100", mume_ka_info_every="100", mume_wd_limit="100")
        rx = srv.received()
        check("travel macro go_inn sends exactly s then s", [x for x in rx if x in ("s",)] == ["s", "s"], str(rx))
        check("manual alias zs sends score", "score" in rx, str(rx))
        check("manual combat alias fires only when typed (zk orc -> kill orc)", "kill orc" in rx, str(rx))


def test_logout_guard():
    with tempfile.TemporaryDirectory() as t:
        flag = os.path.join(t, "state", "paused")
        seen = {}
        import threading

        def watch():
            time.sleep(4.5)
            seen["during"] = os.path.exists(flag)
        th = threading.Thread(target=watch)
        th.start()
        srv, out, log = kit_run(t, "login", 12, inputs=[(3, "quit\n")], mume_ka_score_every="100", mume_ka_info_every="100", mume_wd_limit="100")
        th.join()
        check("logout guard: 'quit' sets the pause flag", seen.get("during") is True, str(seen))
        check("logout guard: quit reaches the game", "quit" in srv.received(), str(srv.received()))
        check("logout guard: flag cleared if still connected after the delay", not os.path.exists(flag), "flag still present")


def test_proxy():
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run([PY, os.path.join(KIT, "tools", "keepalive-proxy.py")], capture_output=True, text=True)
        check("proxy: host and port are required arguments (no hard-coded host)", r.returncode != 0 and "required" in r.stderr, r.stderr[-200:])
        srv = FakeMud(t, "chatty", 15)
        s = socket.socket(); s.bind(("localhost", 0)); pport = s.getsockname()[1]; s.close()
        p = subprocess.Popen([PY, os.path.join(KIT, "tools", "keepalive-proxy.py"), "--remote-host", "localhost",
                              "--remote-port", str(srv.port), "--port", str(pport), "--pidfile", os.path.join(t, "p.pid")],
                             stderr=subprocess.PIPE, text=True)
        time.sleep(1)
        got = b""
        try:
            c = socket.create_connection(("localhost", pport), timeout=3)
            c.sendall(b"hello via proxy\n")
            c.settimeout(2)
            t0 = time.time()
            while time.time() - t0 < 2.5:
                try:
                    got += c.recv(4096)
                except socket.timeout:
                    break
            c.close()
        finally:
            time.sleep(0.5)
            p.kill()
            err = p.stderr.read()
        check("proxy: relays server -> client", b"Test server ready" in got, repr(got[:80]))
        check("proxy: relays client -> server", "hello via proxy" in srv.received(), str(srv.received()))
        check("proxy: logs open and close", "connected ->" in err and "closed after" in err, err[-300:])
        srv.stop()


def test_scripts_syntax():
    for f in ("bin/mume-kit", "bin/mume-resume", "tools/log.sh"):
        r = subprocess.run(["sh", "-n", os.path.join(KIT, f)], capture_output=True, text=True)
        check("shell syntax ok: " + f, r.returncode == 0, r.stderr)
    r = subprocess.run([PY, "-m", "py_compile", os.path.join(KIT, "tools", "keepalive-proxy.py"), os.path.join(KIT, "tests", "fake_mud.py")], capture_output=True, text=True)
    check("python syntax ok: tools and tests", r.returncode == 0, r.stderr)


def test_generic_secret_scan():
    pats = {
        "IPv4 address": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"),
        "URL": re.compile(r"https?://|wss?://", re.I),
        "email address": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
        "secret-looking word": re.compile(r"api[_-]?key|secret|token|bearer|passw(or)?d\s*[:=]", re.I),
        "absolute home/work path": re.compile(r"/home/\w+|/work" r"space/|/Users/"),
    }
    hits = []
    for root, _, files in os.walk(KIT):
        for fn in files:
            if fn.endswith((".pyc", ".zip")) or "__pycache__" in root or fn == "run_tests.py" or "/state" in root or "config.tin" == fn:
                continue
            p = os.path.join(root, fn)
            try:
                text = open(p, errors="replace").read()
            except OSError:
                continue
            for label, rx in pats.items():
                m = rx.search(text)
                if m:
                    hits.append("%s: %s (%s)" % (os.path.relpath(p, KIT), label, m.group(0)[:30]))
    check("generic scan of the tree: no IPs, URLs, emails, secrets or private paths", not hits, "; ".join(hits[:5]))


def main():
    for fn in [test_tintin_installed, test_scripts_syntax, test_harness_detects_errors, test_load_every_tin,
               test_nop_semicolons, test_no_auto_combat_lint, test_watchdog_dry_run, test_watchdog_quiet_when_healthy,
               test_pause_flag_blocks_watchdog, test_pause_flag_blocks_connect, test_keepalive_and_brief,
               test_travel_and_manual_aliases, test_logout_guard, test_proxy, test_generic_secret_scan]:
        if fn is not test_tintin_installed and not shutil.which("tt++") and fn.__name__ != "test_scripts_syntax" and fn.__name__ not in ("test_nop_semicolons", "test_generic_secret_scan", "test_proxy"):
            continue
        try:
            fn()
        except Exception as e:  # report, keep going
            check(fn.__name__ + " ran without crashing", False, repr(e))
    failed = [r for r in results if not r[1]]
    print("\n%d checks, %d passed, %d failed" % (len(results), len(results) - len(failed), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
