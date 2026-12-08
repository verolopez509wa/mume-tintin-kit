# mume-tintin-kit

A small companion kit for playing MUME (a text MUD) with
TinTin++ on an always-on machine. You play; the kit keeps the
link healthy and gives you shortcuts. It does not play for you.

## What it does

- **Reconnect that respects logging out.** If the link drops, it reconnects after a short
  delay. `rent` and `quit` set a pause flag so it stays logged out on purpose.
- **Dead-link watchdog.** If nothing arrives from the server for a while (a suspended
  machine, a half-open TCP link), it drops the link so the reconnect logic can take over.
- **Keepalive.** Sends `score` and `info` on timers after login, and optionally runs a
  local TCP proxy with kernel keepalive and a send timeout (`--proxy`).
- **Brief mode and link settings** applied once after login (all editable in `config.tin`).
- **Travel macros.** Fixed speedwalk aliases, each labelled with its required start room.
- **Manual combat shortcuts** (`zh`, `zk`, `zb`, `zf`, ...) plus warning banners. Banners only
  print. Nothing fights, flees or walks unless you type it. Please keep it that way: MUME's
  rules forbid automating play decisions.

## Setup (5 lines)

```
sudo apt install tintin++ tmux python3              # Debian/Ubuntu; any tintin++ 2.02+ works
cp config.example.tin config.tin                    # then set mume_host and mume_port in it
tmux new -s mume bin/mume-kit                       # add --proxy to go through the keepalive proxy
# log in by hand at the prompt (the kit ships no autologin and stores no credentials)
python3 tests/run_tests.py                          # optional: run the test suite (no real game needed)
```

MUME's host and port are public: look them up on MUME's own website and put them in
`config.tin`. Nothing is hard-coded here.

## Using it

| Command | What it does |
|---|---|
| `go_inn`, `go_commissary`, ... | Travel macros (type `travel_help` for the list). Start in the stated room. |
| `zs zst zi zl zeq zinv` | score, stat, info, look, eq, inventory |
| `zh zk zb zbd zf zres zass <target>` | hit, kill, bash, bash disengage, flee, rescue, assist (your choice, each time) |
| `setesc {s;e;e;n}` then `esc` | Store and run your own escape route. F1 = flee, F2 = run it |
| `mume_settings` | Re-send the login settings (brief mode etc.) by hand |
| `bin/mume-resume` | Clear the pause flag after you rented or quit |

Your own additions go in `tin/local.tin` (git-ignored). Travel routes are examples for the
orc starting area; rooms change, so re-check a route before you rely on it.

## Files

```
config.example.tin   all settings, with placeholders for host and port
tin/main.tin         entry point        tin/reconnect.tin   pause-aware reconnect
tin/watchdog.tin     dead-link watchdog tin/keepalive.tin   login settings and timers
tin/logout-guard.tin pause on rent/quit tin/manual.tin      manual shortcuts and alerts
tin/travel.tin       speedwalk macros   tools/keepalive-proxy.py   optional TCP keepalive proxy
tests/               run_tests.py and fake_mud.py (a local test double, never a real game)
```

## Status

Early and small. The test suite (43 checks) passes on Debian Linux with tintin++ 2.02.20,
using only a local fake server. This public version has **not** been run against the real
game, and Windows and macOS are untested. The ideas come from a private setup used for
hands-on play sessions. The travel routes are carried over from it and not re-verified here.
Bug reports and fixes are welcome.

## License

License: MIT (see `LICENSE`). Copyright (c) 2026 Veronica Lopez.
