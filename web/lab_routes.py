"""The Lab's HTTP side of the web app (web/app.py subclasses Handler and starts the helpers): the routes of the Lab's JSON API
(lab/dashboard.py builds every answer and lists the routes), the static pages, and what runs beside the server:
  health_sampler()    a health line every 10 s (lab/health_log.py) while no other sampler writes logs/health.log
There is NO login: use it on a trusted network only."""
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote

from lab import dashboard as d
from lab import lab  # lab/lab.py: the agent CLI; /api/v1 serves the same functions


def health_sampler():
    """Health line every 10 s while no other sampler (lab/health_log.py started by lab/run.sh) keeps logs/health.log fresh."""
    from lab import health_log
    try:
        health_log.sample(only_if_quiet=True)
    except Exception as e:                                       # never takes the server down
        print("health sampler stopped: %r" % e, flush=True)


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
            if path in ("/api/moments", "/api/moments/match"):
                from urllib.parse import parse_qsl
                from lab import moments
                q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                if path == "/api/moments":
                    size = int(q["size"]) if q.get("size", "").isdigit() else 0
                    return self.send(json.dumps(moments.overview(size)).encode(), "application/json")
                try:
                    return self.send(json.dumps(moments.match(q.get("file", "")), default=float).encode(), "application/json")
                except KeyError:
                    return self.send(json.dumps({"error": "unknown match"}).encode(), "application/json", 404)
            if path in ("/api/replays", "/api/replays/players", "/api/replays/match", "/api/replays/who"):
                return self.replays(path)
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
        """The only write, same-origin only (a page on another site cannot trigger it): the answers of a match on the Moments
        page (local/data.db match_labels, soccer/game/datadb.py)."""
        path = unquote(self.path.split("?")[0])
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin", "")
        if path == "/api/moments/match":
            if origin and origin.split("://")[-1] != host:
                return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)
            from lab import moments
            try:
                size = int(self.headers.get("Content-Length", 0))
                if size > 1 << 19:
                    raise ValueError("too large")
                out = moments.save(json.loads(self.rfile.read(size) or b"{}"))
                return self.send(json.dumps(out).encode(), "application/json", 409 if out.get("conflict") else 200)
            except (ValueError, TypeError, KeyError, AttributeError):
                return self.send(json.dumps({"error": "bad answers"}).encode(), "application/json", 400)
        return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)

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

    def replays(self, path):
        """The Replays page (lab/replays.py): who can be watched, a player's matches, one match played again, who plays in it."""
        from urllib.parse import parse_qsl
        from lab import replays
        q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
        try:
            if path == "/api/replays/players":
                body = json.dumps(replays.players()).encode()
            elif path == "/api/replays/match":
                body = replays.match(q.get("kind", "squad"), int(q.get("id", "")), q.get("player", ""))
            elif path == "/api/replays/who":
                body = json.dumps(replays.who([i for i in q.get("ids", "").split(",") if i][:10], int(q.get("size", 5)))).encode()
            else:
                body = json.dumps(replays.matches(q.get("player", ""), int(q.get("size", 5)), q.get("kind", "squad"),
                                                  q.get("result", "all"), int(q.get("page", 0)))).encode()
            return self.send(body, "application/json")
        except ValueError:
            return self.send(json.dumps({"error": "a number is expected"}).encode(), "application/json", 400)
        except replays.ReplayError as e:
            return self.send(json.dumps({"error": str(e)}).encode(), "application/json", 404)

    def log_message(self, *args):
        pass
