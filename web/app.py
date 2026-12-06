"""The web app: one server for both areas of the page.

  Game   play Simple Soccer in the browser: quick match, teams and players (with their rankings), tournaments, Become a Legend, match report (game/: the back end)
  Lab    the experiment pipeline of this machine: runs, live demo match, comparisons, docs (lab/dashboard.py: the data, web/lab_routes.py: its routes)

  python3 web/app.py [--port 8080]       then open http://<this machine>:8080  (#/game = Game, #/ = Lab)

Pages: web/index.html (shell), web/style.css, web/lab/*.js (the Lab, plain scripts), web/game.js + web/game/*.js (the Game, ES modules),
web/game.css, web/draw.js, web/sound.js (every sound, synthesised), web/music.js (the menu songs, synthesised).
Routes: everything of web/lab_routes.py (/api/overview, /api/v1/..., /api/live, ...), plus /api/game/... (web/backend/routes.py) and
/ws/match (a live match over a WebSocket, web/backend/session.py), and the phone controller (web/phones.py): /controller?room=R (the
page a phone opens: web/controller.html, .js, .css), /ws/pad?room=R (a phone) and /ws/pad-host?room=R (the host Game page). The game needs numpy (net teams); without it the Lab still works.
Unless --no-helpers, it also refines this machine's ratings in the background while the machine is idle (elo/, local/elo.db).
No login: use it on a trusted network only."""
import argparse
import json
import os
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import unquote

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lab", "home.py"))["to_main_checkout"](__file__)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):   # tiny matrix products: no BLAS thread pools
    os.environ.setdefault(_v, "1")

from web import lab_routes            # noqa: E402
from web import phones                 # noqa: E402
from web import ws                     # noqa: E402

_game = None


def game():
    """The game back end, imported on first use (it needs numpy; the Lab does not)."""
    global _game
    if _game is None:
        from web.backend import routes, session
        _game = (routes, session)
    return _game


class Handler(lab_routes.Handler):
    def _same_origin(self):
        origin, host = self.headers.get("Origin", ""), self.headers.get("Host", "")
        return not origin or origin.split("://")[-1] == host

    def do_GET(self):
        path = unquote(self.path.split("?")[0])
        if path == "/ws/match":
            return self.match()
        if path in ("/ws/pad", "/ws/pad-host"):
            return self.pad(path == "/ws/pad-host")
        if path == "/controller":
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "controller.html"), "rb") as f:   # its .js / .css: the static files
                return self.send(f.read(), "text/html; charset=utf-8")
        if path.startswith("/api/game/"):
            return self.game_api("GET", path, None)
        return super().do_GET()

    def do_POST(self):
        path = unquote(self.path.split("?")[0])
        if path.startswith("/api/game/"):
            if not self._same_origin():
                return self.send(json.dumps({"error": "not allowed"}).encode(), "application/json", 403)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4 << 20)) or b"{}")
            except ValueError:
                return self.send(json.dumps({"error": "bad JSON"}).encode(), "application/json", 400)
            return self.game_api("POST", path, body)
        return super().do_POST()

    def game_api(self, method, path, body):
        try:
            routes, _ = game()
        except ImportError as e:
            return self.send(json.dumps({"error": "the game needs numpy on the server: %s" % e}).encode(), "application/json", 503)
        try:
            from urllib.parse import parse_qsl
            query = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
            code, out = routes.handle(method, path, body, query, self.headers)
        except Exception as e:                                       # a bug: report it, keep serving
            code, out = 500, {"error": repr(e)}
        return self.send(json.dumps(out, separators=(",", ":")).encode(), "application/json", code)

    def match(self):
        """A live match: upgrade to a WebSocket and let web/backend/session.py play it (this request's thread owns the connection)."""
        if not self._same_origin():
            return self.send(b"not allowed", "text/plain", 403)
        try:
            _, session = game()
        except ImportError as e:
            return self.send(("the game needs numpy on the server: %s" % e).encode(), "text/plain", 503)
        sock = ws.accept(self)
        if sock is None:
            return self.send(b"WebSocket upgrade expected", "text/plain", 400)
        self.close_connection = True
        try:
            session.run(sock)
        except Exception as e:                                       # a bug in a match must not take the server down
            import traceback
            traceback.print_exc()
            sock.send({"k": "e", "error": repr(e)})
        finally:
            sock.close()


    def pad(self, is_host):
        """A phone controller (/ws/pad) or the host page of its room (/ws/pad-host), relayed by web/phones.py (this request's thread
        reads the connection; the relay may write to it from others)."""
        if not self._same_origin():
            return self.send(b"not allowed", "text/plain", 403)
        from urllib.parse import parse_qsl
        q = dict(parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
        room = q.get("room", "")
        if not phones.valid_room(room):
            return self.send(b"room expected (letters, digits, - and _, up to 32)", "text/plain", 400)
        sock = ws.accept(self)
        if sock is None:
            return self.send(b"WebSocket upgrade expected", "text/plain", 400)
        self.close_connection = True
        try:
            if is_host:
                phones.host(sock, room)
            else:
                phones.phone(sock, room, q.get("id"))
        except Exception:                                            # a bug in the relay must not take the server down
            import traceback
            traceback.print_exc()
        finally:
            sock.close()


def _refine():
    """The ratings keep refining in the background while the machine is idle (elo/api.py refine: niced workers, paused by a high load
    average or local/refine_off; one refiner per machine)."""
    try:
        from elo import api as elo_api
        elo_api.refine(log=lambda s: print("elo:", s, flush=True))
    except ImportError as e:                       # no numpy: the Lab still works, just without ratings
        print("elo: no background ratings (%s)" % e, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = the local network can open it; 127.0.0.1 = this machine only")
    ap.add_argument("--no-helpers", action="store_true", help="no health sampler, no live demo match and no background ratings from this server (tests)")
    a = ap.parse_args()
    threading.Thread(target=lab_routes.Live.listen, daemon=True).start()
    if not a.no_helpers:
        threading.Thread(target=lab_routes.health_sampler, daemon=True).start()
        threading.Thread(target=lab_routes.follow_live, daemon=True).start()
        threading.Thread(target=_refine, daemon=True).start()
    server = ThreadingHTTPServer((a.host, a.port), Handler)
    server.daemon_threads = True
    print("Simple Soccer web app on http://%s:%d  (Game: #/game, Lab: #/)" % ("localhost" if a.host == "0.0.0.0" else a.host, a.port), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
