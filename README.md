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
tmux new -s mume sh bin/mume-kit     # add --proxy to go through the keepalive proxy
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
| `sh bin/mume-resume` | Clear the pause flag after you rented or quit |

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

Early and small. The test suite (43 checks) passes on Debian Linux with tintin++ 2.02.20
and 2.02.41, using only a local fake server.

Tested live on MUME (one short session, Dec 8 2026): connect through the keepalive proxy,
login handling and settings, keepalive over an 8 minute idle, four travel macros
(`go_inn`, `go_commissary`, `comm_board`, `inn_board`) and the pause-aware logout guard on
`rent`. Not verified live: the dead-link watchdog recovery (no real link drop happened;
it is tested only against the fake server), the other travel routes, and the reconnect
after an unplanned drop. Windows and macOS are untested.

The ideas come from a private setup used for hands-on play sessions. Bug reports and fixes
are welcome.

## Design rules

- No autologin and no stored credentials. You type your own login.
- Manual play only. Nothing fights, flees or walks unless you type it.
- Pause-aware. After `rent` or `quit` the kit stays logged out until you clear the flag.
- Nothing is hard-coded: host and port come from your own `config.tin`.
- Built with Grok, then checked by running it: a local test double for the repeatable checks, and a live session for the rest.

## Next

- Run a longer live session that includes a real link drop, to verify the watchdog and reconnect on the real game.
- Check the remaining travel routes live.

## License

License: MIT (see `LICENSE`). Copyright (c) 2026 Veronica Lopez.
