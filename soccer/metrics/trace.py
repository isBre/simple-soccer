"""A match trace: what a spectator saw, tick by tick, the only input of the match metrics (soccer/metrics, docs/match_metrics.md).

  bodies   float32 (T, P + 1, 4)   every player (meta order: team 0 slots, then team 1 slots) and last the ball: x, y, vx, vy
                                   (world frame, px and px/tick, team 0 attacks right), after the tick
  tick     int32 (T,)              the match tick of each row (every tick for a replay; every 2nd for a human recording, with gaps)
  state    int8 (T,)               0 playing, 1 goal pause, 2 ended (soccer.core.public)
  kickoff  int8 (T,)               1 while a kickoff is pending
  score    int16 (T, 2)
  touches  int32 (N, 3)            tick, player index (meta order), kicked (0 body contact, 1 kick): every start of a contact and
                                   every kick that landed, raw (no merging; the analyzer merges)
  calls    int8 (T, P) or None     what each player calls to its teammates after the tick (its intent: index in public.INTENTS,
                                   0 = none); what its teammates hear, the only talk there is. None: not recorded (a human
                                   recording, a trace made before calls were recorded)
  meta     players [{uid, team, slot, id, name, kind}], pitch {half_w, half_h, goal_half, ...}, source ("replay" | "recording"),
           exact (touches seen by the engine: True; inferred from positions: False), goals [{tick, team}], scores, plus where it
           came from (seed, Elo row, file)

A Tracer records a match while it is played (exact touches, no change to the engine: it reads every player's `in_contact` and
`kick_used`, the engine's own contact and kick flags, before and after each step). `from_recording` turns a human recording
(soccer/game/recorder.py, 30 rows/s) into a trace with touches inferred from the positions.

Stored as compressed npz, positions in 0.1 px and velocities in 0.01 px/tick (int16): ~0.2 MB per 90 s match."""
import json
import os

import numpy as np

from ..core.public import BALL_DAMPING, ENDED, GOAL, INTENTS, KICK_RANGE, KICK_STRENGTH, PLAYER_DAMPING, PLAYING

BALL_R = 10.0
PLAYER_R = 15.0
CONTACT = BALL_R + PLAYER_R + 0.6        # centres closer than this: a touch (soccer/core/match.py, the contact check after physics)
POS_Q, VEL_Q = 10.0, 100.0               # storage scales (int16)
CALL_INDEX = {c: i for i, c in enumerate(INTENTS)}


class Trace:
    def __init__(self, bodies, tick, state, kickoff, score, touches, meta, calls=None):
        self.bodies = np.asarray(bodies, np.float32)
        self.tick = np.asarray(tick, np.int32)
        self.state = np.asarray(state, np.int8)
        self.kickoff = np.asarray(kickoff, np.int8)
        self.score = np.asarray(score, np.int16).reshape(-1, 2)
        self.touches = np.asarray(touches, np.int32).reshape(-1, 3)
        self.meta = meta
        self.calls = None if calls is None else np.asarray(calls, np.int8).reshape(len(self.tick), -1)
        self._row = None

    # ------------------------------------------------------------ access

    @property
    def n_players(self):
        return len(self.meta["players"])

    @property
    def team(self):
        return np.array([p["team"] for p in self.meta["players"]], np.int8)

    def row_of(self, tick):
        """The row index of a tick (the last row at or before it)."""
        if self._row is None:
            self._row = {int(t): i for i, t in enumerate(self.tick)}
        i = self._row.get(int(tick))
        if i is None:
            i = max(int(np.searchsorted(self.tick, tick, side="right")) - 1, 0)
        return i

    def after(self, tick):
        """(P + 1, 4) every body just after what happened at a tick: its row, or where there is none (a recording keeps every 2nd
        tick) the next one, rolled back to the tick. The row before it would still have the ball as it was before a kick."""
        i = self.row_of(tick)
        if self.tick[i] >= tick or i + 1 >= len(self.tick):
            return self.bodies[i]
        gap = int(self.tick[i + 1]) - int(tick)
        if gap > 3:                                          # a cut (a goal, the end): nothing to roll back
            return self.bodies[i]
        b = self.bodies[i + 1].astype(np.float64)            # a step: pos += vel, vel *= damping
        for _ in range(gap):
            b[:, 2:] /= np.array([PLAYER_DAMPING] * (len(b) - 1) + [BALL_DAMPING])[:, None]
            b[:, :2] -= b[:, 2:]
        return b.astype(np.float32)

    def ball(self, i):
        return self.bodies[i, -1]

    def pos(self, i):
        """(P, 2) player positions at row i."""
        return self.bodies[i, :-1, :2]

    # ------------------------------------------------------------ files

    def save(self, path):
        b = self.bodies
        q = np.empty(b.shape, np.int16)
        q[..., :2] = np.clip(np.round(b[..., :2] * POS_Q), -32767, 32767)
        q[..., 2:] = np.clip(np.round(b[..., 2:] * VEL_Q), -32767, 32767)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            extra = {} if self.calls is None else {"calls": self.calls}
            np.savez_compressed(f, bodies=q, tick=self.tick, state=self.state, kickoff=self.kickoff, score=self.score,
                                touches=self.touches, meta=np.array(json.dumps(self.meta, default=str)), **extra)
        os.replace(tmp, path)
        return path

    @staticmethod
    def load(path):
        with np.load(path, allow_pickle=False) as z:
            q = z["bodies"].astype(np.float32)
            q[..., :2] /= POS_Q
            q[..., 2:] /= VEL_Q
            return Trace(q, z["tick"], z["state"], z["kickoff"], z["score"], z["touches"], json.loads(str(z["meta"])),
                         z["calls"] if "calls" in z.files else None)


def pitch_meta(pd):
    return {"id": pd.id, "half_w": pd.half_w, "half_h": pd.half_h, "goal_half": pd.goal_half, "net_depth": pd.net_depth,
            "post_r": pd.post_r, "box_depth": getattr(pd, "box_depth", 165), "box_half": getattr(pd, "box_half", 190),
            "out_x": pd.out_x, "out_y": pd.out_y}


class Tracer:
    """Records a match: call `step()` instead of `m.step()` (or `after(m, state_before)` around your own step).

        tr = Tracer(m, source={"seed": 1})
        while m.state != ENDED:
            tr.step()
        trace = tr.finish()"""

    def __init__(self, m, **extra):
        self.m = m
        self.players = [p for t in (0, 1) for p in m.team_lists[t]]
        self.rows, self.ticks, self.states, self.kickoffs, self.scores, self.touches = [], [], [], [], [], []
        self.calls = []
        self.goals = []
        self.contact = [p.in_contact for p in self.players]
        self.kicked = [p.kick_used for p in self.players]
        self.extra = extra

    def step(self):
        st = self.m.state
        self.m.step()
        self.after(st)

    def after(self, state_before):
        m = self.m
        if state_before == PLAYING:            # the engine ignores touches during the goal pause (Match._register_touch)
            for k, p in enumerate(self.players):
                if p.kick_used and not self.kicked[k]:
                    self.touches.append((m.tick, k, 1))
                if p.in_contact and not self.contact[k]:
                    self.touches.append((m.tick, k, 0))
        for k, p in enumerate(self.players):
            self.contact[k] = p.in_contact
            self.kicked[k] = p.kick_used
        if state_before == PLAYING and m.state == GOAL:
            self.goals.append({"tick": m.tick, "team": m.goal_team})
        row = []
        for p in self.players:
            row.append((p.pos.real, p.pos.imag, p.vel.real, p.vel.imag))
        b = m.ball
        row.append((b.pos.real, b.pos.imag, b.vel.real, b.vel.imag))
        self.rows.append(row)
        self.calls.append([CALL_INDEX.get(p.intent, 0) for p in self.players])
        self.ticks.append(m.tick)
        self.states.append(m.state)
        self.kickoffs.append(1 if m.kickoff_active else 0)
        self.scores.append((m.scores[0], m.scores[1]))

    def finish(self):
        m = self.m
        players = []
        for p in self.players:
            lab = p.label
            players.append({"uid": p.uid, "team": p.team, "slot": p.slot, "id": getattr(lab, "id", ""),
                            "name": getattr(lab, "name", ""), "kind": getattr(lab, "kind", "")})
        meta = {"version": 1, "source": "replay", "exact": True, "rate": 1, "players": players, "pitch": pitch_meta(m.pitch),
                "team_ids": list(m.setup.team_ids), "goals": self.goals, "scores": list(m.scores), "ticks": m.tick,
                "ended": m.state == ENDED}
        meta.update(self.extra)
        return Trace(np.asarray(self.rows, np.float32).reshape(len(self.rows), len(players) + 1, 4), self.ticks, self.states,
                     self.kickoffs, self.scores, self.touches, meta, np.asarray(self.calls, np.int8).reshape(len(self.rows), len(players)))


# ------------------------------------------------------------ human recordings (no touch events: inferred)

def infer_touches(bodies, tick, team=None, state=None):
    """Touches from positions alone (rows `bodies` (T, P+1, 4) at the ticks `tick`, possibly every 2nd tick with gaps):
      contact  a player's centre comes within CONTACT of the ball's (it was not in the previous row)
      kick     the ball's velocity changed by about a kick (KICK_STRENGTH along player -> ball: within 1 px/tick of it, or at least
               4 px/tick along that line and under 2 across it), the player within kick reach; the best fitting player
    Measured on replays subsampled to 30 Hz (tests/test_metrics.py, tools/metrics_explore.py): ~94% of the inferred kicks are
    real; ~86% of the kicks that send the ball off at 5 px/tick or more are found, far fewer of the slow dribble kicks (the
    ball is already being pushed: the change is not a clean kick)."""
    out = []
    T, n = bodies.shape[0], bodies.shape[1] - 1
    P = bodies[:, :n, :2].astype(np.float64)
    B = bodies[:, n, :2].astype(np.float64)
    V = bodies[:, n, 2:].astype(np.float64)
    d = np.hypot(P[:, :, 0] - B[:, None, 0], P[:, :, 1] - B[:, None, 1])
    near = d < CONTACT + 0.5
    for i in range(1, T):
        if state is not None and state[i - 1] != PLAYING:
            continue
        gap = int(tick[i] - tick[i - 1])
        if gap <= 0 or gap > 4:
            continue                                         # a cut in the recording (goal, pause): no comparison possible
        dv = V[i] - V[i - 1] * (BALL_DAMPING ** gap)          # the change no damping explains
        kicked = -1
        if np.hypot(*dv) > 3.0:
            best = None
            reach = PLAYER_R + BALL_R + KICK_RANGE + 2.6 * gap
            for k in range(n):
                if min(d[i - 1, k], d[i, k]) > reach:
                    continue
                nrm = B[i - 1] - P[i - 1, k]
                ln = np.hypot(*nrm)
                if ln < 1e-6:
                    continue
                nrm = nrm / ln
                along = float(dv @ nrm)
                perp = abs(float(dv[0] * nrm[1] - dv[1] * nrm[0]))
                res = float(np.hypot(*(dv - KICK_STRENGTH * nrm)))
                if res < 1.0 or (4.0 < along < 6.5 and perp < 2.0):
                    if best is None or res < best[0]:
                        best = (res, k)
            if best is not None:
                kicked = best[1]
                out.append((int(tick[i]), kicked, 1))
        for k in range(n):
            if near[i, k] and not near[i - 1, k] and k != kicked:
                out.append((int(tick[i]), k, 0))
    return np.asarray(out, np.int32).reshape(-1, 3)


def from_recording(path):
    """A human recording (local/recordings/*.npz) as a trace: the stored touches (recorder version 3, meta.exact True), else touches
    inferred from the positions (meta.exact False)."""
    with np.load(path, allow_pickle=False) as z:
        d = {k: z[k] for k in z.files}
    m = json.loads(str(d["meta"]))
    n = len(m["players"])
    st = d["state"].astype(np.float32)
    bodies = st[:, :4 * n + 4].reshape(len(st), n + 1, 4)
    tick = d["tick"].astype(np.int32)
    score = d["score"].astype(np.int16)
    state = np.zeros(len(tick), np.int8)                     # rows are only taken in play
    # a score change between two rows: a goal (its exact tick is unknown: the first row after it is the next kickoff)
    goals = []
    for i in range(1, len(tick)):
        for t in (0, 1):
            if score[i, t] > score[i - 1, t]:
                goals.append({"tick": int(tick[i - 1]) + 1, "team": t, "approx": True})
    res = m.get("result") or {}
    if res and res.get("scores") and len(score) and list(res["scores"]) != [int(score[-1, 0]), int(score[-1, 1])]:
        for t in (0, 1):
            if res["scores"][t] > score[-1, t]:
                goals.append({"tick": int(tick[-1]) + 1, "team": t, "approx": True})
    exact = "touches" in d                                    # recorder version 3: the engine's own touches of every tick
    touches = d["touches"].astype(np.int32).reshape(-1, 3) if exact else infer_touches(bodies, tick, state=state)
    players = [{"uid": p["uid"], "team": p["team"], "slot": p["slot"], "id": p.get("player", ""), "name": p.get("name", ""),
                "kind": ""} for p in m["players"]]
    final = [int(score[-1, 0]), int(score[-1, 1])] if len(score) else [0, 0]
    meta = {"version": 1, "source": "recording", "exact": exact, "rate": int(m.get("decision_ticks", 2)), "players": players,
            "pitch": m["pitch"], "team_ids": [t["id"] for t in m["teams"]], "goals": goals,
            "scores": list(res.get("scores") or final),
            "ticks": int(tick[-1]) if len(tick) else 0, "file": os.path.basename(path), "human_team": m.get("human_team"),
            "ctrl": d["ctrl"].astype(int).tolist(), "complete": m.get("complete")}
    calls = d["calls"].astype(np.int8).reshape(len(tick), n) if "calls" in d else None    # recorder version 2 on
    return Trace(bodies, tick, state, d["kickoff"], score, touches, meta, calls)
