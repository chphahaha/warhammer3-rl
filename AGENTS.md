# Warhammer III private PvP research

- User language: Chinese. Latest request (2026-11-26): learn nine expert replays, then run reinforcement learning in conquest mode on Glacial Lake (冰川湖). This explicitly updates the earlier land-battle training mode; mods and full-state reads are permitted.
- This is a Windows real-game prototype, not a trained competitive bot. Keep game version, mod list, map, roster and evaluation conditions explicit.
- Current pipeline: all nine expert replays captured (9,564 frames, 7,008 events), 4,719 inferred action samples, BC v2 selected 131 epochs and refit all nine. Actual conquest PPO follows BC. See STATUS.json and docs/reports/experiment-20261126.json for current counts; keep collected and optimized steps separate.
- Baseline: 143 environment steps, 128 used in two full PPO rollouts, 8 optimization epochs. Two completed battles lost. See STATUS.json and models/baseline.json.
- Legacy PPO chooses seven tactical macros. The new unit-policy pipeline records replay states/events, infers coarse labels, validates BC by whole match, refits all nine, then fine-tunes a shared unit actor with PPO. Abilities, army selection, multiplayer synchronization, opponent pools and self-play remain future work. Do not conflate legacy baseline results with new runs.
- Deployment or code changes do not authorize restarting training. Respect runtime/stop.txt and off mode. Preserve campaign saves and unrelated mods.
- Never commit config.local.json, install.json, runtime, virtual environments, credentials or raw replay datasets. Do not sync runtime folders between computers.
- Work from this checkout; run setup.ps1 and run.ps1. Never reference another computer's user directory.
- Contract tests use a recorded fixture only for validation, never as training experience. Run .\\run.ps1 test after code changes.
- Keep the repository private unless the owner explicitly changes its audience.
- The result-screen restart currently requires UI assistance in some runs. Acknowledging reset is not proof: verify a new game session. No direct UI-click scripts outside the authorized computer-use interface.
- New unit-policy commands are train-units/evaluate-units; legacy train/evaluate/play use the incompatible seven-macro land policy. Final BC refit includes validation games, so its validation metrics are not an independent test score.
