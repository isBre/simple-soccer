"""The lab has one home: the main checkout. Its state is plain files next to the code (exp/, logs/, out_5v5/, local/elo.db), so a
runner or a dashboard started in a git worktree would see only that worktree's copies: two runners, two rating databases, a dashboard
that misses the training. Every lab entry point (lab/run.sh, lab/exp_runner.py, lab/lab.py, lab/health_log.py, lab/thermal_guard.py,
web/app.py, python3 -m elo) calls to_main_checkout() first: started in a worktree, it runs the same command in the main checkout
instead (with that checkout's .venv), so whatever folder, session or port, there is one stream of runs, ratings and checkpoints.

  SOCCER_LAB_HERE=1 python3 web/app.py --port 8090   run in this worktree after all (a preview of changed code, on its own data)
  python3 lab/home.py --main                         prints the main checkout (lab/run.sh uses it)

Standard library only, loaded by path (runpy) before anything of the project is imported. Only a registered worktree is redirected:
a plain copy of the repository (a test fixture) is left alone, and so is the main checkout itself."""
import os
import sys


def repo_of(path):
    """The checkout a file belongs to (the folder above lab/, web/ or elo/)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(path)))


def main_checkout(repo):
    """The main checkout of the repository `repo` is a worktree of; `repo` itself when it is the main checkout, a copy or no git."""
    dotgit = os.path.join(repo, ".git")
    if not os.path.isfile(dotgit):                       # a directory: the main checkout; missing: no git
        return repo
    try:
        with open(dotgit) as f:
            line = f.read().strip()
        if not line.startswith("gitdir:"):
            return repo
        gitdir = os.path.normpath(os.path.join(repo, line[len("gitdir:"):].strip()))
        with open(os.path.join(gitdir, "gitdir")) as f:  # the worktree git knows: a copied folder points elsewhere
            if os.path.realpath(f.read().strip()) != os.path.realpath(dotgit):
                return repo
        common = gitdir
        if os.path.isfile(os.path.join(gitdir, "commondir")):
            with open(os.path.join(gitdir, "commondir")) as f:
                common = os.path.normpath(os.path.join(gitdir, f.read().strip()))
    except OSError:
        return repo
    main = os.path.dirname(common)
    return main if os.path.isfile(os.path.join(main, "lab", "run.sh")) else repo


def _absolute(args):
    """Relative paths of existing files (a spec for `queue add`) still mean the same file after the move to the main checkout."""
    return [os.path.abspath(a) if not a.startswith("-") and not os.path.isabs(a) and os.path.exists(a) else a for a in args]


def to_main_checkout(script, module=None):
    """Started in a worktree: replace this process by the same command in the main checkout. `script` is the caller's __file__;
    `module` ("elo") when it runs as python3 -m <module>. Returns only when this already is the right place."""
    if os.environ.get("SOCCER_LAB_HERE") == "1":
        return
    repo = repo_of(script)
    main = main_checkout(repo)
    if os.path.realpath(main) == os.path.realpath(repo):
        return
    venv = os.path.join(main, ".venv", "bin", "python")
    py = venv if os.access(venv, os.X_OK) else sys.executable
    rel = os.path.relpath(os.path.abspath(script), repo)
    cmd = [py, "-m", module] if module else [py, rel]
    cmd += _absolute(sys.argv[1:])
    print("lab: %s is a worktree; the lab lives in the main checkout, running there: %s (SOCCER_LAB_HERE=1 to run here)"
          % (repo, " ".join([module and "-m " + module or rel] + sys.argv[1:])), file=sys.stderr, flush=True)
    os.environ["SOCCER_LAB_HERE"] = "1"                  # never twice
    os.chdir(main)
    os.execv(py, cmd)


if __name__ == "__main__":
    if sys.argv[1:] == ["--main"]:
        print(main_checkout(repo_of(__file__)))
    else:
        print(__doc__)
