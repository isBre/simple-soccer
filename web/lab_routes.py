"""The Lab's HTTP side of the web app (web/app.py subclasses Handler and starts the helpers): the routes of the Lab's JSON API
(lab/dashboard.py builds every answer and lists the routes), the static pages, and what runs beside the server:
  Live.listen()       receives the live demo match (UDP JSON on 127.0.0.1:7310, sent by lab/live.py) for /api/live
  health_sampler()    a health line every 10 s (lab/health_log.py) while no other sampler writes logs/health.log
  follow_live()       the live demo match (lab/live.py) of this machine's current run while no one else (the runner's --viewer) plays it
There is NO login: use it on a trusted network only."""
import glob
import json
import mimetypes
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote

from lab import dashboard as d
from lab import lab  # lab/lab.py: the agent CLI; /api/v1 serves the same functions


class Live:
    """Latest match state from the viewer (UDP JSON packets): 'meta' (pitch, kits, players) and 'frame' (positions)."""
    cond = threading.Condition()
    meta = None
    frame = None
    seq = 0
    meta_seq = 0
    received = 0.0
    bound = False                 # this server receives the stream (another one on this machine may hold the port)

    @classmethod
    def listen(cls, port=7310):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            print("live demo: port %d is taken (another web app on this machine shows it)" % port, flush=True)
            return
        cls.bound = True
        while True:
            data = sock.recv(65535)
            try:
                kind = json.loads(data).get("k")
            except ValueError:
                continue
            with cls.cond:
                if kind == "m":
                    cls.meta = data
                    cls.meta_seq += 1
                else:
                    cls.frame = data
                    cls.seq += 1
                cls.received = time.time()
                cls.cond.notify_all()


def health_sampler():
    """Health line every 10 s while no other sampler (lab/health_log.py started by lab/run.sh) keeps logs/health.log fresh."""
    from lab import health_log
    try:
        health_log.sample(only_if_quiet=True)
    except Exception as e:                                       # never takes the server down
        print("health sampler stopped: %r" % e, flush=True)


_live_child = None               # the lab/live.py this server started (follow_live), if any


def stop_live():
    """Stops the live demo match this server started (before it restarts itself: a new server starts its own)."""
    p = _live_child
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(10)
        except Exception:
            p.kill()


def follow_live(every=10):
    """The live demo match (lab/live.py) of this machine's current run: the running experiment, else the most recently updated one
    (lab/tracker.py viewer_target). Only while no other lab/live.py runs (the runner's --viewer owns it while it trains: started
    and paused by it and by lab/thermal_guard.py); this one steps back as soon as another appears. Only the server that receives the
    stream (Live.bound) plays it."""
    import subprocess
    from lab import tracker
    global _live_child
    own, cur = None, None
    while True:
        _live_child = own
        time.sleep(every)
        if not Live.bound:
            continue
        if own is not None and own.poll() is not None:          # ours ended (crashed or was stopped): start it again below
            own = cur = None
        try:
            pids = subprocess.run(["pgrep", "-f", "lab/live.py"], capture_output=True, text=True).stdout.split()
        except OSError:
            continue
        others = [p for p in pids if own is None or int(p) != own.pid]
        tag, model = tracker.viewer_target()
        if tag and not (os.path.exists(os.path.join(d.ROOT, model)) or glob.glob(os.path.join(d.ROOT, "out_5v5", "ckpt", tag + "_u*.json"))):
            tag = None                                           # its nets are not on this machine (an imported run)
        if own is not None and (others or tag != cur):
            own.terminate()
            try:
                own.wait(10)
            except subprocess.TimeoutExpired:
                own.kill()
            own = cur = None
        if own is None and not others and tag:
            own, cur = tracker.viewer_window(tag, model), tag
            _live_child = own
            print("live demo: follows %s (pid %d)" % (tag, own.pid), flush=True)


class Handler(BaseHTTPRequestHandler):
    def send(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(self.path.split("?")[0])
        try:
            if path == "/api/overview":
                return self.send(json.dumps(d.overview(), default=str).encode(), "application/json")
            if path.startswith("/api/run/"):
                try:
                    return self.send(json.dumps(d.run_detail(path[len("/api/run/"):]), default=str).encode(), "application/json")
                except lab.LabError as e:
                    return self.send(json.dumps({"error": e.error}).encode(), "application/json", 404)
            if path.startswith("/api/v1/") or path == "/api/v1":
                return self.api_v1(path, self.path.split("?", 1)[1] if "?" in self.path else "")
            if path == "/api/runs/where":                          # the Runs page's SQL filter and seed groups (lab/labdb.py)
                from urllib.parse import parse_qsl
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                return self.send(json.dumps(d.runs_where(q.get("q", "")), default=str).encode(), "application/json")
            if path == "/api/live":
                return self.live()
            if path == "/api/docs":
                return self.send(json.dumps({"docs": [{k: v for k, v in x.items() if k != "file"} for x in d.doc_list()]}).encode(), "application/json")
            if path.startswith("/api/docs/"):
                doc = next((x for x in d.doc_list() if x["id"] == path[len("/api/docs/"):]), None)
                if doc is None:
                    return self.send(json.dumps({"error": "unknown document"}).encode(), "application/json", 404)
                return self.send(open(doc.pop("file"), "rb").read(), "text/markdown; charset=utf-8")
            if path == "/api/docfile":                              # images of the documents: only pictures under docs/ and icon.svg
                from urllib.parse import parse_qsl
                rel = dict(parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else "")).get("path", "")
                full = os.path.realpath(os.path.join(d.ROOT, rel))
                ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml"}.get(os.path.splitext(full)[1].lower())
                if not ctype or not (full.startswith(os.path.join(d.ROOT, "docs") + os.sep) or full == os.path.join(d.ROOT, "icon.svg")) or not os.path.isfile(full):
                    return self.send(b"not found", "text/plain", 404)
                return self.send(open(full, "rb").read(), ctype)
            if path == "/api/ranking":
                from urllib.parse import parse_qsl
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                size = int(q.get("size", 5)) if str(q.get("size", 5)).isdigit() and 1 <= int(q.get("size", 5)) <= 5 else 5
                return self.send(json.dumps(d.ladder.ranking(size), default=float).encode(), "application/json")
            if path == "/api/ranking/progress":                  # the Ranking page's progress card (elo/progress.py)
                return self.send(json.dumps(d.ladder.progress(), default=float).encode(), "application/json")
            if path == "/api/metrics":                            # the Ranking page's Play view (elo/metrics.py)
                from urllib.parse import parse_qsl
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                size = int(q.get("size", 5)) if str(q.get("size", 5)).isdigit() and 1 <= int(q.get("size", 5)) <= 5 else 5
                return self.send(json.dumps(d.play_table(size), default=float).encode(), "application/json")
            if path == "/api/dataset":
                return self.send(json.dumps(d.dataset_view(), default=float).encode(), "application/json")
            if path.startswith("/api/dataset/match/"):
                from il import analysis
                try:
                    return self.send(json.dumps(analysis.match_frames(path[len("/api/dataset/match/"):])).encode(), "application/json")
                except KeyError:
                    return self.send(json.dumps({"error": "unknown match"}).encode(), "application/json", 404)
            if path == "/api/moments" or path == "/api/moments/clip":
                from urllib.parse import parse_qsl
                from lab import moments
                if path == "/api/moments":
                    return self.send(json.dumps(moments.summary()).encode(), "application/json")
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                try:
                    c = moments.clip(q.get("kind", "pass_ok"), q.get("mode", "random"), q.get("source", "any"))
                except KeyError:
                    return self.send(json.dumps({"error": "unknown kind"}).encode(), "application/json", 404)
                return self.send(json.dumps(c, default=float).encode(), "application/json")
            if path == "/api/live/opponents":
                return self.send(json.dumps({"opponents": d.live_opponents(), "selected": d.live_selected(), "mode": d.live_mode()}).encode(), "application/json")
            if path == "/api/health":
                from urllib.parse import parse_qsl
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                return self.send(json.dumps(d.health_view(float(q.get("hours", 12)))).encode(), "application/json")
            if path == "/results.md":
                return self.send(open(os.path.join(d.EXP, "results.md"), "rb").read(), "text/plain; charset=utf-8")
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            full = os.path.realpath(os.path.join(d.STATIC, name))
            if not full.startswith(os.path.realpath(d.STATIC) + os.sep) or not os.path.isfile(full):
                return self.send(b"not found", "text/plain", 404)
            return self.send(open(full, "rb").read(), (mimetypes.guess_type(full)[0] or "application/octet-stream") + "; charset=utf-8")
        except Exception as e:                                 # a half-written log must not kill the server
            return self.send(json.dumps({"error": repr(e)}).encode(), "application/json", 500)

    def do_POST(self):
        """The writes, same-origin only (a page on another site cannot trigger them): the live opponent and mode, and a label of
        the Moments page (local/data.db labels, soccer/game/datadb.py)."""
        path = unquote(self.path.split("?")[0])
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin", "")
        if path == "/api/moments/label":
            if origin and origin.split("://")[-1] != host:
                return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)
            from lab import moments
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 8192)) or b"{}")
                return self.send(json.dumps(moments.label(body)).encode(), "application/json")
            except (ValueError, TypeError):
                return self.send(json.dumps({"error": "bad label"}).encode(), "application/json", 400)
        if path == "/api/live/mode":
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)) or b"{}")
            except ValueError:
                body = {}
            mode = "puzzle" if body.get("mode") == "puzzle" else "match"
            if origin and origin.split("://")[-1] != host:
                return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)
            json.dump({"mode": mode}, open(d.LIVE_MODE + ".tmp", "w"))
            os.replace(d.LIVE_MODE + ".tmp", d.LIVE_MODE)
            return self.send(json.dumps({"mode": mode}).encode(), "application/json")
        if path != "/api/live/opponent" or (origin and origin.split("://")[-1] != host):
            return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)) or b"{}")
            sel = d.live_select(str(body.get("id", "")))
        except (ValueError, OSError):
            sel = None
        if sel is None:
            return self.send(json.dumps({"error": "unknown opponent"}).encode(), "application/json", 400)
        return self.send(json.dumps({"selected": sel["id"], "label": sel["label"]}).encode(), "application/json")

    def api_v1(self, path, qs):
        """/api/v1/<command>[/<positional>...]?option=value -> lab/lab.py <command> ... (read-only commands only)."""
        from urllib.parse import parse_qsl
        parts = [p for p in path[len("/api/v1"):].split("/") if p]
        if not parts:
            body = {"commands": ["status", "runs?where=&sort=&group=seed", "run/<name>", "evals", "best", "compare?a=&b=", "ablation", "events?since=", "queue", "schema", "ranking?league=", "players",
                                 "metrics?size=&run=&player=&keys=", "query?sql=", "db", "data"],
                    "docs": "AGENTS.md, lab/schema.json", "cli": "python3 lab/lab.py -h"}
            return self.send(json.dumps(lab.envelope(body)).encode(), "application/json")
        cmd, pos = parts[0], parts[1:]
        q = dict(parse_qsl(qs))
        if cmd not in lab.COMMANDS or cmd == "queue" and q.get("action", "list") != "list" or cmd in ("ladder", "ckpt", "backup") \
                or cmd in ("db", "data") and pos[:1] not in ([], ["status"]) \
                or cmd == "players" and (pos[:1] not in ([], ["list"]) or "yes" in q):
            return self.send(json.dumps({"error": "unknown or not allowed: %s" % cmd, "hint": "GET /api/v1 lists the commands (read-only)"}).encode(), "application/json", 404)
        argv = [cmd] + ([q.pop("a", ""), q.pop("b", "")] if cmd == "compare" else ["list"] if cmd == "queue"
                        else [q.pop("sql", "")] if cmd == "query" else pos)
        q.pop("action", None)
        for k, v in q.items():
            argv += ["--" + k, v]
        try:
            a = lab.parser().parse_args(argv)
            body, code = lab.envelope(lab.COMMANDS[cmd](a)), 200
        except SystemExit:
            body, code = {"error": "bad parameters", "hint": "same options as: python3 lab/lab.py %s -h" % cmd}, 400
        except lab.LabError as e:
            body, code = {"error": e.error, "hint": e.hint}, 404
        return self.send(json.dumps(body, default=str).encode(), "application/json", code)

    def live(self):
        """Server-sent events: the latest meta (when it changes) and every frame, at most 30 per second."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        seen, seen_meta, last_beat = -1, -1, time.time()
        try:
            while True:
                with Live.cond:
                    Live.cond.wait_for(lambda: Live.seq != seen or Live.meta_seq != seen_meta, timeout=2.0)
                    meta, frame, mseq, fseq, rec = Live.meta, Live.frame, Live.meta_seq, Live.seq, Live.received
                out = b""
                if meta is not None and mseq != seen_meta:
                    out += b"event: meta\ndata: " + meta + b"\n\n"
                    seen_meta = mseq
                if frame is not None and fseq != seen:
                    out += b"data: " + frame + b"\n\n"
                    seen = fseq
                if not out and time.time() - last_beat > 2.0:
                    out = b"event: idle\ndata: %d\n\n" % int(time.time() - rec if rec else -1)       # also tells the page how old the last frame is
                if out:
                    self.wfile.write(out)
                    self.wfile.flush()
                    last_beat = time.time()
                time.sleep(1 / 30)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def log_message(self, *args):
        pass
