# YoRHa for Herdr Desktop

A Linux layout for Herdr Desktop. Start with **[the V2 setup guide](HERDR_SETUP_CONTEXT.md)** for a first install, including prerequisites, a worked example, checks and recovery. Agent instructions live in [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md).

**New to the repo?** Give your agent this request.

> Read the setup capsule, check this machine and install the personal profile for my projects. Set up the browser, skip model downloads and remote access, then show me what works.

Run `python3 -B doctor.py` for a read-only inventory. Use `--project-root` for personal projects. This profile starts on Agents with local checkouts and terminals, excludes the team boards and does not query Linear or GitHub for them. The separate `--duel-root` profile enables the organisation’s work and review tools. Task launchers in that profile target the local work folder. Normal tabs inherit the selected checkout.

[Setup verification](SETUP_VERIFICATION.md) records the tested versions, the cold-reader results and which features still require a live check.

| Key | Destination |
| --- | --- |
| Ctrl+Shift+1 | My work (Duel) |
| Ctrl+Shift+2 | Reviews (Duel) |
| Ctrl+Shift+3 | Agents |
| Ctrl+Shift+4 | Checkouts |
| Ctrl+Shift+5 | Terminals |
| Ctrl+Shift+6 | Browser and interactive visuals |
| Ctrl+Shift+7 | Local chat, Pi and optional Evil OpenCode |
| Ctrl+Shift+8 | Worktree cleanup preview |
| Ctrl+Shift+9 | Remote access from a phone |
| Ctrl+Shift+R | Deep review by link or number (Duel) |
| Ctrl+Shift+Y | Watch #review-queue (Duel) |
| Ctrl+Shift+H | On call, with a choice of Codex or Claude (Duel) |
| Ctrl+Shift+I | Focus the page field in On call (Duel) |
| Ctrl+Shift+M | Watch telemetry with Codex for one hour (Duel) |
| Ctrl+Shift+P | Command palette |
| Ctrl+Shift+K | Space and session picker |

## See which agent started another

In **Terminals**, a terminal started with `hc run` from another terminal sits under the one that started it, in both the Spaces and Agents lists. Click a child to open it. Panes started by another pane in the same tab are listed under that tab. A child with its own tab moves under its parent's tab when both are in the same space. Tabs you open yourself, and tabs an agent opens with `herdr-app do`, have no recorded parent and stay at the top level. The **Agents** board groups agents the same way.

## Move live terminals between spaces

In **Terminals**, drag a tab onto a space in the sidebar to move the entire tab, including splits. Drag a terminal by its header to take just that pane into a new tab. You can drop onto a folded sidebar icon too. Release on blank space to cancel. Dragging along the tab strip still reorders tabs.

The destination opens on the moved tab. The process keeps its working directory. Moving the last tab removes the empty space. Both spaces must be on the same machine. Herdr Core checks the layout version before saving. If another change wins, drag again.

## Reviews

Select a PR and click **Deep review…**, or paste a GitHub URL or `owner/repo#123`. A missing owner defaults to `dueltech`. A bare number targets `dueltech/mono`. Press Enter or **Check PR**. GitHub must confirm an open, ready PR and a consistent author and viewer. The dialog shows the target, account and requested mode before you choose a model. Click a row or press its number. Esc cancels.

* Your PRs use formal `comment` mode. Other PRs request `approve`. The installed deep-review skill can downgrade the verdict based on validated findings.
* A `claude/` or `codex/` branch prefix moves the other provider to the top. Treat this as a hint about authorship. You always choose.
* The OpenAI choices use the newest visible Astra and Sol versions in the local Codex model cache. Without usable cache data the fallback is GPT-6.3 Astra. Claude Code resolves the `opus` and `fable` aliases. Access depends on the signed-in plan. Fable may use paid credits.
* **Watch #review-queue…** starts Codex. **Watch privately** reports here. **Watch and publish** requests formal GitHub reviews under the same authorship rules. Both ask Codex to read new Duel PR requests only, check roughly every three minutes while idle and leave Slack untouched. The watcher runs in its tab. Stop it there. If a local Codex agent already has the watcher tab name, the shortcut offers to focus it.

## My work

Click a status badge on an issue card or in the detail view to see the team’s workflow. Select a different status to save it directly to Linear. Arrow keys and Enter also work. Escape or a click outside cancels. The helper rechecks your assignment, team and current status before writing. A successful change moves the issue to the appropriate lane. Completed and cancelled issues leave the open board. Mark duplicates in Linear so you can link the original.

Click the rest of the card to see the labels, description and latest 25 comments, including replies. Use **Load older comments** for more. Details load on demand. Embedded images appear as links. Use **Open Linear** for the original attachments.

* Open an issue and select **Delegate** to implement and test locally in a dedicated worktree. The prompt leaves publication and Linear changes to you.
* **Post-release evidence** checks assigned released work and reports verification gaps.
* **Reconcile statuses** checks all assigned open issues. Review the proposed changes in the session before approving any updates. The agent is asked to recheck each issue and verify every approved status change.

The three agent actions offer Codex and Claude Code with their normal model settings. Sweeps read current Linear data across all pages independently of board filters. The instructions guide interactive agents and inherit their normal permissions. No background service or scheduled job is installed.

## Agents

Search across providers, session names, branches, folders and spaces. Filter by status or use **Peek** and **Focus** on an individual session. The list puts blocked sessions first. **Done** is Herdr's unread completion signal and changes to **Idle** when seen. It says nothing about whether a task passed verification.

### Naming sessions

Double-click a tab, rename a terminal or use **Agents → Rename**. A terminal name takes precedence. Renaming a single-pane tab replaces that override. In a tab with multiple agents, name each terminal separately to keep the shared group name. The tab strip, sidebar, picker and Agents board use these names.

For a running local session, YoRHa also updates the saved [Codex thread](https://developers.openai.com/codex/app-server/) or [Claude Code session](https://code.claude.com/docs/en/agent-sdk/typescript#renamesession). The terminal itself can keep showing an older title until resumed. Opening a tab, moving it or clearing a label does not rewrite history. Remote names stay in Herdr. If Herdr reports that it cannot verify the session, use `/rename` in that terminal.

### Pair and Pair chat

**Pair** opens Codex and Claude Code side by side, or in two tabs when the window is narrow. They are separate sessions and cannot see each other.

**Pair chat** puts you, one Codex and one Claude Code in a shared conversation for the current folder, using [herdr-chat](https://github.com/weicheng-hsu/herdr-chat) with GPT-6.3-Astra and Claude Opus 5.6 at medium effort. Install the separate `herdr` terminal app and `herdr-chat` first, both in `~/.local/bin`, and run `herdr-chat doctor` from an empty `herdr` tab. Codex and Claude Code open side by side above the chat, as normal Herdr panes with their own status, and sit under **Pair chat** in the sidebar. Each chat runs in a `herdr` session of its own, without a window. Type `/exit` in a chat to end it.

A folder can have several chats. The button lists the running ones first, then the saved ones, including any cut short by a crash or restart. Enter a number to open one, or press Enter for a new chat. A resumed chat keeps its messages, both agents’ sessions and its original models. When you open a running chat again, the newest tab takes over, so close the older one. Chats in one folder edit the same files, so give each its own worktree when they change code. Chats saved by earlier versions share one session, so only one of those can run at a time.

Closing the tab without `/exit` leaves both agents running, and closing one agent's pane only hides it until you reopen the chat. A plain message goes to both agents and uses both accounts. Use `/ask codex` or `/ask claude` to address one. In these panes Ctrl+B belongs to `herdr`: press it twice to send it to the agent, or Ctrl+B then Q to detach.

## On call

The work profile has an **On call…** menu for both providers.

- **Platform health** requests one production ops-watch check across all brands, including baseline gaps.
- **Watch telemetry** asks the agent to sample every ten minutes for an hour. Keep the session open. It compares anomalies to deployed code and proposes fixes with evidence, source locations and regression tests. **Agents → Watch telemetry** starts Codex in one click.
- **Investigate a page** accepts a Datadog EU page URL, number or UUID. Leave it empty to identify your active page. The agent drafts a response in the terminal.
- **Watch my pages** checks Datadog about once a minute for 12 hours. It opens a background investigation in the chosen provider for open pages listing you as a responder. It groups simultaneous pages, handles each ID once per run and warns if opening a tab could not be confirmed. Restarting will pick up still-open pages again. The watcher uses your assignments, without checking rota times. Start it when your shift begins.

Keep official paging enabled, the machine awake and Herdr open. Ctrl+C stops the watcher. Investigations already launched remain in their tabs. The watcher makes read-only queries. Launched agents inherit your normal client permissions and are instructed to investigate read-only. You handle acknowledgement, communication, mitigation and resolution.

## 2B's state

Click the YoRHa mark at the top left to open 2B's coding jobs in a **2B state** tab. A second click returns to that tab. **What 2B is working on** in the command palette does the same, and `yorha state` opens it in the current terminal. The page shows the wallpaper like a terminal does. With `yorha-console.service` (Duel) running it is her live console, where you can also pause, resume, stop and guide jobs. Each opening uses a link that signs in once. Without that service it is the read-only page of `yorha-slack-agent.service`.

## Browser and interactive visuals

**Browser** opens [terminal-browser](https://github.com/zenbu-labs/terminal-browser) alongside the active local terminal, or in a local tab. Use Ctrl+L for the address bar and Ctrl+W to close a page. Ctrl-click a localhost URL or a local HTML file in a terminal to open it in a split. Other links keep the usual handler.

To watch the page on another screen, choose **Open page in default browser** or **Open page in a new window** in the command palette, click **↗** beside **Browser** for a new window, or run `yorha outside [--window]`. 2B's console gets a fresh sign-in link each time, so its open address is never passed on.

Ask a new Codex or Claude session to use **yorha-local** to create a standalone interactive HTML visual or inspect a page. Both agents can use `yorha show ./chart.html`, `yorha tabs` and `yorha action KEY ID snapshot`. The helper targets browsers in the calling Herdr tab. Browser windows share the local YoRHa browser profile. Use only trusted pages and files. The underlying browser has local automation access, so avoid sensitive logins. Use your usual browser extension when an existing signed-in profile is needed.

If the command is available, `terminal-browser open ./chart.html --split right`, `terminal-browser ls`, `terminal-browser new-tab URL`, `terminal-browser action --tab ID -- snapshot` and `terminal-browser action --tab ID done` work from the desktop. The adapter supports right and down splits. Use full HTTP(S) URLs. It leaves an existing browser executable alone. For a resumed Codex thread with a stale terminal ID, match the title and space using `hc ls --table` and `hc get ID`, then use `yorha attach ID` inside that thread. Verify with `yorha tabs`. Bindings are local to the thread and runtime directory. Each Herdr tab needs its own preview.

## Remote access

**Remote… → Herdr for Android** shows the [official Android app](https://play.google.com/store/apps/details?id=dev.herdr.app), Tailscale status and SSH instructions. [Herdr mobile](https://herdr.dev/mobile/) operates current terminals through herdr-core. Enable Tailscale on the phone and add the host and user shown on the computer. This requires [SSH access under your tailnet policy](https://tailscale.com/docs/features/tailscale-ssh). If already configured and stopped, type `CONNECT` in the local prompt to run `tailscale up` with existing settings. This reconnects the whole machine. The launcher never enables SSH or changes ACLs.

Alternatively use a trusted SSH client and run `~/.local/bin/hc`. Choose a terminal, or run `~/.local/bin/hc attach --observe ID` to watch and omit `--observe` to type. Detach with Ctrl+\. An attached client can interact with a live shell, including approving prompts.

For [Claude Remote Control](https://code.claude.com/docs/en/remote-control), type `/rc` in an existing session or choose a new one in the menu. The optional [Codex controls](https://learn.chatgpt.com/docs/developer-commands?surface=cli) target the managed server, persist enable/disable across starts and require confirmation. A pairing code is sensitive. [Mobile setup requirements](https://learn.chatgpt.com/docs/remote-connections) vary by client. Use Herdr over SSH for reliable access to the actual Linux terminals.

## Local delegation

**Local…** runs independently of the cloud agent settings. **My work → Plan locally** passes an issue identifier and title to local chat. The normal Delegate action is unchanged.

* `yorha chat qwen` or `yorha chat nemochonk` starts local chat. Use `/file PATH` to attach a small text file to the next question. Ask for a fenced HTML block and type `/preview` to open it as a sandboxed visual. Previews stay in the local data directory. Use `/reset` to clear the conversation.
* `yorha ask qwen "task"` or `yorha ask nemochonk < task.txt` delegates a one-shot text task. Input is capped at 12,000 characters. Both models default to 262,144 tokens across chat, one-shot tasks, Pi and Evil OpenCode. These are small quantisations of Qwen4 35B-A3B and NemoChonk Nano 95B-A7B. Check the results.
* `yorha pi nemochonk` or `yorha pi qwen "task"` starts [Pi](https://github.com/earendil-works/pi) with a 256K context (for a smaller Qwen session in Pi or Evil OpenCode, pass `--context 16384` or `--context 32768` before the model), isolated networking, a private connection to llama.cpp and read-only access to the current directory. Start in the intended project. `yorha pi --edit qwen "task"` permits writing in a clean, dedicated linked worktree. Pi has no shell tool. Personal skills are available through the shared `installed-skills` guide. Files in the selected directory remain readable, so choose it carefully.
* YoRHa makes no video. For a clip, ask 2B (`create_media` over MCP, `video:` in Slack).
* The local harness picker offers three read-only account tools: `codex-apps/linear` (`list_issues`), `codex-apps/slack` (`search_channels`), and `pup/datadog` (`list_monitors`) when their host clients are installed. Select by number or repeat `--mcp` before the model, for example `yorha opencode --mcp codex-apps/linear qwen`. Press Enter for offline-only tools. Discovery works locally. Execution uses the selected signed-in account. OpenCode exposes `host_linear_list_issues`, and Pi exposes `mcp__host_linear__list_issues`. The host selection takes effect at launch.
* **Evil OpenCode** is optional. When the separately installed `/usr/bin/evil-opencode` and llama.cpp are present, choose **+ → Evil OpenCode · local** or **Ctrl+Shift+7 → Evil OpenCode / Qwen4** or **NemoChonk**. The local + menu also recognises bundled Pi. Standalone and remote commands keep their own settings. Run `yorha harnesses` to inspect detected local agents.

Use `yorha opencode qwen` for an interactive session, or `yorha opencode nemochonk "Read project/price.js and name the exported function"` for one task. Start in a trusted project. It appears read-only as `project/` beneath a clean working directory so the fork cannot automatically load project plugins or provider settings at startup. Files under that folder can be read, including secrets. Use a narrow folder. The wrapper starts with an empty home, exposes the selected local provider, disables sharing and keeps the UI server and model bridge inside a private network namespace. Type `/exit` to close it. Session history is temporary.

The local tools share one GPU lock. Exit the coding agent to free the GPU. Chat and one-shot tasks release it after each answer. The model runtime uses local GGUF files and private Unix sockets. There is no paid API fallback.

### Thinking and the optional 2B companion

Press **R** in Local, Pi, Evil OpenCode or Plan locally to cycle through the Qwen settings for this launch. High allows 4,096 thinking tokens and low allows 1,024. Both leave space for the answer. The original default is off. NemoChonk uses its own template and has no thinking switch.

Use `yorha ask --reasoning high --no-memory qwen < task.txt` for an isolated question without local notes. Chat, Pi and Evil OpenCode take the same reasoning option. Existing GPU locking and Bubblewrap boundaries apply.

On the work profile, add `--companion /absolute/path/to/2b` to the preview and install arguments to register a reviewed, owner-controlled launcher. The installer records its path and SHA-256. Re-register after changing the launcher, or pass `--remove-companion` to forget it. The personal profile drops the setting. A missing or changed launcher is hidden on the next menu refresh.

Choose **2B · local** in the new tab menu, press **B** in Local, or run `yorha companion --pet`. Use `/pet` to hide the helper, `/models` for local options and `/quit` to close the chat. The companion defaults to automatic effort. The R selector overrides that default. This is a separate local program and requires the private pilot to be installed.

### Sandbox boundaries

Use the YoRHa launchers. Direct invocations of other programs have their own settings. Each inference process and coding agent runs in [Bubblewrap](https://github.com/containers/bubblewrap) with a private network, isolated processes, temporary home and temporary files. If isolation fails, the command stops. Keep the host kernel, GPU drivers, runtimes and weights trusted. The sandboxes share the Linux kernel.

| Process | Access granted by YoRHa |
| --- | --- |
| Qwen4 and NemoChonk through llama.cpp | Read-only runtime and selected weights, NVIDIA compute devices and a temporary socket directory. The model receives prompt text, tool results and any recalled notes. No checkout mount. |
| BGE embeddings | The CPU runtime, BGE weights and a private socket directory. No GPU devices. The host wrapper handles database access. |
| Pi and Evil OpenCode | Selected project, local model socket, skill guides and sockets for explicitly selected host MCP servers. Project access is read-only except for explicit Pi `--edit` in a clean linked worktree. Choose a narrow project. Files within it may contain secrets. |

On a Linux host with Bubblewrap, run `YORHA_TEST_SANDBOX=1 python3 -B -m unittest discover -s tests` to include the live namespace and write-denial test.

### Herdr browser MCP

Register `/usr/bin/python3 -IB /absolute/path/to/yorha-tools/browser_mcp.py` as a stdio MCP server named `herdr-browser` in Claude Code or Codex. In Codex, set the server’s `env_vars` to `["HC_TERMINAL_ID", "CODEX_THREAD_ID", "XDG_RUNTIME_DIR"]` so it can identify the calling Herdr tab. Restart the agent to load a newly configured server.

Inside Herdr Desktop, Pi and Evil OpenCode offer the same adapter in their session picker. Choose `herdr-browser` or run `yorha pi --mcp herdr-browser qwen` or `yorha opencode --mcp herdr-browser qwen`. Only the selected adapter socket is mounted into the local agent sandbox.

Ask the agent to use the Herdr browser. The adapter offers tab context and creation under both naming conventions, navigation, accessibility snapshots, page text, text-field input, reference clicks and PNG screenshots. Browser IDs are scoped to the MCP session. Element actions require a unique accessible name from a recent snapshot. The adapter uses the Herdr browser profile and has its own MCP namespace. Native app browser sessions, Chrome extension permissions, and the Codex browser JavaScript runtime are separate integrations.

### Optional voice for local text sessions

Set `theme = "nier-automata"` under `[communication]` in `~/.config/engineering-plugins/config.toml` or launch with `ENGINEERING_OUTPUT_THEME=nier-automata`. Chat, ask, Pi and Evil OpenCode then include a short 2B style guide for informal replies. The guide is a fixed set of phrases. Use `art = "ascii"` for simpler faces or `art = "off"` to omit them. Set `ENGINEERING_OUTPUT_THEME=plain` for an unthemed session. An absent theme leaves local prompts unchanged. The settings file needs Python 3.11 or later. On Python 3.10 use the environment variables instead.

### Offline skills and MCP

Pi lists the installed guides and servers on startup. It reads selected skills from the newest stable cached Codex plugins for coding standards, acceptance criteria and capsule verification. The local standards server reads individual rules from that same plugin and runs its existing comment scanner on one project file at a time. Run `yorha pi qwen "Use coding-standards. Call mcp__standards__comments on price.js and check the applicable rule with mcp__standards__rule."` Replace the filename with one from your repo. Add `--events` before the model for a JSON event stream containing task and tool data. Keep it private.

Both harnesses register `output-theme`, `cute-slack`, `linear-issue-standards`, `customer-story` and `datadog-navigator` by name when installed. The theme sees only the four communication preferences. The local harnesses read the skill instructions; Claude-specific plugin hooks do not run here. Other installed guides remain available through `installed-skills`.

Evil OpenCode uses the same curated guides and local MCP servers. Ask it to load the coding-standards skill and use `standards_rule` and `standards_comments`. The latter takes a path such as `project/price.js`. Use `--events` before the model with a one-shot prompt to inspect tool events. Both coding agents use the same project memory lookup.

With a local `/usr/bin/gitnexus` and a file-backed GitNexus index under the selected folder, the coding agents add the exploration and impact guides if installed. Their private registry contains one repository named `workspace`. The built-in GitNexus connection allows list_repos, context and impact. Treat results as potentially stale. Use file search and check the actual diff. Missing plugins or indexes reduce available tools. Plain chat and one-shot `ask` remain text only. Run tests, the full diff comment gate and any required independent review outside these sessions.

### Project memory

Use `/save NOTE`, `/recall QUERY`, `/list` or `/forget ID` in chat, or `yorha memory save|recall|list|forget` with the same arguments. Only explicit saves persist. Chat and one-shot coding tasks retrieve matching notes. Interactive Pi and Evil OpenCode start with up to four recent notes. All worktrees of a repo share its memory. Outside Git the current directory is the project. Project scope filters results. It does not enforce access control.

The local BGE embedding model runs on CPU. PostgreSQL uses a dedicated Docker volume and container, both called `yorha-memory`, with no network or published port. Only a local socket inside the container accepts connections. Docker users can read the data. Keep secrets out. Stopping the container retains notes. The next lookup starts it on demand.

### Worktree cleanup

**Checkouts → Clean up…** runs the scan in a local terminal. `yorha cleanup --list` is always read-only. Discovery uses Git registrations of the configured root and its direct children. The Duel profile also scans sibling repositories. Linked worktrees can live elsewhere. Eligibility requires a clean linked checkout with a HEAD reachable from the locally recorded origin default branch. The scan does not fetch. Squash merges may stay protected.

The scan checks locks, local operations, recent activity, reflogs, ignored and untracked files, hidden index entries, Herdr folders, terminal locations and visible local process paths. Some process paths are private. Check for open editors and inactive sessions yourself. Choose individual numbers and type `REMOVE` to confirm. Each checkout is rechecked before normal Git removal. Branches stay intact. No force, pruning or blanket deletion.

## Install or update

### Another Linux machine

Use an authorised source copy or clone with `gh repo clone dominicbirch/herdr-yorha`. Follow the desktop prerequisites below and launch Herdr Desktop once. Use paths local to that machine. For a personal install with the browser on x86-64 Linux, run the following in Bash from the checkout after choosing both directories.

```bash
mkdir -p ~/Projects/.codex/worktrees ~/Welcome
python3 -B doctor.py --project-root ~/Projects
bash local-runtime.sh --browser-only
args=(--project-root ~/Projects --start-folder ~/Welcome --link-tools)
python3 install.py "${args[@]}" --check
python3 install.py "${args[@]}"
python3 install.py "${args[@]}" --check
python3 -B doctor.py --project-root ~/Projects --require links browser worktrees
```

Choose YoRHa in Herdr Desktop. The optional start folder is local to this installation and is reused on updates. Loading the navigation mod, including a hot reload, selects a matching local space or opens one there. The selected root still drives discovery and cleanup. To revert, remove only `yorha-tools/start.json` from the desktop profile and rerun the installer without the start flag. Use separate agent sign-ins and plugin installs on the laptop. Wallpaper, icons, browser profiles, weights, video studio, saved sessions and pgvector data do not travel with this repo. The browser-only installer skips the models, Pi and database.

### Desktop prerequisites

Tested with Herdr Desktop 0.1.21. Launch [Herdr Desktop](https://herdr.dev/) once to populate its stock files. Install Python 3.10+, GNU patch and Git. The Changes panel's Branch view needs Git 2.41 or later. Keep `~/.local/bin` on PATH. Personal mode uses `.codex/worktrees` inside the project root for new worktrees. Install your chosen agent clients separately.

For optional session naming, use Linux with readable local process information. Codex needs the system Python package `websocket-client` (Arch `python-websocket-client`), the local app-server control socket, thread writer locks and the supported local state schema. Claude needs Node.js and its session registry. Install the SDK locally with the following command.

```sh
npm install --prefix "$HOME/.local/share/herdr-yorha/names" --ignore-scripts --no-fund --no-audit --omit=optional --legacy-peer-deps --no-save @anthropic-ai/claude-agent-sdk@0.3.352
python3 -B doctor.py --require names
```

The combined check covers both providers. Local Codex rename receipts under `~/.cache/herdr-yorha/names` store the thread ID and hashes of the process identity and saved name so a stale terminal title can be recognised after reload.

### Duel work profile

Use this profile only for an authorised work installation. Install Fish, xdg-utils, authenticated GitHub CLI, Codex and Claude Code. Enable deep-review in both clients, Slack in Codex and Linear in both. The My work board reads `LINEAR_API_KEY` from the environment or Fish. Keep credentials outside this checkout.

```sh
python3 install.py --duel-root /path/to/code/Duel --check
python3 install.py --duel-root /path/to/code/Duel
```

For On call, enable `ops-watch` in both clients, authenticate the Datadog EU `pup` CLI and verify `pup --read-only --no-agent auth status`. Page watch matches the global Git author name to one active Datadog user. To choose explicitly, set `YORHA_DD_USER_ID` to your own Datadog user UUID in Herdr’s environment. Install `notify-send` for optional desktop alerts.

Pass `--channel-id` with the Slack channel ID to pin the review watcher to that channel on each install. Otherwise it uses the name. Herdr's saved `yorha.defaultFolder` takes precedence over the initial folder. Keep task worktrees under the sibling `.codex/worktrees` directory. Use `HERDR_APP_HOME` to target another desktop profile.

The installer builds seven mods from Herdr's local copies and `navigation.patch`, checks all eight mods, then installs only changed files and merges the YoRHa bindings. A patch conflict stops installation before changes. The backup path is printed on each update. To roll back, restore the backed-up files to their corresponding paths and remove only the new files listed in that backup's `added-files.json`. For multiple updates, undo them newest first.

To match the desktop launchers, add `--codex-icon /usr/share/pixmaps/chatgpt.png --claude-icon /usr/share/pixmaps/claude-desktop.png` to the install command. This gives Codex the OpenAI knot on white and Claude Code the white starburst on orange. Either flag works independently. The installer copies the PNGs to Herdr’s personal icon folder under content-specific filenames so Herdr refreshes cached images. Later installs reuse the configured icons.

To put a local image behind boards and terminals, add `--wallpaper /path/to/art.jpg` once. The installer copies the JPEG or PNG into Herdr’s `backgrounds` folder and reuses it on later installs. Switch **Settings → Look → yorha options → Wallpaper** off to restore the solid layout. Navigation, selection and dialogs stay opaque either way.

The local artwork, machine-specific `local.js`, desktop state, generated SDK declarations, sessions and credentials stay outside version control.

### Local tools setup

When upgrading, rerun `bash local-runtime.sh` to install llama.cpp b13837 and the NemoChonk IQ2_XXS weights. Existing Qwen weights are reused. The installer leaves old model files untouched.

For the local runtime use x86-64 Linux, a compatible NVIDIA driver for CUDA 12.8, around 60 GiB of free disk, Node 22+, npm, Bubblewrap with user namespaces, a local Docker daemon, curl, tar and sha256sum. The pinned downloads include the [Qwen4 weights](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), [NemoChonk weights](https://huggingface.co/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF), [BGE](https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf), llama.cpp, Pi and the terminal browser. The setup disables telemetry and update checks for this browser profile. Revisit pinned versions periodically.

```sh
bash local-runtime.sh
docker pull pgvector/pgvector:pg17
python3 -B doctor.py --project-root ~/Projects --require browser links models pi memory
~/.local/bin/yorha memory setup
```

Run the desktop installer first with `--link-tools`. Use your actual profile flag and directory in the doctor command. On Duel updates repeat the channel flag if pinned. The runtime lives under `~/.local/share/herdr-yorha`. The optional `--link-tools` flag links `yorha` and, when absent, `terminal-browser` in `~/.local/bin`. It links the skill directory in both `~/.agents/skills/yorha-local` and `~/.claude/skills/yorha-local`. Remove only links created by this installer to undo that part. Fresh agent sessions discover the skill. A normal update reuses the existing runtime, symlinks and data.

## Check locally

```sh
python3 -m unittest discover -s tests
node --test tests/*.test.mjs
herdr-app check ~/.config/herdr-app/mods/yorha
herdr-app status
```

Use Python 3.11+ and Node 22.12+ for tests. After installing, check the populated board and open the pickers in the live app. Herdr's static check only covers the initial render. Cancelling a picker should leave the current tab untouched.
