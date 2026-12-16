"""Where this machine's own data lives. The repository holds code, docs, the game's data (data/) and a few starter nets
(models/, data/models/); everything made or recorded here stays in local/ (git-ignored, never pushed; lab/SETUP.md "What is
not in git"):

  local/elo.db              the ratings (elo/)
  local/lab.db              the experiment tracking database, an index of local/exp and logs/ (lab/labdb.py)
  local/data.db             the recordings index, the Moments labels, your Ranked and Puzzle history, The Climb (soccer/game/datadb.py)
  local/exp/                the Lab's experiments: queue, running, done, parked, failed, runs/<name>/status.json, results.jsonl,
                            elo_estimates.jsonl (+ estimate_matches.jsonl), audit.jsonl, hidden_runs.json, results.md, runner.log
  local/players/nets/       the players made from Lab runs (lab/players.py), their nets in local/models/
  local/players/numbers.json  the number on each player's card, by creation order, never reused (soccer/game/cardnumbers.py)
  local/recordings/         the user's recorded play (soccer/game/recorder.py)
  local/my_teams/           the teams built in the game          local/traces/   match traces (soccer/metrics)
  local/cache/web_warm.pkl  the web app's ratings caches, kept across its restart on new code (elo/stale.py save / load)

logs/ (training logs) and out_5v5/ (checkpoints) stay where they always were, also git-ignored.

$SOCCER_LOCAL moves the whole local/ folder (tests use a temporary one). A function that takes `root` (a repository, e.g. a
temporary one in a test) uses <root>/local, unless root is this repository."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the repository
LOGS = os.path.join(ROOT, "logs")
CKPT = os.path.join(ROOT, "out_5v5", "ckpt")
LOCAL_PREFIX = "local:"            # a model path under local/ ("local:models/x_run_best.json"), the rest are from the repository


def local_dir(root=None):
    """local/ of `root` (default: this repository, or $SOCCER_LOCAL)."""
    if root is None or os.path.normpath(root) == ROOT:
        return os.environ.get("SOCCER_LOCAL") or os.path.join(ROOT, "local")
    return os.path.join(root, "local")


def exp_dir(root=None):
    return os.path.join(local_dir(root), "exp")


def lab_db(root=None):
    return os.path.join(local_dir(root), "lab.db")


def data_db(root=None):
    return os.path.join(local_dir(root), "data.db")


def recordings_dir(root=None):
    """The user's recorded play: local/recordings, or $SOCCER_HUMAN_DIR (tests)."""
    return os.environ.get("SOCCER_HUMAN_DIR") or os.path.join(local_dir(root), "recordings")


def traces_dir(root=None):
    """Match traces (soccer/metrics, the Moments page): local/traces, or $SOCCER_TRACES."""
    return os.environ.get("SOCCER_TRACES") or os.path.join(local_dir(root), "traces")


def local_players_dir(root=None):
    return os.path.join(local_dir(root), "players", "nets")


def local_models_dir(root=None):
    return os.path.join(local_dir(root), "models")


def model_file(model, root=None):
    """The file of a player's `model` field: "local:<path>" under local/, "res://<path>" or a relative path from the repository,
    an absolute path as it is."""
    if not model:
        return ""
    if model.startswith(LOCAL_PREFIX):
        return os.path.join(local_dir(root), model[len(LOCAL_PREFIX):])
    if model.startswith("res://"):
        return os.path.join(root or ROOT, model[6:])
    return os.path.join(root or ROOT, model)


EXP = exp_dir()
