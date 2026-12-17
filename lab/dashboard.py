"""The Lab's data: every answer of the experiment pipeline's JSON API (web/lab_routes.py serves it in web/app.py). The pages are web/lab/*.js.
Open http://<this machine>:8080/#/ from another computer; the Lab pages poll the API below every 10 s.
  /api/overview       this machine's state, the running experiment (progress, ETA), queue, every run with its latest evaluation, its Elo (lab/ladder.py)
                      and what it changes against its control; the imitation trainings (out_il/); machine health. Runs listed in
                      exp/hidden_runs.json carry "hidden" (the reason): the Runs table leaves them out unless "Show hidden" is ticked
  /api/run/<name>     one run: spec and settings, training curve, PPO health, reward terms, every evaluation, its player (how it plays, where it stands)
  /api/health         this machine's health log (temperature, thermal pressure, load, memory) of the last hours
  /api/replays/players   who can be watched on the Replays page (lab/replays.py)
  /api/replays?player=&size=&kind=squad|pickup&result=all|w|d|l&page=   a player's rated matches that can be played again, newest first
  /api/replays/match?kind=&id=&player=   one of them, played again from its seed: every frame in the Game's stream format
  /results.md         the tracker's table as text
  /api/v1/<command>   the agent interface (lab/lab.py, read-only): status, runs, run/<name>, evals, best, compare?a=&b=, ablation, events?since=,
                      queue, schema; query parameters = the CLI options (e.g. /api/v1/evals?run=minimal&kind=full). See AGENTS.md.
  /api/docs, /api/docs/<id>  the project's Markdown files (AGENTS.md, docs/*.md, exp/results.md, READMEs): the Docs page
  /api/dataset        the user's recorded play (local/recordings/, soccer/game/recorder.py; indexed in local/data.db) analysed for the Dataset page (il/analysis.py), plus
                      the nets' and the rule bots' behaviour numbers of the newest full evaluation as references
  /api/dataset/match/<id>  one recorded match, every decision, for the replay
  /api/moments        the Moments page (lab/moments.py): the match metrics' event kinds, the user's labels and the agreement per kind
  /api/moments/clip?kind=&mode=random|borderline&source=any|replay|human   one clip of an event to judge
  /api/moments/label  POST {clip, kind, verdict, in_default, note}: stores the user's judgement in local/data.db (labels)
  /api/ranking        the Elo ranking (lab/ladder.py ranking(): every team of every league, rating history, recent matches)
  /api/ranking/progress  how far the ratings are from settled per size and scale, and the time the rest takes at the latest pace (elo/progress.py)
Standard library only and no internet needed (the charts are drawn in the browser as SVG). It reads exp/ and logs/; the only
write is a label of the Moments page. The health sampler that runs beside the server is in web/lab_routes.py.
There is NO login: use it on a trusted network only.

  python3 web/app.py [--port 8080]
"""
import glob
import json
import os
import re
import time

from lab import lab  # lab/lab.py: the agent CLI; /api/v1 serves the same functions
from lab import tracker
from lab import ladder

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from soccer.paths import EXP, LOGS   # noqa: E402
STATIC = os.path.join(ROOT, "web")                 # the page shell, styles and scripts (Lab and Game)

def rj(path, default=None):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def ns(**kw):
    import argparse
    return argparse.Namespace(**kw)


def elo_table(size=5):
    """The ratings of one team size on this machine by entry id (lab/ladder.py rows_cached: elo/, at most once a minute).
    A run is rated at the size it trains (a curriculum stage); a run's best net is rated where its weights are (each machine
    rates what it has: the ratings are local, docs/ratings.md)."""
    try:
        return ladder.rows_cached(size)
    except Exception:                                  # no numpy, no database yet: the Runs page simply shows no Elo
        return {}


def elo_of(name, rows, st=None):
    """The rating of a run (lab/ladder.py run_entry: its player's Elo in pickups near its level and its squad's on the team
    scale, or its team's)."""
    try:
        r = ladder.run_entry(name, rows, st)
    except Exception:
        r = None
    if not r:
        return None
    out = {k: r.get(k) for k in ("id", "elo", "se", "lo", "hi", "rank", "games", "placed", "w", "d", "l", "gf", "ga", "agf", "aga", "agf_se", "aga_se", "stored",
                                    "grade", "grade_lo", "grade_hi", "grade_n", "squad_elo", "squad_se", "squad_lo", "squad_hi", "squad_games",
                                    "squad_placed", "squad_agf", "squad_aga", "position")}
    pid = r.get("via") or r.get("id")
    if pid and pid.startswith("player:"):
        out.update({"player": pid, "player_name": r.get("name")})
    return out


OPERATIONAL = ("ckpt_every", "fast_every", "elo_pairs", "fast_rules", "learn_threads", "envs_per_worker", "trainer_fg", "est_fg")   # how fast it trains, not what it learns


def settings(st, spec):
    """What a run trains with, flattened: {"start": ..., "<reward>": v, "<option>": v} (effective values: defaults included)."""
    rew, args = st.get("effective_rewards"), st.get("effective_args")
    if rew is None or args is None:                    # queued: as it would start now
        rew, args = tracker.effective(spec)
    rew = {**tracker.minimal_for(lab_time(st.get("started"))), **rew}   # older status files lack rewards added later
    args = {**tracker.defaults_for(lab_time(st.get("started"))), **args}
    out = {"start": ("start", spec.get("start"))}
    out.update({k: ("reward", v) for k, v in rew.items()})
    out.update({k: ("option", v) for k, v in args.items() if k not in OPERATIONAL})
    return out


def changes(st, spec):
    """What a run tests: [{k, v, was, kind}] against its control's settings, or against the defaults when it has no control.
    vs = the control's name, or None (then the run is judged against the net it starts from)."""
    mine = settings(st, spec)
    ctrl = spec.get("control")
    cst = tracker.run_status(ctrl) if ctrl else {}
    if ctrl and cst.get("spec"):
        ref = settings(cst, cst["spec"])
        skip = ()
    else:
        ctrl = None
        mn = tracker.minimal_for(lab_time(st.get("started")))
        ref = {**{k: ("reward", v) for k, v in mn.items()}, **{k: ("option", v) for k, v in tracker.defaults_for(lab_time(st.get("started"))).items()}}
        skip = ("start",)                              # the start net is the reference itself
    out = []
    for k, (kind, v) in mine.items():
        if k in skip or k == "updates":                # updates: the Update column
            continue
        was = ref.get(k, (kind, None))[1]
        if v != was and not (v in (0, None) and was in (0, None)):
            out.append({"k": k, "v": v, "was": was, "kind": kind})
    for k, (kind, was) in ref.items():                 # options the control set and this run leaves at the default
        if k not in mine and k not in skip and kind == "option" and k not in tracker.DEFAULTS:
            out.append({"k": k, "v": None, "was": was, "kind": kind})
    return out, ctrl


# the Setup tab: how a run was trained. Every option comes with the meaning the training script itself gives it (rl/selfplay_args.py)
FIXED_REWARDS = [("goals", "+10 for every goal scored, -10 for every goal conceded (the whole team; always on)"),
                 ("time", "-0.0005 per decision: a small push to get on with it (always on)")]
# every reward term (rl/env.py): flag -> (group, label, who gets it, when). who "pass": the passer / receiver with pass_individual 1,
# else the whole team. tests/test_lab.py checks that every w_* option of rl/selfplay_args.py is here
REWARD_GROUPS = ("Result", "Passing", "Cooperation", "Shooting", "Defence", "Positioning", "Discipline", "Shaping", "Other")
REWARD_INFO = {
    "goals": ("Result", "goals", "team", "per goal"),
    "time": ("Result", "time", "team", "every decision"),
    "w_win": ("Result", "win bonus", "team", "end of a won match"),
    "w_draw": ("Result", "draw bonus", "team", "end of a drawn match"),
    "w_pass_prog": ("Passing", "progressive pass", "pass", "per progressive pass"),
    "w_pass_fail": ("Passing", "failed pass", "pass", "per failed pass"),
    "w_pass_ok": ("Cooperation", "completed pass", "pass", "per completed pass (not progressive)"),
    "w_recv": ("Cooperation", "pass received", "player", "per pass received (only with pass_individual 1)"),
    "w_call_pass": ("Cooperation", "pass answering a call", "player", "per pass received after a truthful open / run call, passer and receiver (only with pass_individual 1)"),
    "w_key_pass": ("Cooperation", "key pass", "pass", "per key pass"),
    "w_xa": ("Cooperation", "expected assist", "pass", "per pass, by the xG of the shot it led to"),
    "w_xg": ("Shooting", "xG for", "player", "per shot, by its xG"),
    "w_xga": ("Defence", "xG against", "team", "per opponent shot, by its xG"),
    "w_tackle": ("Defence", "tackles", "player", "per tackle or interception"),
    "w_goalside": ("Defence", "goal-side", "player", "every decision"),
    "w_opp_half": ("Defence", "opp. in our half", "team", "every decision"),
    "w_compact": ("Defence", "compactness", "team", "every decision"),
    "w_open": ("Positioning", "open for a pass", "player", "every decision"),
    "w_space": ("Positioning", "spacing", "player", "every decision"),
    "w_space_off": ("Positioning", "crowding off the ball", "player", "every decision, while we do not have the ball"),
    "w_far": ("Positioning", "far from the ball", "player", "every decision"),
    "w_wall": ("Positioning", "at the wall", "player", "every decision"),
    "w_corner": ("Positioning", "ball in a corner", "player", "every decision the ball is in a corner (ours put it there, or anyone with corner_any 1), growing with its stay with corner_ramp"),
    "w_chase": ("Positioning", "the swarm: chasing a ball a teammate is nearer", "player", "every decision within the radius of the ball: - moving towards it, x the teammates closer to it (at most 3); the nearest never pays"),
    "w_cover": ("Defence", "one cover between the ball and our goal", "player", "every decision the opponents have the ball: one player other than the nearest, goal-side, or moving to the cover spot when nobody is"),
    "w_box": ("Positioning", "target in front of goal", "player", "every decision, while we have the ball wide in the final third"),
    "w_space_d": ("Positioning", "moving apart", "player", "every decision: the change in distance to the nearest teammate, capped at the spacing radius"),
    "w_space_act": ("Positioning", "steering away from a crowding teammate", "player", "every decision a teammate is within the spacing radius (not the player nearest the ball): - moving towards (a cost only)"),
    "w_goal": ("Result", "goal reward scale", "team", "each goal (10 for, -10 against) times this; 1 = normal"),
    "w_back": ("Positioning", "cover behind the attack", "player", "every decision, while we have the ball: the rearmost of our players other than the one nearest the ball, 150-500 px behind it"),
    "w_keeper": ("Positioning", "keeper strays", "player", "every decision"),
    "w_kick": ("Discipline", "kick discipline", "player", "every decision"),
    "w_jitter": ("Discipline", "twitching", "player", "per sharp change of direction"),
    "w_block": ("Defence", "shot stopped (drill)", "team", "shot drill: our touch stops the launched shot, no goal within 2 s"),
    "w_team_goal": ("Cooperation", "goal after a pass (drill)", "team", "pass drill: a goal after a completed pass (an assist), on top of the +10"),
    "w_goal_for": ("Result", "goal scored, scale", "team", "x the +10 of a goal of ours (the goal fade ends at goal_for_end)"),
    "w_goal_against": ("Result", "goal conceded, scale", "team", "x the -10 of a goal against"),
    "w_assist": ("Cooperation", "assist (real)", "player", "events live: per goal its pass led to"),
    "w_intercept": ("Defence", "interception kept (real)", "player", "events live: per ball won from an opponent and kept"),
    "w_save": ("Defence", "save (real)", "player", "events live: per shot into our mouth stopped, when no goal and no opponent on the ball follows"),
    "w_clear": ("Defence", "clearance (real)", "player", "events live: per clearance no opponent gets straight back"),
    "w_zone": ("Positioning", "outside its zone", "player", "every decision, per 200 px outside the learner's zone (at most 4 x)"),
    "w_follow": ("Positioning", "moves as the off-ball teacher", "player", "every decision, the players not nearest the ball: x the cosine between the move and the move_teacher rule player's"),
    "w_assist_goal": ("Cooperation", "goal after a pass", "team", "a goal of ours after a completed pass (the engine's assist), in matches, on top of the +10"),
    "shaping": ("Shaping", "ball shaping", "team", "every decision"),
}
# the options that tune one term (shown on its row) or a whole group (shown on the group's row): option -> label
TERM_PARAMS = {"w_space": {"space_radius": "radius px", "space_ball": "ball zone px (0 = only the carrier)", "space_always": "1 = also while defending (learner pairs), 2 = always, every teammate, 3 = the same with no exemption"}, "w_space_off": {"space_off_ball": "from the ball px"}, "w_box": {"box_wide": "ball out wide px", "box_reach": "reach px"}, "w_back": {"back_min": "behind the ball from px", "back_max": "to px"}, "w_far": {"far_radius": "radius px"}, "w_goalside": {"goalside_lane": "lane px"},
               "w_compact": {"compact_len": "length px", "compact_wid": "width px"}, "w_keeper": {"keeper_free": "free zone px"},
               "w_corner": {"corner_zone": "zone px", "corner_any": "1 = whoever put it there", "corner_ramp": "ramp s (0 = flat)", "corner_cap": "most x"},
               "w_chase": {"chase_radius": "radius px", "chase_free": "free nearest to the ball"}, "w_zone": {"zone": "which zone", "zone_r": "keeper zone px"}, "w_goal_for": {"goal_for_end": "at the end", "goal_fade_from": "fade from update", "goal_fade_to": "to update"}, "w_follow": {"move_teacher": "teacher player", "move_free": "free nearest (our ball, theirs)"}, "w_cover": {"cover_dist": "spot px from the ball", "cover_min": "min px from the ball", "goalside_lane": "goal-side lane px"},
               "w_xg": {"xg_cap": "cap / match"}, "w_tackle": {"def_cap": "cap / match"}}
GROUP_PARAMS = {"Passing": {"pass_individual": "credit to the passer"}, "Cooperation": {"coop_cap": "cap / match"}}
TRAINING_GROUPS = [("Run", ("start", "updates", "seed")),
                   ("PPO", ("lr", "rollout", "minibatch", "epochs", "gamma", "lam", "ent")),
                   ("Net", ("hidden",)),
                   ("Episodes and opponents", ("pitches", "random_start", "opp_n", "drill", "drill_mix", "drill_s", "workers_rule", "workers_self", "envs_per_worker", "opp_models", "pfsp",
                                               "snapshot_every", "resample_every")),
                   ("Teacher", ("teacher", "kl_coef", "kl_decay", "teacher2", "kl2_coef", "kl2_decay", "vf_warmup",
                                "move_teacher", "move_coef", "move_decay", "move_floor", "move_free", "move_sgd", "move_cap", "move_last", "move_anchor", "scaffold", "scaffold_hold", "scaffold_end", "scaffold_free", "coop_adv", "coop_gamma")),
                   ("Checks", ("fast_every", "elo_pairs", "est_size", "ckpt_every"))]


def obs_blocks(mod, obs, size, opp_mode, opp_n=-1):
    """The observation as a table: [{block, count, each, from, to, what, filled}] (filled: slots in use at this size, slots only;
    the opponents: none on an empty pitch, opp_n when it is 0..size-1)."""
    out, i = [], 0
    for block, count, each, what in (mod.obs_layout(obs) if hasattr(mod, "obs_layout") else mod.OBS_LAYOUT.get(obs, [])):
        row = {"block": block, "count": count, "each": each, "from": i, "to": i + count * each - 1, "what": what}
        if obs == "slots" and block in ("teammates", "opponents"):
            row["filled"] = min(size - 1, 4) if block == "teammates" else (0 if opp_mode == "none" else
                                                                          min(opp_n if 0 <= opp_n < size else size, 5))
        out.append(row)
        i += count * each
    return out


def action_heads(outputs, act=""):
    """The net's outputs as a table: [{outputs, head, choices, pick, off}]. act: its heads' name (soccer/ai/nets/heads.py)."""
    from soccer.ai.nets import CALL_OUT
    from soccer.ai.nets.heads import act_of
    from soccer.core.public import DIRS, INTENTS
    try:
        spec = act_of(outputs, act)
    except ValueError:
        spec = None
    if spec is not None and spec.stick:
        heads = [{"outputs": "0–1", "head": "Move (stick)", "choices": "any direction, any speed up to full (x forward, towards the opponent goal; y across)",
                  "pick": "the mean of a 2-D Normal (learned spread), sampled and kept inside the unit circle"},
                 {"outputs": "2", "head": "Kick", "choices": "on / off", "pick": "sigmoid of the logit, sampled"}]
        if spec.call:
            heads.append({"outputs": "3–%d" % (2 + len(INTENTS)), "head": "Call", "choices": " / ".join(INTENTS),
                          "pick": "softmax over the %d logits, sampled; the teammates see it" % len(INTENTS)})
        else:
            heads.append({"outputs": "–", "head": "Call", "choices": "none", "pick": "this net has no call head", "off": True})
        return heads
    n = len(DIRS)
    heads = [{"outputs": "0–%d" % (n - 1), "head": "Move", "choices": "stand still or one of %d directions (forward = towards the opponent goal)" % (n - 1),
              "pick": "softmax over the %d logits, sampled" % n},
             {"outputs": str(n), "head": "Kick", "choices": "on / off", "pick": "sigmoid of the logit, sampled"}]
    calls = spec.call if spec is not None else outputs >= CALL_OUT
    if calls:
        heads.append({"outputs": "%d–%d" % (n + 1, n + len(INTENTS)), "head": "Call", "choices": " / ".join(INTENTS),
                      "pick": "softmax over the %d logits, sampled; the teammates see it, no reward of its own: its meaning is learned" % len(INTENTS)})
    else:
        heads.append({"outputs": "–", "head": "Call", "choices": "none", "pick": "a net with %d outputs does not call" % outputs, "off": True})
    return heads


def training_setup(cfg, st, row):
    """{obs, actions, rewards, reward_groups, training}: the observation layout (blocks with their indices), the net's outputs,
    every reward weight (with the minimal set's value, its group, who gets it and when, and the options that tune it) and the
    training settings (with the Lab's default) of a run, from its config file (logs/<tag>_config.json) or, before that exists,
    its status."""
    mod = tracker.selfplay_args()
    acts = [a for a in mod.parser()._actions if a.option_strings and a.dest != "help"]
    helps, defaults = {a.dest: (a.help or "").replace("%%", "%") for a in acts}, {a.dest: a.default for a in acts}
    spec = st.get("spec") or {}
    top = {k: spec[k] for k in ("obs", "size", "opp_n") if k in spec}              # a curriculum stage's spec names them itself
    if "opp" in spec:
        top["opp_mode"] = spec["opp"]
    v = {**defaults, **{k: val for k, (_, val) in settings(st, spec).items()}, **top, **cfg}
    started = lab_time(st.get("started"))
    minimal = tracker.minimal_for(started)
    lab_default = {**defaults, **minimal, **tracker.defaults_for(started)}         # what a spec gets when it does not set it
    lab_default["start"] = None                                                    # a spec always names its start
    item = lambda k: {"k": k, "v": v.get(k), "default": lab_default.get(k), "help": helps.get(k, "")}
    param = lambda k, label: {"k": k, "label": label, "v": v.get(k), "minimal": minimal.get(k, defaults.get(k)), "help": helps.get(k, "")}
    individual = bool(v.get("pass_individual"))

    def reward(k, fixed=False, help_text=None):
        group, label, who, when = REWARD_INFO.get(k, ("Other", k.replace("w_", "").replace("_", " "), "", ""))
        r = {"k": k, "label": label, "group": group, "who": ("player" if individual else "team") if who == "pass" else who, "when": when,
             "help": help_text if help_text is not None else helps.get(k, ""),
             "params": [param(p, lb) for p, lb in TERM_PARAMS.get(k, {}).items() if p in helps]}
        if fixed:
            return {**r, "v": None, "fixed": True}
        return {**r, "v": v.get(k), "default": defaults.get(k), "minimal": minimal.get(k, defaults.get(k))}

    rewards = [reward(k, True, h) for k, h in FIXED_REWARDS] + [reward(k) for k in sorted(helps) if k.startswith("w_") or k == "shaping"]
    rewards.sort(key=lambda r: REWARD_GROUPS.index(r["group"]))                   # stable: the fixed terms first in Result
    net = [int(x) for x in str(row.get("net") or "").split("-") if x.isdigit()]
    by_inputs = {n: name for name, n in mod.OBS_DIMS.items()}
    obs = cfg.get("obs") or top.get("obs") or (by_inputs.get(net[0]) if net else None) or "team"
    act = cfg.get("act") or spec.get("act") or ""
    dim_of = getattr(mod, "obs_dim_of", lambda o: mod.OBS_DIMS.get(o))
    if not net and dim_of(obs):                        # from scratch, or the start file is gone: the net rl/selfplay.py builds
        from soccer.ai.nets.heads import ActSpec, parse_act
        hid = int(v.get("hidden") or 128)
        net = [dim_of(obs), hid, hid, (parse_act(act) if act else ActSpec("dirs9", obs == "slots")).n_out]   # the slots net calls
    outputs = net[-1] if net else 10
    size, opp_mode = int(v.get("size") or 5), v.get("opp_mode", "rules")
    from soccer.core.public import AI_PERIOD, INTENTS, TICK
    about = mod.obs_desc(obs) if hasattr(mod, "obs_desc") else mod.OBS_DESC.get(obs, "")
    return {"obs": {"name": obs, "inputs": net[0] if net else dim_of(obs), "about": about, "size": size,
                    "opp_mode": opp_mode, "hidden": net[1:-1], "blocks": obs_blocks(mod, obs, size, opp_mode, int(-1 if v.get("opp_n") is None else v["opp_n"])),
                    "scale": mod.OBS_SCALE},
            "actions": {"outputs": outputs, "moves": 2 if "stick" in act else 9, "kick": True,
                        "calls": list(INTENTS) if (outputs >= 15 or "call" in act) else [], "heads": action_heads(outputs, act),
                        "per_second": round(1.0 / (TICK * AI_PERIOD))},
            "rewards": rewards,
            "reward_groups": [{"name": g, "params": [param(p, lb) for p, lb in GROUP_PARAMS.get(g, {}).items() if p in helps]}
                              for g in REWARD_GROUPS if any(r["group"] == g for r in rewards)],
            "training": [{**item(k), "group": g} for g, keys in TRAINING_GROUPS for k in keys if k in v]}


def lab_time(started):
    """A status time (epoch seconds, or ISO text in older files) as epoch seconds."""
    return started if isinstance(started, (int, float)) else (time.mktime(time.strptime(started[:19], "%Y-%m-%dT%H:%M:%S")) if started else None)


def imitation_runs(elo):
    """The imitation trainings on the recorded play (il/train.py -> out_il/<name>.metrics.json), as rows of the Runs table."""
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "out_il", "*.metrics.json"))):
        m = rj(f, {})
        meta, pooled = m.get("meta") or {}, m.get("pooled") or {}
        name = meta.get("name") or os.path.basename(f)[:-13]
        model = "linear" if meta.get("model") == "linear" else "mlp %s" % meta.get("hidden", "")
        notes = "behaviour cloning on %d recorded matches (%s decisions)" % (len(meta.get("matches") or []), "{:,}".format(meta.get("rows") or 0))
        if pooled.get("move_acc") is not None:
            notes += " · held-out move accuracy %.0f%% (most common move %.0f%%)" % (100 * pooled["move_acc"], 100 * pooled.get("baseline_most_common_move", 0))
        ch = [{"k": "model", "v": model.strip(), "kind": "option"}, {"k": "lag", "v": meta.get("lag"), "kind": "option"}]
        if meta.get("hide_self_vel"):
            ch.append({"k": "hide_self_vel", "v": True, "kind": "option"})
        if meta.get("mirror") is False:
            ch.append({"k": "mirror", "v": False, "kind": "option"})
        out.append({"name": name, "type": "imitation", "state": "done", "notes": notes, "changes": ch, "vs": None, "start": None,
                    "update": meta.get("epochs"), "update_unit": "epochs", "finished": meta.get("trained"), "il": pooled or None,
                    "elo": elo_of(name, elo), "latest_full": None, "verdict": None})
    return out


def overview():
    """Everything the Now and Runs pages need, in one request (polled every 10 s)."""
    status = lab.cmd_status(None)
    runs = lab.cmd_runs(ns(state=None))
    elo = elo_table()
    hidden = (rj(os.path.join(EXP, "hidden_runs.json"), {}) or {}).get("runs", {})   # hidden in the Runs table, never deleted
    for r in runs:
        st = tracker.run_status(r["name"])
        if r["name"] in hidden:
            r["hidden"] = hidden[r["name"]]
        r["type"] = "rl"                               # RL Team 4 / 5 (the reference teams) were trained with RL too
        r["elo"] = elo_of(r["name"], elo if int(r.get("size") or 5) == 5 else elo_table(int(r["size"])), st)
        r["start_elo"] = start_elo(st, r["name"])
        if st.get("spec"):
            r["changes"], r["vs"] = changes(st, st["spec"])
    queue = lab.cmd_queue(ns(action="list"))
    for q in queue["queued"]:
        spec = next((rj(f) for f in lab.queue_files() if os.path.basename(f) == q["file"]), None) or {}
        q["changes"], q["vs"] = changes({}, spec)
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 86400))
    hl = lab.health(3)
    return {"status": status, "runs": runs, "imitation": imitation_runs(elo), "queue": queue, "events": lab.cmd_events(ns(since=since))[-40:][::-1],
            "health": lab.thin(hl, 120), "now": int(time.time())}


def runs_where(where_sql=""):
    """The Runs page's SQL filter and seed groups: {names (the runs matching the condition over run_view, every run without one),
    recipes {name: recipe hash}, error} from the tracking database (lab/labdb.py, synced first)."""
    import sqlite3
    from lab import labdb
    try:
        labdb.sync(checkpoints=False)
        names = labdb.run_names(where_sql or None)
        extra = labdb.run_extra(names)
        return {"names": names, "recipes": {n: x.get("recipe") for n, x in extra.items()}, "error": None}
    except (sqlite3.Error, ValueError, OSError) as e:
        return {"names": None, "recipes": {}, "error": str(e)}


def run_detail(run):
    rows, names = lab.all_runs()
    if run not in names:
        raise lab.LabError("unknown run %r" % run)
    st = tracker.run_status(run)
    tag = lab.tag_of(run, st)
    evals = []
    for r in rows:
        if r["run"] == run:
            e = lab.eval_row(r)
            e.update({"league_all": r["league"], "greedy_all": r.get("greedy", {}), "h2h_full": r.get("h2h", {})})
            evals.append(e)
    ref_name = (st.get("verdict") or {}).get("reference") or st.get("baseline_run")
    ref = [lab.eval_row(r) for r in rows if ref_name and r["run"] == ref_name]
    return {"run": run, "tag": tag, "row": lab.run_row(run, rows), "status": st, "config": rj(os.path.join(LOGS, tag + "_config.json"), {}),
            "training": lab.thin(lab.training(tag), 500), "ppo": lab.thin(lab.latest_segment(lab.jl(os.path.join(LOGS, tag + "_ppo.jsonl"))), 400),
            "terms": lab.thin(lab.latest_segment([{"upd": t["upd"], **t["terms"]} for t in lab.jl(os.path.join(LOGS, tag + "_terms.jsonl"))]), 300),
            "evals": evals, "reference": {"name": ref_name, "evals": ref}, "estimates": ladder.estimates(run=run, matches=True),
            "start_elo": start_elo(st, run),
            "minimal": tracker.MINIMAL, "defaults": tracker.DEFAULTS, "setup": training_setup(rj(os.path.join(LOGS, tag + "_config.json"), {}), st, lab.run_row(run, rows)),
            "play": run_play(run, (st.get("spec") or {}).get("size", 5))}


def run_play(run, size=5):
    """The run page's Player tab: how the run's player plays (elo/metrics.py card, with every player's values of the size for the
    density strips), the five strongest players of the size with enough traced matches, as marks, its ratings and its grade
    (elo/metrics.py grades: the average, the points per part, good and poor matches) and where it stands (elo/metrics.py heat:
    one heatmap from its pickups). None: no player yet."""
    try:
        from elo import api as elo_api, metrics, roster
        ros = roster.get()
        eid = ros.by_run.get(run)
        if not eid:
            return None
        size = size if size in ros.entries[eid].sizes() else metrics.main_size(ros, eid)
        c = metrics.card(size, eid, ros=ros, values=True)
        top = []
        if c:
            prof = metrics.profiles(size, ros=ros)["players"]
            for r in sorted((x for x in elo_api.table(size) if x["entry"] == "player" and x["placed"]), key=lambda x: -x["elo"]):
                q = prof.get(r["id"])
                if q and q["matches"] >= metrics.MIN_MATCHES and r["id"] != eid:
                    top.append({"id": r["id"], "name": r["name"], "run": r.get("run"), "elo": round(r["elo"]),
                                "v": {k: m.get("v") for k, m in q["m"].items()}})
                    if len(top) >= 5:
                        break
        try:                                                # its grade: how well it plays on average (the Elo judges)
            gr = metrics.grades(size, ros=ros)
            rat = elo_api.ratings(size, ros=ros).rat.get(eid) or {}
            rating = {"grade": {**(gr["players"].get(eid) or {}), "median": gr["median"], "min_matches": gr["min_matches"]},
                      "elo": rat.get("elo"), "lo": rat.get("lo"), "hi": rat.get("hi"), "placed": rat.get("placed"),
                      **elo_api.squad_keys(elo_api.squad_of(elo_api.ratings(size, ros=ros), eid))}
        except Exception as e:
            rating = {"error": "%s: %s" % (type(e).__name__, e)}
        try:
            heat = metrics.heat(size, eid, ros=ros)
        except Exception as e:
            heat = {"error": "%s: %s" % (type(e).__name__, e)}
        return {"player": eid, "game_id": eid.split(":", 1)[-1], "name": ros.entries[eid].name, "size": size, "card": c, "top": top,
                "rating": rating, "heat": heat}
    except Exception as e:                                  # no ratings database here, or an older one
        return {"error": "%s: %s" % (type(e).__name__, e)}


def play_table(size=5):
    """The Ranking page's Play view: every player's metrics per 90 s at one size (elo/metrics.py), keyed by entry id."""
    from elo import metrics
    p = metrics.profiles(size)
    return {"size": size, "version": p["version"], "min_matches": p["min_matches"], "metrics": p["metrics"],
            "ref": {k: {x: v[x] for x in ("med", "q1", "q3", "n")} for k, v in p["ref"].items()},
            "players": {i: {"matches": x["matches"], "v": {k: m.get("v") for k, m in x["m"].items()}} for i, x in p["players"].items()}}


def start_elo(st, run=None):
    """The Elo of the net a run started from: its ladder entry (models/<stem>.json, a run's best checkpoint), else the run's
    estimate at update 0 (the runner estimates the start net before training; "estimate": True). None if neither exists."""
    start = ((st.get("spec") or {}).get("start") or "")
    if not start:
        return None
    stem = os.path.basename(start).rsplit(".", 1)[0]
    r = elo_table().get("net:" + stem)
    if r and r.get("games"):
        return {"name": stem, **{k: r.get(k) for k in ("elo", "se", "lo", "hi", "agf", "aga", "games", "placed")}}
    e0 = next((e for e in ladder.estimates(run=run) if e.get("update") == 0), None) if run else None
    if e0:
        return {"name": stem, "elo": e0["elo"], "se": e0["se"], "lo": e0["lo"], "hi": e0["hi"], "agf": e0.get("gf"), "aga": e0.get("ga"),
                "games": e0["games"], "placed": False, "estimate": True}
    return None


def health_view(hours=12.0):
    hl = lab.health(hours)
    return {"rows": lab.thin(hl, 720), "reboots": lab.reboots(lab.health(72)), "hours": hours}


# The Docs page (web/lab/docs.js): group, file, short name, what it answers. The order here is the order on the page; "Archive" holds
# what is finished, replaced or removed, folded by default. A new document goes here too.
DOC_FILES = [
    ("What we know", "docs/experiment_log.md", "Where we stand", "The best players and recipes per size, and how noisy the numbers are. Read this first."),
    ("What we know", "docs/notebook/findings.md", "Findings", "What we learned, by topic, and how sure we are of each point."),
    ("What we know", "docs/rewards.md", "Reward terms", "Which rewards help, which are unsure and which hurt, with the evidence."),
    ("What we know", "docs/notebook/revisit.md", "Worth another look", "Old results whose conditions changed, and the run that tests each again."),
    ("What we know", "docs/notebook/decisions.md", "Your decisions", "The rules you set for the project: judging, data, rewards, training."),
    ("What we know", "docs/notebook/log/04_engine3.md", "Current log", "Every review and note since 5 December, newest first in its outline."),
    ("What we know", "exp/results.md", "Results table", "The raw numbers of every evaluation."),
    ("Run trainings", "docs/training_guide.md", "Training guide", "Start, follow and read a training yourself, step by step."),
    ("Run trainings", "rl/README.md", "Trainer and nets", "How the training code works: self-play, curricula, imitation, speed."),
    ("Run trainings", "lab/README.md", "The Lab's pipeline", "The queue, the runner and this dashboard, file by file."),
    ("Run trainings", "lab/SETUP.md", "Machine setup", "Install, start after a reboot, what is not in git, heat and Telegram."),
    ("Run trainings", "AGENTS.md", "Instructions for agents", "What an AI agent must read and follow here, with every lab command."),
    ("Players and ratings", "docs/ratings.md", "Ratings (Elo)", "How single, squad, team and your own Elo are measured."),
    ("Players and ratings", "docs/match_metrics.md", "Match metrics and grade", "Goals, xG, passes, saves, the grade, the position and the style tags, defined."),
    ("Players and ratings", "docs/public_view.md", "What a player may know", "The one view of the match every bot and net decides from."),
    ("Game and code", "README.md", "Project overview", "What the project is, how to start it and how to play."),
    ("Game and code", "docs/architecture.md", "Architecture", "How the code is laid out, the match rules, the tests and the speed."),
    ("Game and code", "docs/design.md", "Game look", "The design guide of the game's screens."),
    ("Game and code", "docs/lab_design.md", "Lab look", "The design guide of these Lab pages."),
    ("Game and code", "docs/video.md", "Learning video", "How the video is made, and how to record your voice for it."),
    ("Game and code", "models/README.md", "Starter nets", "The nets that come with the code."),
    ("Game and code", "data/human/README.md", "Your recorded play", "The recordings of your matches, used for imitation."),
    ("Archive", "docs/notebook/log/03_players_engine2.md", "Log 3: players, engine 2", "27 November to 4 December."),
    ("Archive", "docs/notebook/log/02_team_ladder.md", "Log 2: team ladder", "21 to 26 November."),
    ("Archive", "docs/notebook/log/01_league_points.md", "Log 1: league points", "14 to 21 November."),
    ("Archive", "docs/notebook/eras.md", "Eras and scales", "Which scale judged runs when, so which numbers can be compared."),
    ("Archive", "docs/experiment_pipeline.md", "Pipeline design", "The plan behind the queue and the runner."),
    ("Archive", "docs/imitation_plan.md", "Imitation plan", "The plan of 19 November for learning from your play."),
    ("Archive", "docs/match_metrics_data.md", "Metrics data", "The measurements behind the match metrics, 3 December."),
    ("Archive", "docs/elo_ranking.md", "Elo snapshot", "A one-off ranking of 19 November, on its own scale."),
    ("Archive", "docs/opus_5_5_high.md", "Opus 5.5 High", "How the removed team was built."),
]


def doc_list():
    """The Markdown files the Docs page shows (a fixed list: nothing else is ever served): [{id, path, title, name, about, group, size, updated}]."""
    out = []
    for group, rel, name, about in DOC_FILES:
        full = os.path.join(EXP, rel[4:]) if rel.startswith("exp/") else os.path.join(ROOT, rel)   # exp/ lives in local/exp now
        if not os.path.isfile(full):
            continue
        text = open(full, encoding="utf-8", errors="replace").read(4000)
        m = re.search(r"^#\s+(.+)$", text, re.M)
        out.append({"id": rel.replace("/", "__"), "path": rel, "file": full, "title": m.group(1).strip() if m else rel, "name": name, "about": about,
                    "group": group, "size": os.path.getsize(full), "updated": os.path.getmtime(full)})
    return out


def dataset_view():
    """The Dataset page: the analysis of local/recordings/ and, as references, the behaviour of the newest full evaluation (the net
    and the rule bots it played, same definitions)."""
    from il import analysis
    out = dict(analysis.summary())
    ref = None
    try:
        for line in open(os.path.join(EXP, "results.jsonl")):
            r = json.loads(line)
            if r.get("kind") == "full" and r.get("behaviour"):
                ref = r
    except (OSError, ValueError):
        pass
    out["reference"] = None if ref is None else {"run": ref.get("run"), "update": ref.get("update"), "net": ref.get("behaviour"),
                                                 "rules": ref.get("behaviour_rule")}
    return out
