# Setting up YoRHa for Herdr Desktop

## What

YoRHa is a set of Linux desktop customisations. It gives Herdr a layout, a theme, project and agent views, shortcuts and a local command named `yorha`. Setup turns a source checkout and a freshly initialised Herdr Desktop profile into a working environment for one person. Start with personal projects. Add only the capabilities that person wants.

---

## Who

The person using the computer chooses a project directory, an optional starting directory and any extra services. A human or coding agent installs as that user, verifies each selected feature and hands back a list of working, skipped and blocked features with evidence. The person signs into their own accounts and decides whether to allow remote access. The maintainer retests the setup when Herdr changes.

---

## Why

A fresh machine lacks the original computer’s installed programs, stock Herdr files, plugins and account access. Treating the whole desktop as one install hides missing dependencies and can connect the wrong account. Separate the basic local workflow from the integrations, test each part and keep the setup reversible.

---

## Bounds

- **Desktop host.** [Herdr Desktop](https://github.com/herdrdev/herdr-app) provides the window and herdr-core (`hc`), which keeps terminals running. The separate `herdr` terminal interface uses another server. Install Desktop for this layout.
- **Accounts.** GitHub, Linear, Slack, Codex and Claude own sign-in and authorisation. Personal installations need no employer accounts. The private source requires access or an authorised source copy.
- **Models.** The local runtime downloads weights once. Local inference stays on this machine. Codex and Claude use their own accounts and may incur charges. Never substitute them for a local request.
- **Media.** YoRHa makes no video. For a clip, ask 2B (`create_media` over MCP, `video:` in Slack). Artwork, launcher images and model weights live outside Git.
- **Network.** The [Herdr mobile app](https://herdr.dev/mobile/) attaches to terminals over Secure Shell (SSH). The host and private network control access. Desktop setup grants no phone access.
- **State.** The receiving user owns their settings, browser profile, agent sessions and project notes. Start with their own files. Never import another person’s home directory, secrets, work records or conversation history.

---

## Gotchas

- **Initialise first.** Missing `keys.json` or stock mod directories mean the wrong desktop profile or an incomplete first launch. Open Desktop once. A patch conflict means the stock files differ. Preserve them, record the version and adapt the patch in a separate checkout before retrying.
- **Choose a narrow root.** Use a folder containing trusted repositories. Personal discovery examines the root and direct children. Duel discovery includes sibling repositories. Either can find registered worktrees elsewhere. A worktree is another checkout of the same Git repository.
- **Keep the two folders distinct.** The root controls discovery. Switching profiles changes the integration and worktree settings. Keep an existing installation’s profile unless the owner requests a switch. The start folder selects or opens a space when the layout loads, including on reload. A space groups terminal tabs. Existing tabs inherit the focused folder. An earlier saved `yorha.defaultFolder` can override the Duel board root. If the visible project list differs from the expected root, stop before creating anything. Keep the existing setting and confirm the intended directory with its owner.
- **Respect existing links.** The installer refuses unrelated files at its link destinations. Inspect collisions and keep the owner’s files. Use the absolute command path if the shell cannot find it. If the current agent’s skill list lacks `yorha-local` after the links check passes, start one fresh session and check again. If still missing, inspect both directory links. Use `~/.local/bin/yorha` directly in the meantime.
- **Use the right tab.** Browser controls target the current Herdr tab. If Codex resumes with a stale terminal identifier, match the exact title and location using `hc ls --table` and `hc get` with the candidate identifier. Run `yorha attach` followed by that verified identifier inside the resumed thread. Never guess from focus.
- **Allow for resource limits.** Exit Pi or OpenCode before starting another graphics job. On resource failure, stop and report the affected feature. Do not retry automatically or call a hosted model.

---

## How

### 1. Inspect before installing

Start in the source checkout. If it is absent, use an authorised source copy or run `gh repo clone dominicbirch/herdr-yorha` with the owner’s GitHub access, then `cd herdr-yorha`. Use Bash from this root. The example uses `~/Projects` and `~/Welcome`. Substitute the owner’s actual paths throughout. Prefer an existing profile and project root on upgrades.

```bash
python3 -B doctor.py --project-root "$HOME/Projects"
```

For a new host, supply a graphical Linux session with a working Vulkan graphics driver, Python 3.10 or later at `/usr/bin/python3`, Git at `/usr/bin/git` (2.41 or later for the Changes panel's Branch view), GNU patch, Bash and curl. On Arch-based Linux the package names are `python git patch bash curl less`. The pager `less` lets you inspect downloaded scripts. Have the system package manager supply missing packages and the driver appropriate to the hardware.

`doctor.py` lists missing items and may exit 1 here because the desktop or target directory is still absent. Resolve those before the next check.

If Desktop is absent, download and inspect the [official installer](https://herdr.dev/) before running it as the current user. Use a temporary directory and stop on a download error.

```bash
stage=$(mktemp -d)
curl -fLsS https://releases.herdr.dev/app/install.sh -o "$stage/herdr.sh"
less "$stage/herdr.sh"
```

```bash
sh "$stage/herdr.sh"
export PATH="$HOME/.local/bin:$PATH"
herdr-app --version
hc --version
herdr-app
```

Keep that path available to future shells and the desktop launcher. Continue in another Bash terminal at the checkout root with the same path once the app has populated its profile. Do not stop a running core.

### 2. Install one profile

For personal use, create the desired directories if absent. The worktree destination is optional unless creating worktrees. A preview needs a repository with at least one commit.

```bash
mkdir -p "$HOME/Projects/.codex/worktrees" "$HOME/Welcome"
python3 -B doctor.py --project-root "$HOME/Projects" --require worktrees
args=(--project-root "$HOME/Projects" --start-folder "$HOME/Welcome" --link-tools)
python3 install.py "${args[@]}" --check
```

Stop on an error. Review the proposed paths and shortcut changes. Then apply. Select **YoRHa** in Herdr’s layout picker before checking live status.

```bash
python3 install.py "${args[@]}"
python3 install.py "${args[@]}" --check
python3 -B doctor.py --project-root "$HOME/Projects" --require links worktrees
```

After selecting YoRHa, run `herdr-app status`. If the layout is different, select it and repeat this check.

For the authorised Duel work profile, replace `--project-root` with `--duel-root` throughout and use the organisation checkout directory. `--channel-id` optionally pins the Slack queue to its identifier. Repeat it on each update. Put `.codex/worktrees` beside that directory. Provide `/usr/bin/gh` for GitHub requests, `/usr/bin/fish` for the alternate environment lookup and `/usr/bin/xdg-open` for links. Check `gh auth status` privately. The board reads `LINEAR_API_KEY` from its environment or Fish. Check presence only. Install the organisation’s deep-review plugin and Linear access in both agent clients, and Slack access in Codex for the watcher. Without access, record a blocked integration. Do not request colleagues’ credentials.

On the work profile only, an owner may provide a separately installed 2B launcher with `--companion /absolute/path/to/2b`. Review the launcher and its files first. The installer pins its digest and path. Use the same arguments at preview, installation and verification. Re-register after an upgrade or use `--remove-companion`. An absent, modified or unsafe executable disappears from `yorha harnesses`. The personal profile removes the registration. A running chat keeps its own session until you close it. Use `--companion-icon /absolute/path/to/reaction.png` to install local artwork. The profile retains the icon on later upgrades. New interactive 2B, Pi, OpenCode, Qwen and NemoChonk sessions report activity to Agents. The expanded Spaces sidebar includes each open tab.

In the local picker, **R** chooses Qwen reasoning for the next launch. The default preserves the existing Qwen settings and lets 2B choose its own effort. Low adds up to 1,024 thinking tokens and high up to 4,096. The switch does not apply to NemoChonk. Use `yorha ask --no-memory --reasoning high qwen` to check a synthetic question without project notes. For an installed 2B, check `yorha companion` with `/models` and `/quit`. Add `--pet` on a graphical desktop with PySide6 to try the floating helper.

My work loads the issue description, labels and discussion when you open a card. The status picker uses the same local Linear credential. A new selection writes directly to Linear and needs issue update permission. For setup verification, open the picker and dismiss it with Escape. Use synthetic issues for save tests.

### 3. Install the browser if selected

A desktop install links the browser command but supplies no browser engine. For the personal desktop with browser, finish the recipe in the same Bash shell on x86-64 Linux with curl, tar and sha256sum.

```bash
bash local-runtime.sh --browser-only
python3 -B doctor.py --project-root "$HOME/Projects" --require browser links
```

This installs terminal-browser and disables telemetry and update checks in its local profile. It skips model downloads. Check the browser round trip in Acceptance. If full local inference is requested, the full runtime below also includes the browser.

### 4. Add requested capabilities

- **Agent clients.** Install [Codex](https://learn.chatgpt.com/docs/codex/cli) or [Claude Code](https://code.claude.com/docs/en/quickstart) only as requested. Fetch `https://chatgpt.com/codex/install.sh` for Codex or `https://claude.ai/install.sh` for Claude as above. Inspect the script, use `sh` for Codex or `bash` for Claude, then run `codex` or `claude` and let the owner sign in.
- **Pair chat.** The button needs the separate `herdr` terminal app and [herdr-chat](https://github.com/weicheng-hsu/herdr-chat), both in `~/.local/bin`, plus signed-in Codex and Claude Code. Read its `setup.sh` before running it, then require `herdr-chat doctor` to pass from an empty `herdr` tab. Messages use both accounts. Without these programs, skip this button and use **Pair** for two separate sessions.
- **Session names.** For local Codex renames, provide system Python `websocket-client`, an active app-server control socket, readable thread writer locks and the supported local state database. Claude Code uses its live process registry and Node.js. Run the pinned Claude Agent SDK installation command in [Desktop prerequisites](README.md#desktop-prerequisites). Use `doctor.py --require names` for both dependencies. Never rename existing sessions as a setup test.
- **On call.** Work profile only. Enable the private ops-watch plugin for Codex and Claude, supply the Datadog `pup` command and have the owner authenticate for Datadog EU. Verify with `pup --read-only --no-agent auth status`. Page watch uses the global Git name to identify one active responder or the owner's explicit `YORHA_DD_USER_ID` environment setting. It opens provider sessions for assigned pages. Keep normal paging enabled.
- **Offline models.** On x86-64 Linux check `nvidia-smi`, available memory and `df -h "$HOME"`. Provide an NVIDIA driver compatible with the CUDA 12.8 graphics runtime, Node.js 22.12 or later at `/usr/bin/node`, its package manager npm, Bubblewrap (`bwrap`) with user namespaces, ripgrep (`rg`) and the browser prerequisites. With download approval run `bash local-runtime.sh`. It installs the browser, llama.cpp inference engine, Qwen4, NemoChonk, the `bge-small-en-v1.5` text embedding model and Pi, the file-aware coding agent.
- **Optional second coding agent.** If the owner has installed the separate `evil-opencode` package, check `/usr/bin/evil-opencode` and run `python3 -B doctor.py --project-root "$HOME/Projects" --require opencode`. The runtime installer leaves that package alone. Use the local + menu or `yorha opencode qwen` from a narrow, trusted project. The fork sees that folder read-only under `project/` in a temporary session. Its terminal and server share a private network namespace with the model bridge. Project files remain readable. Keep secrets out. Exit with `/exit`. If unavailable, check `yorha harnesses` and skip this optional feature.
- **Local context.** Both models default to 256K. On machines with less memory, start Pi or Evil OpenCode with `--context 16384` or `--context 32768` before `qwen`. On upgrades rerun `bash local-runtime.sh` for the new runtime and NemoChonk weights. Existing model files remain on disk.
- **Personal MCP servers.** The local harness picker offers three read-only account tools: `codex-apps/linear` (`list_issues`), `codex-apps/slack` (`search_channels`), and `pup/datadog` (`list_monitors`) when their host clients are installed. Select by number or repeat `--mcp` before the model, for example `yorha opencode --mcp codex-apps/linear qwen`. Press Enter for offline-only tools. Discovery works locally. Execution uses the selected signed-in account. OpenCode exposes `host_linear_list_issues`, and Pi exposes `mcp__host_linear__list_issues`. The host selection takes effect at launch.
- **Browser adapter.** Register `yorha-tools/browser_mcp.py` as documented in the README. For Pi and Evil OpenCode select `herdr-browser` in the host picker. Verify discovery and a read/fill/click/screenshot sequence on a local fixture in a disposable Herdr tab.
- **Skills.** Both coding agents can read their shared `installed-skills` catalogue under `/guides`. It indexes personal Claude and Codex skill directories and enabled user plugins at session startup. Open the listed SKILL.md to use a guide. Commands referenced by guides still need an available tool. Both coding agents use installed coding standards, acceptance criteria and capsule verification when present. Their Model Context Protocol (MCP) tools can read standards and scan comments. GitNexus needs `/usr/bin/gitnexus` and an existing local `.gitnexus` index containing `meta.json` and `lbug`. Launch in the chosen project. Read its startup list. For coding standards, the wrapper reads the latest stable locally cached version in `~/.codex/plugins/cache/engineering-plugins/coding-standards`, including its skill, `STANDARDS.md` and comment scanner. Missing private plugins are optional.
- **Project memory.** After the full runtime, provide local Docker access through `/var/run/docker.sock`. Run `docker pull pgvector/pgvector:pg17`, then `yorha memory setup`. This creates an isolated PostgreSQL database for vector search. Leave any unrelated container or volume with the same name intact.
- **Sandbox.** All YoRHa model launches require `/usr/bin/bwrap` with unprivileged user namespaces and the `--disable-userns` option. Check `bwrap --help`. Run `YORHA_TEST_SANDBOX=1 python3 -B -m unittest discover -s tests -p test_sandbox.py` with Python 3.11 or newer. Require the live isolation test to pass. On failure diagnose the sandbox and leave the feature blocked. Never remove the sandbox to make a model start. GPU jobs require `/dev/nvidia0`, `/dev/nvidiactl` and `/dev/nvidia-uvm`. Embeddings use CPU only. Inference receives selected read-only model files and a private socket directory. Coding agents see the chosen checkout. All share the host kernel. Only use trusted runtimes.
- **Phone.** For a phone, use **Remote → Herdr for Android** to inspect Tailscale SSH settings. The owner decides whether to connect. Skip it unless requested.

### 5. Recover safely

Record the backup printed on each changed install. Restore the affected files from that backup to the same relative paths, newest backup first. Inspect `added-files.json` and remove only unchanged files that install introduced. Separately undo only links the installer created. Preserve unrelated keys, profiles, worktrees, databases and runtime data. Never force a patch or delete a project to make setup pass.

---

## Example

In a disposable home with stock Desktop 0.1.21 files, `~/Projects/sample` and `~/Sibling` were Git repositories. The original installer checked six mods and used `~/Welcome` as the start folder. It returned `Already up to date.` on the next check. The checkout source returned only `sample`. A direct review request returned `Action unavailable for this profile.` After the first commit in sample, the branch preview for `scratch` used `HEAD` and proposed `~/Projects/.codex/worktrees/scratch/sample`. No worktree was created. The browser-only install verified the archive checksum. `terminal-browser --version` reported `terminal-browser v0.19.0`, with no llama.cpp, Pi or model weights installed.

---

## Calibration

- Tested Desktop 0.1.21 with Core 0.1.23. Six stock components including the pane header plus one YoRHa board. Patch fuzz is zero.
- The browser bundle is 0.19.0. The full runtime pins llama.cpp b13837 and Pi 1.10.0. Reserve 60 gibibytes of free space for the full download as a planning allowance.
- Chat, one-shot tasks, Pi and Evil OpenCode default to 262,144 tokens for both models. Tested fork version 1.19.0. One graphics job runs at a time.
- Memory uses 384-component vectors, at most four recalled notes and a 1,500-byte limit per note or query. The container and volume are both named `yorha-memory`. Network mode is `none`.

---

## Interface

- Choose exactly one root for `install.py`. `--project-root` disables work integrations. `--duel-root` enables them. `--start-folder` takes an existing directory and persists across updates. `--link-tools` links the command and agent skills. `--check` validates staged changes without applying them. Both the preview and install run `herdr-app check` for each mod. Use `herdr-app status` to check the running window.
- The profile defaults to `~/.config/herdr-app`. `HERDR_APP_HOME` overrides it. The `.json` files use JavaScript Object Notation (JSON). Expect `mods/yorha/local.js`, `layouts/yorha.json`, `themes/yorha.json`, merged `keys.json` and `yorha-tools` containing `root.json` (path string), `profile.json` (boolean field `duel`) and optional `start.json` (path string).
- Tools link into `~/.local/bin`. An existing `terminal-browser` command is preserved. The `yorha-local` skill directory links into both `~/.agents/skills` and `~/.claude/skills`. Runtime files live under `~/.local/share/herdr-yorha`.
- `doctor.py` checks files and commands. Its default root is the current directory. `--json` maps each feature to missing prerequisites. Empty lists mean the checks found them. Exit 0 requires desktop checks, Duel checks when selected and any named `--require` groups. Exit 1 means required prerequisites are missing. Both `pi` and `opencode` require models. Prove live behaviour separately.

---

## Acceptance

1. The second installer check is unchanged, all eight mods pass and the live status shows layout `yorha` with no errors. Verify the chosen space and a real checkout. Personal mode shows Agents, Checkouts and Terminals. Duel mode also shows My work and Reviews. Check those boards read-only without launching tasks.
2. For browser access press Ctrl+Shift+6 in a local terminal. Run `yorha tabs` there and match the start page. Set `key` and `tab` to the first two values on the matching row. Run `yorha action "$key" "$tab" snapshot`, then `yorha action "$key" "$tab" done`. A visible page and readable controls prove the round trip.
3. For local coding press Ctrl+Shift+7. In a disposable project test `yorha ask qwen "Reply with crane"` and `yorha pi nemochonk "Read price.js and name the exported function"` after writing `export function total() {}` to a new price.js. Expect crane and total. For the optional fork run `yorha opencode qwen "Read project/price.js and name the exported function"`. Check for total, then open the interactive picker and verify the selected YoRHa model. The source stays unchanged.
4. For memory use a separate disposable project. Save a synthetic note with `yorha memory save "The crane is violet"`, recall with `yorha memory recall "crane colour"` and check a second project returns no match. Forget only the returned numeric identifier in the first project and verify with `yorha memory list`.
5. For optional phone support, distinguish a visible menu from a real attachment. Mark untested features explicitly. Keep cleanup in preview with `yorha cleanup --list`.
6. To test drag and drop, use two disposable spaces on one machine. Drag a split tab to the other space in the sidebar, then drag one terminal header back. Verify the same terminal IDs and process IDs in `herdr-app ls` and `hc get`. The helper uses `hc connect` to update the versioned layout and terminal labels. Moving the last tab removes an empty space.
7. For naming, use a disposable saved local session. Rename it from Agents and verify the tab and provider's saved title. For On call, add `--require oncall` to the work profile doctor command. Open Ctrl+Shift+H and check four actions with both providers, then press Escape. Use synthetic pages to test dispatch. Never start a live watch during setup.

---

## Scope

This briefing covers setup, capability selection, checks and recovery on one Linux desktop. It ends at a verified handoff. Authoring mods, distributing private plugins, changing network permissions and administering production work belong to their respective maintainers.

---

**Format:** https://contextcapsules.com/v2/CONTEXT_CAPSULES.md

**Sensitivity:** Internal

**Status:** Draft

**Owner:** Dominic Birch

**Updated:** 2 Jan 2027

**References:** None. This is the root setup capsule.

**Lineage:**

- 2 Jan 2027 — Replaced Kimi with NemoChonk Nano 95B and set both local models to 256K on llama.cpp b13837.

- 31 Dec 2026 — Added `yorha outside [--window]`, two palette entries and a button that open the page of the in-app browser in the default browser. `xdg-open` and `xdg-settings` come from xdg-utils.
- 31 Dec 2026 — Opened 2B's live console from the YoRHa mark when its service runs.
- 30 Dec 2026 — Removed the local Wan and LTX video commands. For a clip, ask 2B.
- 29 Dec 2026 — Let a folder have several Pair chats, each in its own `herdr` session.
- 29 Dec 2026 — Let Pair chat resume saved chats and moved new ones to GPT-6.3-Astra and Claude Opus 5.6.
- 28 Dec 2026 — Showed child agents under the terminal that started them and opened Pair chat as desktop panes.
- 28 Dec 2026 — Added branch comparison and Meld to the Changes panel, which is now one of eight checked mods.
- 22 Dec 2026 — Added the optional Pair chat button and its prerequisites.
- 20 Dec 2026 — Added Qwen thinking budgets, text requests without project notes and optional verified 2B registration for work profiles.
- 19 Dec 2026 — Added a tab-scoped browser MCP adapter for agent clients.
- 18 Dec 2026 — Added an opt-in 32K Qwen context for both coding harnesses.
- 18 Dec 2026 — Added selected account clients, bounded tool discovery and native workflow skills.
- 18 Dec 2026 — Added shared skill discovery and per-session host MCP selection for both local coding harnesses.
- 18 Dec 2026 — Added My work issue details, direct status updates and read-only setup verification.
- 18 Dec 2026 — Added local session naming dependencies, work profile on-call setup and safe verification.
- 18 Dec 2026 — Added the pane header mod and a live check for moving tabs and terminals between spaces.
- 17 Dec 2026 — Added mandatory isolation for local inference, embeddings and video, with a live check for new hosts.
- 17 Dec 2026 — Added the optional read-only Evil OpenCode launcher and its local checks.
- 17 Dec 2026 — Created from the installer, runtime, tool and mod sources, published Herdr guidance and the isolated personal setup exercise. Uses the May 2026 V2 format by Joe Mathews.

- 20 Dec 2026 — Added local agent status, per-space tab navigation, Datadog telemetry reads and configurable companion artwork.
