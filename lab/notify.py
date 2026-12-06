"""Telegram messages from the lab: a short summary when a run ends (or the runner hits an error on a spec).

Configured by local/telegram.json (this machine's, git-ignored, never pushed); without it, or with "enabled": false, nothing is sent:
  {"token": "<the token @BotFather gave>", "chat_id": "<your chat id>", "enabled": true}
Setup: in Telegram, /newbot to @BotFather (gives the token); send any message to the new bot; open
https://api.telegram.org/bot<token>/getUpdates and copy "chat": {"id": ...}.

The runner calls notify_run_end() after a run is placed; it starts this file as its own process (fresh ratings, never blocks or
breaks the runner: a failure is one line in local/exp/runner.log at most).

  python3 lab/notify.py --test                 sends a test message (checks the token and chat id)
  python3 lab/notify.py --run NAME [--dry]     the summary of one run (--dry prints it instead of sending)

Standard library only (urllib)."""
import argparse
import glob
import html
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "home.py"))["to_main_checkout"](__file__)
if os.path.realpath(sys.path[0]) == os.path.dirname(os.path.realpath(__file__)):
    del sys.path[0]                 # run as lab/<script>.py: lab/ would come first and lab/lab.py would hide the lab package
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from soccer.paths import ROOT, local_dir   # noqa: E402

TIMEOUT = 15                    # s per request
SYSTEM_CA = "/etc/ssl/cert.pem"   # macOS's CA bundle: the python.org Python has none until "Install Certificates.command" is run
ICON = {"done": "✅", "failed": "❌", "cancelled": "⏹", "regressed": "📉", "diverged": "📉"}


def config():
    """{token, chat_id} from local/telegram.json, or None (missing, disabled or still the template)."""
    try:
        with open(os.path.join(local_dir(), "telegram.json")) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    tok, chat = str(c.get("token") or ""), str(c.get("chat_id") or "")
    if not c.get("enabled", True) or not tok or not chat or "PASTE" in tok or "PASTE" in chat:
        return None
    return {"token": tok, "chat_id": chat}


def _tls():
    """Python's own CA bundle, or the system's when this Python has none (else every HTTPS request fails verification)."""
    if ssl.get_default_verify_paths().cafile is None and os.path.exists(SYSTEM_CA):
        return ssl.create_default_context(cafile=SYSTEM_CA)
    return ssl.create_default_context()


def send(text, cfg=None):
    """Sends one HTML message; returns None on success, else the reason (never raises)."""
    cfg = cfg or config()
    if not cfg:
        return "not configured (local/telegram.json)"
    data = urllib.parse.urlencode({"chat_id": cfg["chat_id"], "text": text[:4000], "parse_mode": "HTML",
                                   "disable_web_page_preview": "true"}).encode()
    try:
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % cfg["token"], data=data)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_tls()) as r:
            ok = json.load(r).get("ok")
        return None if ok else "Telegram answered not ok"
    except urllib.error.HTTPError as e:
        try:
            return "HTTP %d: %s" % (e.code, json.load(e).get("description", ""))
        except ValueError:
            return "HTTP %d" % e.code
    except Exception as e:                           # no network, timeout
        return repr(e)


def _e(s):
    return html.escape(str(s), quote=False)


def _elo(p):
    return "%.0f ± %.0f" % (p["elo"], (p["hi"] - p["lo"]) / 2) if p.get("hi") is not None else "%.0f" % p["elo"]


def summary(name):
    """The message for a finished run, from the same data as `lab.py runs` (run_row) and its estimates."""
    from lab import ladder, tracker
    from lab.lab import run_row
    r = run_row(name, tracker.load_results())
    state, reason = r.get("state") or "?", r.get("stop_reason") or ""
    size = r.get("size") or 5
    lines = ["%s <b>%s</b> %s%s" % (ICON.get(state, "ℹ️"), _e(name), _e(state), " (%s)" % _e(reason) if reason and reason != state else "")]
    cost = r.get("cost_hours") or {}
    upd = "%s/%s updates" % (r.get("update") if r.get("update") is not None else "?", r.get("target") or "?")
    hours = " · %.1f h train + %.1f h eval" % (cost.get("train") or 0, cost.get("eval") or 0) if cost else ""
    lines.append("%dv%d · %s%s" % (size, size, upd, hours))
    p = r.get("player")
    if p and p.get("elo") is not None:
        lines.append("Player <b>%s</b>: Elo %s%s" % (_e(p["name"]), _elo(p), "" if p.get("placed") else " (still placing)"))
        if p.get("agf") is not None:
            lines.append("agf %.2f / aga %.2f per 90 s" % (p["agf"], p.get("aga") or 0))
    else:
        st = tracker.run_status(name)
        lines.append("No player%s" % (": " + _e(st["no_player"]) if st.get("no_player") else ""))
    est = [e for e in ladder.estimates(run=name) if e.get("elo") is not None]
    if est:
        start = next((e for e in est if not e.get("update")), None)
        best = max(est, key=lambda e: e["elo"])
        lines.append("Estimates: start %s → best %.0f (u%s) → last %.0f (u%s), %d checks" % (
            "%.0f" % start["elo"] if start else "?", best["elo"], best.get("update"), est[-1]["elo"], est[-1].get("update"), len(est)))
    st = tracker.run_status(name)
    if st.get("error"):
        lines.append("Error: <code>%s</code>" % _e(st["error"])[:300])
    queue = sorted(glob.glob(os.path.join(tracker.EXP, "queue", "*.json")))
    if queue:
        try:
            nxt = json.load(open(queue[0])).get("name", "?")
        except (OSError, ValueError):
            nxt = os.path.basename(queue[0])
        lines.append("Next: <code>%s</code>%s" % (_e(nxt), " (+%d queued)" % (len(queue) - 1) if len(queue) > 1 else ""))
    else:
        lines.append("Queue empty: the runner plays rating rounds")
    if p and p.get("elo") is not None:
        lines.append("<i>The Elo keeps settling: read it again later.</i>")
    return "\n".join(lines)


def notify_run_end(name, log=None):
    """Called by the runner at the end of a run: sends the summary from its own process, without waiting."""
    if not config():
        return
    try:
        subprocess.Popen([sys.executable, os.path.join(ROOT, "lab", "notify.py"), "--run", name],
                         cwd=ROOT, env=dict(os.environ, SOCCER_LAB_HERE="1"), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as e:
        if log:
            log("%s: Telegram message not started: %r" % (name, e))


def notify_text(text, log=None):
    """A short message sent from the caller's process (e.g. the runner's error on a spec); errors only logged."""
    if not config():
        return
    err = send(text)
    if err and log:
        log("Telegram message failed: %s" % err)


def main():
    ap = argparse.ArgumentParser(description="Telegram messages from the lab (local/telegram.json)")
    ap.add_argument("--run", help="send the summary of this run")
    ap.add_argument("--test", action="store_true", help="send a test message")
    ap.add_argument("--dry", action="store_true", help="print the message instead of sending it")
    a = ap.parse_args()
    if a.test:
        text = "⚽ simple-soccer lab: Telegram messages work (%s)" % time.strftime("%Y-%m-%d %H:%M")
    elif a.run:
        text = summary(a.run)
    else:
        ap.error("--run NAME or --test")
    if a.dry:
        print(text)
        return
    err = send(text)
    if a.run:                                        # started by the runner: one line in its log
        try:
            from lab import tracker
            with open(os.path.join(tracker.EXP, "runner.log"), "a") as f:
                f.write("[%s] %s: Telegram summary %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), a.run, "sent" if not err else "failed: " + err))
        except OSError:
            pass
    if err:
        print("not sent: %s" % err, file=sys.stderr)
        sys.exit(1)
    print("sent")


if __name__ == "__main__":
    main()
