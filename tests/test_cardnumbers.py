"""The card numbers (soccer/game/cardnumbers.py), on a temporary repository root:
  order     the first numbering follows the day a player was made, then its id; a player without a date comes last
  stable    a second run changes nothing and does not write the file
  new       a new player gets the next number, also when its date is older than the others'
  deleted   the number of a player that is gone is kept for it and never given to another
  together  processes that number the same players at the same time agree, with every number given once
  damaged   a file that cannot be read raises instead of renumbering every card

  python3 tests/test_cardnumbers.py"""
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from soccer.game import cardnumbers


def check(name, ok, detail=""):
    print("%-10s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def player(pid, made=None):
    return SimpleNamespace(id=pid, origin={"made": made} if made else {})


def number_many(root):
    return cardnumbers.numbers([player("p%03d" % i, "2026-12-01") for i in range(200)], root)


def main():
    tmp, ok = tempfile.mkdtemp(prefix="cards_"), True
    try:
        root = os.path.join(tmp, "a")
        ps = [player("zoe", "2026-11-27"), player("bo", "2026-11-28"), player("ada", "2026-11-28"), player("none")]
        n = cardnumbers.numbers(ps, root)
        ok &= check("order", n == {"zoe": 1, "ada": 2, "bo": 3, "none": 4}, str(n))
        f = cardnumbers.numbers_file(root)
        before = os.stat(f).st_mtime_ns
        ok &= check("stable", cardnumbers.numbers(reversed(ps), root) == n and os.stat(f).st_mtime_ns == before)
        n2 = cardnumbers.numbers(ps + [player("old", "2020-01-01")], root)
        ok &= check("new", n2 == {**n, "old": 5}, "old -> %d" % n2["old"])
        n3 = cardnumbers.numbers([p for p in ps if p.id != "none"] + [player("late", "2026-12-20")], root)
        ok &= check("deleted", n3["late"] == 6 and n3["none"] == 4 and n3["old"] == 5, "late -> %d" % n3["late"])
        root = os.path.join(tmp, "b")
        with ProcessPoolExecutor(4) as ex:
            rs = list(ex.map(number_many, [root] * 8))
        ok &= check("together", all(r == rs[0] for r in rs) and sorted(rs[0].values()) == list(range(1, 201)))
        with open(f, "w") as h:
            h.write("{")
        try:
            cardnumbers.numbers(ps, os.path.join(tmp, "a"))
            ok &= check("damaged", False, "it numbered the players again")
        except ValueError:
            ok &= check("damaged", True)
    finally:
        shutil.rmtree(tmp)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
