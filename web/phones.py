"""Phones as gamepads: a relay between the host Game page and up to 10 phones on the same network (web/controller.html).

The host page (the quick match's kick-off screen or The Climb, web/game/phone.js) opens /ws/pad-host?room=R; a phone that scanned its QR opens
/controller?room=R, which connects to /ws/pad?room=R. Nothing here knows the match: the host page turns what the phones send into
its own match input (/ws/match, web/backend/session.py), the phone never talks to the match directly. Rooms live in memory only.

  phone -> host   every phone message, forwarded as {"from": id, ...msg}
                  {"k": "in", "s": [x, y] | null, "kick": 0 | 1}       the stick (null: let go) and the kick button
                  {"k": "btn", "b": "left|right|up|down|start|pause|ball|open|run|cover|switch"}
                  and from the relay itself: {"from": id, "k": "join"} / {"from": id, "k": "leave"}
  host -> phone   {"to": id | "*", ...msg}, forwarded without "to" to that phone ("*": every phone)
                  {"k": "seat", "name": "Phone 1", "label": "P3" | "–", "color": "#hex", "side": "home|away|watching",
                   "what": "Any player", "go": "Choose", "mode": "idle|pick|lobby|match|paused"}: the phone's whole state, re-sent when it changes
                  {"k": "buzz", "ms": n}  (usually "to": "*")
  relay -> phone  {"k": "hi", "id": id} once joined; {"k": "full"} (10 phones already) or {"k": "noroom"} (no host page open), then closed

A phone that reconnects may ask for its old id (/ws/pad?room=R&id=p3): it gets it back when no connected phone holds it, so the host
can give it its seat again. A second host of a room replaces the first (the page reloaded): the phones stay and are announced to it again.
Each connection is served by its own request thread (web/app.py): the host's thread reads the host, each phone's thread reads its
phone, and any thread writes to any connection (web/ws.py sends under a lock)."""
import re
import threading

MAX_PHONES = 10
ROOM_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
ID_RE = re.compile(r"^p([0-9]{1,4})$")

_lock = threading.Lock()
_rooms = {}            # code -> {"host": ws, "phones": {id: ws}, "n": the last number given}


def valid_room(room):
    return bool(room) and bool(ROOM_RE.match(room))


def rooms():
    """{code: [phone ids]}: what is open now (tests, debugging)."""
    with _lock:
        return {k: sorted(r["phones"]) for k, r in _rooms.items()}


def _send_all(targets, msg):
    for w in targets:
        w.send(msg)


def host(ws, room):
    """Serves the host page of `room` until it closes (or another host takes the room); then the room goes and its phones are closed."""
    with _lock:
        r = _rooms.get(room)
        old = r["host"] if r else None
        if r:
            r["host"] = ws
        else:
            r = _rooms[room] = {"host": ws, "phones": {}, "n": 0}
        carried = sorted(r["phones"])
    if old is not None:
        old.close()
    for pid in carried:
        ws.send({"from": pid, "k": "join"})
    try:
        while r["host"] is ws:
            msgs = ws.poll(0.05)
            if msgs is None:
                break
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                m = dict(m)
                to = m.pop("to", None)
                with _lock:
                    if to == "*":
                        targets = list(r["phones"].values())
                    else:
                        targets = [r["phones"][to]] if isinstance(to, str) and to in r["phones"] else []
                _send_all(targets, m)
    finally:
        with _lock:
            mine = r["host"] is ws and _rooms.get(room) is r
            if mine:
                del _rooms[room]
            phones = list(r["phones"].values()) if mine else []
        for w in phones:
            w.close()


def phone(ws, room, want=None):
    """Serves one phone of `room` until it closes; refuses it ({"k": "full"} / {"k": "noroom"}) and returns at once when it cannot join."""
    with _lock:
        r = _rooms.get(room)
        if r is None:
            refuse = "noroom"
        elif len(r["phones"]) >= MAX_PHONES:
            refuse = "full"
        else:
            refuse = None
            m = ID_RE.match(want or "")
            if m and want not in r["phones"]:
                pid = want
                r["n"] = max(r["n"], int(m.group(1)))
            else:
                r["n"] += 1
                pid = "p%d" % r["n"]
                while pid in r["phones"]:
                    r["n"] += 1
                    pid = "p%d" % r["n"]
            r["phones"][pid] = ws
            host_ws = r["host"]
    if refuse:
        ws.send({"k": refuse})
        return
    ws.send({"k": "hi", "id": pid})
    host_ws.send({"from": pid, "k": "join"})
    try:
        while True:
            msgs = ws.poll(0.25)
            if msgs is None:
                break
            with _lock:
                if _rooms.get(room) is not r or r["phones"].get(pid) is not ws:     # the room went (its host closed)
                    break
                host_ws = r["host"]
            for m in msgs:
                if isinstance(m, dict):
                    out = dict(m)
                    out["from"] = pid
                    host_ws.send(out)
    finally:
        with _lock:
            gone = r["phones"].get(pid) is ws
            if gone:
                del r["phones"][pid]
            host_ws = r["host"] if gone and _rooms.get(room) is r else None
        if host_ws is not None:
            host_ws.send({"from": pid, "k": "leave"})
