# Setting up YoRHa

Start with [the V2 setup capsule](HERDR_SETUP_CONTEXT.md). It contains the installation contract, a worked example, verification and recovery. The README covers daily use. Work from the checkout root.

1. For a new user, choose `--project-root` and a narrow directory of their own projects. Use `--duel-root` only for the authorised work profile. On upgrades, keep the existing mode, paths and optional channel setting. Check `yorha-tools/profile.json` in the selected Herdr profile. Older work installs may lack that file.
2. Start with `python3 -B doctor.py`. Pass the chosen root flag and directory to check the actual target. Only require the capabilities the person wants. Read the missing items, check the hardware and explain large downloads before installing them.
3. Launch Herdr Desktop once, then use the same arguments for the installer preview with `--check`, the install and the second preview. Resolve patch conflicts and link collisions without overwriting user files. Leave live sessions running.
4. Verify the selected layout and requested features on this machine. Separate observed results from skipped or blocked checks. Keep credentials, messages, screenshots, machine settings and model files out of Git. Never sign someone else in, connect a network, send a message, run a real review or remove worktrees as a setup test.
5. For code changes, use a dedicated Git worktree. Run `python3 -B -m unittest discover -s tests` with Python 3.11+ and `node --test tests/*.test.mjs` with Node.js 22.12+. Run `shellcheck local-runtime.sh` when changing the runtime. Check both profiles against stock Herdr files. Update the setup capsule and its lineage when the contract changes.
6. For model work, set `YORHA_TEST_SANDBOX=1` for the Python suite on a Linux host with Bubblewrap. Keep all inference and rendering inside the sandbox. Report failures without retrying unsandboxed or via a hosted model.
