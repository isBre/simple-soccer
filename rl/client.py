"""A vector of RL environments (rl/env.py, on the Python match core) spread over several worker processes.
Interface: configure / step / terms / close."""
import multiprocessing as mp
import os
import sys
import time
import traceback

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _worker(conn, log_path):
    """One worker process: several environments stepped in lock-step ."""
    for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(v, "1")
    try:
        from rl.env import RLEnv
        envs = []
        while True:
            cmd, payload = conn.recv()
            if cmd == "C":
                n_envs, seed0 = int(payload.get("envs", 8)), int(payload.get("seed", 1))
                envs = []
                for i in range(n_envs):
                    e = RLEnv()
                    e.configure(dict(payload, seed=seed0 * 1000003 + i * 7919))
                    e.reset()
                    envs.append(e)
                conn.send({"envs": n_envs, "agents": envs[0].n_agents(), "obs_dim": envs[0].obs_dim(), "act_width": envs[0].act_width(),
                           "act_float": envs[0].act_spec().stick})
            elif cmd == "S":
                acts = payload
                obs, rew, rew2, free2, final = [], [], [], [], {}
                done, outc, trunc = (np.zeros(len(envs), np.uint8) for _ in range(3))
                for i, e in enumerate(envs):
                    fr = list(e.coop_free) if e.coop_split else None    # off the ball when this action was chosen
                    r, d, o, indiv = e.step(acts[i])
                    rew.append(np.asarray([r + x for x in indiv], np.float32))
                    if e.coop_split:                   # the team-play terms on their own (rl/selfplay.py --coop_adv), learners
                        cl = e.coop_last + [0.0] * (len(indiv) - len(e.coop_last))       # first, 0 for the self-play opponents
                        rew2.append(np.asarray(cl, np.float32))
                        fr = (fr or [1.0] * len(e.coop_last))[:len(e.coop_last)]
                        free2.append(np.asarray(fr + [0.0] * (len(indiv) - len(fr)), np.float32))
                    done[i], outc[i], trunc[i] = d, o, e.truncated
                    if d:
                        if e.truncated:                # the last state of a cut-off episode: the trainer values it (--bootstrap_end)
                            final[i] = np.asarray(e.observe(), np.float32)
                        e.reset()                      # a finished env starts its next episode at once
                    obs.append(np.asarray(e.observe(), np.float32))
                conn.send((np.stack(obs), np.stack(rew), done, outc, trunc, final, (np.stack(rew2), np.stack(free2)) if rew2 else None))
            elif cmd == "T":
                sums, steps, pick, drills = {}, 0, [0, 0], {}
                for e in envs:
                    for k, v in e.drill_stats.items():
                        drills[k] = drills.get(k, 0) + v
                    e.drill_stats = {}
                    for k, v in e.term_sums.items():
                        sums[k] = sums.get(k, 0.0) + v
                    steps += e.term_steps
                    e.term_sums, e.term_steps = {}, 0
                    pick[0] += e.pickup_n
                    pick[1] += e.pickup_pts
                    e.pickup_n = e.pickup_pts = 0
                conn.send({"terms": sums, "steps": steps, "pickup": pick, "drills": drills})
            elif cmd == "P":                           # a new pickup pool (the net's level moved): from the next episode on
                for e in envs:
                    e.set_pickup(payload)
                conn.send(True)
            elif cmd == "K":                           # the scaffold's share of seats (the hand-back): from the next episode on
                for e in envs:
                    e.set_scaffold(payload)
                conn.send(True)
            elif cmd == "G":                           # the goal fade: the scale of a goal scored, from now on
                for e in envs:
                    e.set_goal_for(payload)
                conn.send(True)
            elif cmd == "Q":
                return
    except (EOFError, KeyboardInterrupt):
        return
    except Exception:
        with open(log_path, "a") as f:
            traceback.print_exc(file=f)
        raise


class Worker:
    def __init__(self, log_path):
        ctx = mp.get_context("spawn")                  # the trainer has torch loaded: never fork it
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=_worker, args=(child, log_path), daemon=True)
        self.proc.start()

    def send(self, cmd, payload=None):
        self.conn.send((cmd, payload))

    def recv(self):
        if not self.conn.poll(3600):
            raise RuntimeError("worker gave no answer for an hour")
        return self.conn.recv()

    def close(self):
        try:
            self.send("Q")
        except Exception:
            pass
        self.proc.join(timeout=5)
        if self.proc.is_alive():
            self.proc.kill()


class VecEnv:
    """workers x envs_per_worker environments. Arrays are shaped [E_total, A, ...]."""

    def __init__(self, workers=14, envs_per_worker=8, log_path="logs/rl_workers.log"):
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        self.log_path = os.path.join(ROOT, log_path)
        self.workers = [Worker(self.log_path) for _ in range(workers)]
        self.epw = envs_per_worker
        self.E = workers * envs_per_worker
        self.A = self.D = None
        self.dtype = np.int8
        self.pickup = [0, 0]           # pickup matches finished and the learner side's points in them, since the last terms()
        self.drills = {}               # drill episodes and outcomes (rl/env.py drill_stats), since the last terms()
        self.rew2 = None               # the last step's team-play rewards [E, A] (rl/env.py coop_split), None when it is off
        self.free2 = None              # [E, A]: 1 where that step's action was chosen off the ball (rl/env.py coop_free)

    def configure(self, cfg, seed=1):
        for i, w in enumerate(self.workers):
            w.send("C", dict(cfg, envs=self.epw, seed=seed * 101 + i))
        for w in self.workers:
            info = w.recv()
        self.A, self.D, self.W = info["agents"], info["obs_dim"], info.get("act_width", 2)
        self.dtype = np.float32 if info.get("act_float") else np.int8      # a stick's x and y are floats
        return info

    def terms(self):
        """Reward terms accumulated since the last call (what the reward is made of): ({term: summed per-agent mean}, env steps)."""
        for w in self.workers:
            w.send("T")
        sums, steps = {}, 0
        for w in self.workers:
            d = w.recv()
            steps += d["steps"]
            self.pickup = [x + y for x, y in zip(self.pickup, d.get("pickup", (0, 0)))]
            for k, v in d.get("drills", {}).items():
                self.drills[k] = self.drills.get(k, 0) + v
            for k, v in d["terms"].items():
                sums[k] = sums.get(k, 0.0) + v
        return sums, steps

    def set_pickup(self, pool):
        """Sends a new pickup pool [(player id, weight)] to every environment (between rollouts: no step may be pending)."""
        for w in self.workers:
            w.send("P", pool)
        for w in self.workers:
            w.recv()

    def set_scaffold(self, p):
        """Sends the scaffold's share of learner seats (rl/env.py scaffold) to every environment (between rollouts)."""
        for w in self.workers:
            w.send("K", float(p))
        for w in self.workers:
            w.recv()

    def set_goal_for(self, w):
        """Sends the scale of a goal scored (rl/env.py w_goal_for, the goal fade) to every environment (between rollouts)."""
        for k in self.workers:
            k.send("G", float(w))
        for k in self.workers:
            k.recv()

    def take_drills(self):
        """Drill counts (rl/env.py drill_stats: <kind>_n episodes, _goal, _conceded, shot_stop, pass_team, _steps) collected by
        terms() since the last call; resets them."""
        out, self.drills = self.drills, {}
        return out

    def take_pickup(self):
        """(pickup matches, points) collected by terms() since the last call; resets them."""
        out, self.pickup = self.pickup, [0, 0]
        return out

    def step_async(self, actions):
        """Send the actions ([E, A, W]: move (an index, or a stick's x and y), kick and, with the call head, the call; int8, or
        float32 for a stick) to all workers; collect with step_wait()."""
        acts = np.ascontiguousarray(actions, dtype=self.dtype).reshape(self.E, self.A * self.W)
        for i, w in enumerate(self.workers):
            w.send("S", acts[i * self.epw:(i + 1) * self.epw])

    def step(self, actions):
        """actions [E, A, W] -> step_wait()"""
        self.step_async(actions)
        return self.step_wait()

    def step_wait(self):
        """-> obs [E,A,D], reward [E,A], done [E], outcome [E], truncated [E] (rl/env.py TRUNC_*), final {env index: obs [A,D]}
        (the last observation of each episode that was cut off, before the reset)."""
        parts = [w.recv() for w in self.workers]
        obs, rew, done, outc, trunc = (np.concatenate([p[k] for p in parts]) for k in range(5))
        e, a, d = self.E, self.A, self.D
        final = {w * self.epw + i: o.reshape(a, d) for w, p in enumerate(parts) for i, o in p[5].items()}
        self.rew2 = np.concatenate([p[6][0] for p in parts]).reshape(e, a) if parts[0][6] is not None else None
        self.free2 = np.concatenate([p[6][1] for p in parts]).reshape(e, a) if parts[0][6] is not None else None
        return obs.reshape(e, a, d), rew.reshape(e, a), done.astype(bool), outc, trunc, final

    def close(self):
        for w in self.workers:
            w.close()


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    env = VecEnv(workers=workers, envs_per_worker=8)
    print(env.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora,cobalt", "match_mode": True,
                         "duration": 90.0, "obs": "team"}))
    rng = np.random.default_rng(0)
    t0 = time.time()
    n = 200
    for _ in range(n):
        act = np.stack([rng.integers(0, 9, (env.E, env.A)), rng.integers(0, 2, (env.E, env.A))], -1)
        obs, rew, done, outc, trunc, final = env.step(act)
    dt = time.time() - t0
    print("obs", obs.shape, "steps/s (decisions, all envs): %.0f" % (n * env.E / dt), "ticks/s: %.0f" % (n * env.E * 2 / dt))
    env.close()
