# Warhammer III private PvP research

- User language: Chinese. Competition mode: ordinary land battles (land_normal), defeat the enemy; mods and full-state reads are permitted.
- This is a Windows real-game prototype, not a trained competitive bot. Keep game version, mod list, map, roster and evaluation conditions explicit.
- Current plan: acquire expert .replay files, verify read-only state extraction and action labels, train behavior cloning, then PPO fine-tuning. Expert data and a BC-trained policy are not available yet.
- Baseline: 143 environment steps, 128 used in two full PPO rollouts, 8 optimization epochs. Two completed battles lost. See STATUS.json and models/baseline.json.
- Existing PPO chooses seven tactical macros. Per-unit learning, abilities, army selection, multiplayer synchronization, expert-label extraction, opponent pools and self-play remain future work.
- Deployment or code changes do not authorize restarting training. Respect runtime/stop.txt and off mode. Preserve campaign saves and unrelated mods.
- Never commit config.local.json, install.json, runtime, virtual environments, credentials or raw replay datasets. Do not sync runtime folders between computers.
- Work from this checkout; run setup.ps1 and run.ps1. Never reference another computer's user directory.
- Contract tests use a recorded fixture only for validation, never as training experience. Run .\\run.ps1 test after code changes.
- Keep the repository private unless the owner explicitly changes its audience.
