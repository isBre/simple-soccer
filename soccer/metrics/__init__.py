"""Match metrics: what each player did in a match (goals, assists, shots, xG, passes, take-ons, saves, interceptions, ...),
computed from a trace of the match (trace.py: positions and touches, what a spectator sees), never from a brain's intent, so
rule-based players, nets and people are measured alike. The thresholds live in one place (defs.py) and every result carries
METRICS_VERSION; docs/match_metrics.md has the definitions and the evidence behind them.

The engine's own counters (soccer/core/stats.py) are a different, older set: they feed the RL rewards and the game's match
report and are left as they are."""
