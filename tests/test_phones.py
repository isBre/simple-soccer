"""The phone controller's relay (web/phones.py), with fake WebSockets (no server):
  join       a phone of an open room gets {"k": "hi", "id"}, the host {"from": id, "k": "join"}; no host: {"k": "noroom"}
  input      every phone message reaches the host as {"from": id, ...}; "from" cannot be forged
  to         a host message {"to": id} reaches only that phone (without "to"), {"to": "*"} every phone, an unknown id none
  full       the 11th phone of a room is refused with {"k": "full"}; one leaving makes room again
  leave      a phone that closes is announced to the host ({"from": id, "k": "leave"}); it may come back with its old id
  rehost     a second host of a room takes it over: the first is closed, the phones stay and are announced to the new one
  cleanup    when the host closes, the room goes and its phones are closed

  python3 tests/test_phones.py"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from web import phones  # noqa: E402


class FakeWS:
    """poll / send / close like web/ws.py WebSocket: `inbox` is what the other side sent, `out` what was sent to it."""

    def __init__(self, name=""):
        self.name, self.inbox, self.out, self.closed = name, [], [], False
        self.cv = threading.Condition()

    def push(self, msg):                         # the other side sends
        with self.cv:
            self.inbox.append(msg)
            self.cv.notify_all()

    def hang_up(self):                           # the other side closes
        with self.cv:
            self.closed = True
            self.cv.notify_all()

    def poll(self, timeout):
        with self.cv:
            if not self.inbox and not self.closed:
                self.cv.wait(timeout)
            if self.closed and not self.inbox:
                return None
            msgs, self.inbox = self.inbox, []
            return msgs

    def send(self, obj):
        with self.cv:
            self.out.append(obj)
            self.cv.notify_all()

    def close(self):
        self.hang_up()


def wait(cond, what, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return
        time.sleep(0.005)
    raise AssertionError("timed out waiting for: " + what)


def start(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()
    return t


def open_phone(room, want=None):
    ws = FakeWS("phone")
    t = start(phones.phone, ws, room, want)
    wait(lambda: ws.out, "the phone's first message")
    return ws, t


def main():
    # no host: refused
    ws, t = open_phone("R1")
    assert ws.out == [{"k": "noroom"}], ws.out
    t.join(1)
    assert not t.is_alive()

    host = FakeWS("host")
    th = start(phones.host, host, "R1")
    wait(lambda: "R1" in phones.rooms(), "the room")

    # join
    a, ta = open_phone("R1")
    assert a.out[0]["k"] == "hi", a.out
    aid = a.out[0]["id"]
    wait(lambda: {"from": aid, "k": "join"} in host.out, "join at the host")
    b, tb = open_phone("R1")
    bid = b.out[0]["id"]
    assert bid != aid
    wait(lambda: {"from": bid, "k": "join"} in host.out, "second join")

    # input: forwarded with "from" (not forgeable)
    a.push({"k": "in", "s": [0.5, -0.25], "kick": 1})
    b.push({"k": "btn", "b": "switch", "from": aid})
    wait(lambda: {"from": aid, "k": "in", "s": [0.5, -0.25], "kick": 1} in host.out, "a's input")
    wait(lambda: {"from": bid, "k": "btn", "b": "switch"} in host.out, "b's button, with its own id")

    # to: one phone, every phone, nobody
    host.push({"to": aid, "k": "seat", "label": "P3", "color": "#ff0000", "side": "home", "what": "Any player"})
    host.push({"to": "*", "k": "mode", "m": "match"})
    host.push({"to": "nobody", "k": "buzz", "ms": 50})
    wait(lambda: {"k": "mode", "m": "match"} in a.out and {"k": "mode", "m": "match"} in b.out, "the broadcast")
    assert {"k": "seat", "label": "P3", "color": "#ff0000", "side": "home", "what": "Any player"} in a.out
    assert not any(m.get("k") == "seat" for m in b.out), b.out
    assert not any(m.get("k") == "buzz" for m in a.out + b.out)
    assert not any("to" in m for m in a.out + b.out)

    # full: 10 phones, the 11th refused
    more = [open_phone("R1") for _ in range(8)]
    assert all(p.out[0]["k"] == "hi" for p, _ in more)
    assert len(phones.rooms()["R1"]) == 10
    x, tx = open_phone("R1")
    assert x.out == [{"k": "full"}], x.out
    tx.join(1)
    assert not tx.is_alive()

    # leave, then come back with the same id
    a.hang_up()
    wait(lambda: {"from": aid, "k": "leave"} in host.out, "leave at the host")
    ta.join(1)
    assert aid not in phones.rooms()["R1"]
    y, ty = open_phone("R1", bid)                 # an id held by a connected phone is not handed out again
    assert y.out[0]["k"] == "hi" and y.out[0]["id"] not in (aid, bid), y.out
    y.hang_up()
    ty.join(1)
    a2, ta2 = open_phone("R1", aid)
    assert a2.out[0] == {"k": "hi", "id": aid}, a2.out

    # rehost: the first host is closed, the phones stay and are announced to the new host
    host2 = FakeWS("host2")
    th2 = start(phones.host, host2, "R1")
    wait(lambda: host.closed, "the old host closed")
    th.join(1)
    assert not th.is_alive()
    wait(lambda: {"from": bid, "k": "join"} in host2.out and {"from": aid, "k": "join"} in host2.out, "phones announced again")
    assert "R1" in phones.rooms() and len(phones.rooms()["R1"]) == 10
    b.push({"k": "btn", "b": "start"})
    wait(lambda: {"from": bid, "k": "btn", "b": "start"} in host2.out, "input reaches the new host")
    host2.push({"to": bid, "k": "buzz", "ms": 80})
    wait(lambda: {"k": "buzz", "ms": 80} in b.out, "the new host reaches a phone")

    # cleanup: the host closes, the room goes, its phones are closed and their threads end
    host2.hang_up()
    th2.join(2)
    assert not th2.is_alive()
    assert "R1" not in phones.rooms()
    everyone = [(a2, ta2), (b, tb)] + more
    wait(lambda: all(p.closed for p, _ in everyone), "every phone closed")
    for _, t in everyone:
        t.join(2)
        assert not t.is_alive()
    assert not any(m.get("k") == "leave" for m in host2.out)     # nobody left the game: the game left
    n, tn = open_phone("R1")
    assert n.out == [{"k": "noroom"}]

    assert phones.valid_room("ABC-12_x") and not phones.valid_room("") and not phones.valid_room("a b") and not phones.valid_room("x" * 33)
    print("test_phones: ok")


if __name__ == "__main__":
    main()
