# YoRHa for Herdr Desktop

A personal Linux layout for working across local checkouts, Linear and GitHub. Open the **YoRHa** layout in Herdr Desktop. The new task shortcuts start interactive sessions in the local Duel folder, even when a remote space is selected. Normal tabs still inherit the selected checkout.

| Key | Destination |
| --- | --- |
| Ctrl+Shift+1 | My work |
| Ctrl+Shift+2 | Reviews |
| Ctrl+Shift+3 | Agents |
| Ctrl+Shift+4 | Checkouts |
| Ctrl+Shift+5 | Terminals |
| Ctrl+Shift+6 | Browser and interactive visuals |
| Ctrl+Shift+7 | Local chat, Pi coding sessions and video jobs |
| Ctrl+Shift+8 | Worktree cleanup preview |
| Ctrl+Shift+R | Deep review by link or number |
| Ctrl+Shift+Y | Watch #review-queue |
| Ctrl+Shift+P | Command palette |
| Ctrl+Shift+K | Space and session picker |

## Reviews

Select a PR and click **Deep review…**, or paste a GitHub URL or `owner/repo#123`. A missing owner defaults to `dueltech`. A bare number targets `dueltech/mono`. Press Enter or **Check PR**. GitHub must confirm an open, ready PR and a consistent author and viewer. The dialog shows the target, account and requested mode before you choose a model. Click a row or press its number. Esc cancels.

* Your PRs use formal `comment` mode. Other PRs request `approve`. The installed deep-review skill can downgrade the verdict based on validated findings.
* A `claude/` or `codex/` branch prefix moves the other provider to the top. Treat this as a hint about authorship. You always choose.
* The OpenAI choices use the newest visible Astra and Sol versions in the local Codex model cache. Without usable cache data the fallback is GPT-6.3 Astra. Claude Code resolves the `opus` and `fable` aliases. Access depends on the signed-in plan. Fable may use paid credits.
* **Watch #review-queue…** starts Codex. **Watch privately** reports here. **Watch and publish** requests formal GitHub reviews under the same authorship rules. Both ask Codex to read new Duel PR requests only, check roughly every three minutes while idle and leave Slack untouched. The watcher runs in its tab. Stop it there. If a local Codex agent already has the watcher tab name, the shortcut offers to focus it.

## My work

* Open an issue and select **Delegate** to implement and test locally in a dedicated worktree. The prompt leaves publication and Linear changes to you.
* **Post-release evidence** checks assigned released work and reports verification gaps.
* **Reconcile statuses** checks all assigned open issues. Review the proposed changes in the session before approving any updates. The agent is asked to recheck each issue and verify every approved status change.

These actions offer Codex and Claude Code with their normal model settings. Sweeps read current Linear data across all pages independently of board filters. The instructions guide interactive agents and inherit their normal permissions. No background service or scheduled job is installed.

## Agents

Search across providers, session names, branches, folders and spaces. Filter by status or use **Peek** and **Focus** on an individual session. The list puts blocked sessions first. **Done** is Herdr's unread completion signal and changes to **Idle** when seen. It says nothing about whether a task passed verification.

## Browser and interactive visuals

**Browser** opens [terminal-browser](https://github.com/zenbu-labs/terminal-browser) alongside the active local terminal, or in a local tab. Use Ctrl+L for the address bar and Ctrl+W to close a page. Ctrl-click a localhost URL or a local HTML file in a terminal to open it in a split. Other links keep the usual handler.

Ask a new Codex or Claude session to use **yorha-local** to create a standalone interactive HTML visual or inspect a page. Both agents can use `yorha show ./chart.html`, `yorha tabs` and `yorha action KEY ID snapshot`. The helper targets browsers in the calling Herdr tab. Browser windows share the local YoRHa browser profile. Use only trusted pages and files. The underlying browser has local automation access, so avoid sensitive logins. Use your usual browser extension when an existing signed-in profile is needed.

## Local delegation

**Local…** runs independently of the cloud agent settings. **My work → Plan locally** passes an issue identifier and title to local chat. The normal Delegate action is unchanged.

* `yorha chat qwen` or `yorha chat kimi` starts local chat. Use `/file PATH` to attach a small text file to the next question. Ask for a fenced HTML block and type `/preview` to open it as a sandboxed visual. Previews stay in the local data directory. Use `/reset` to clear the conversation.
* `yorha ask qwen "task"` or `yorha ask kimi < task.txt` delegates a one-shot text task. Input is capped at 12,000 characters. Shorter is better with the 8,192-token context. These are small quantisations of Qwen4 35B-A3B and Kimi Linear 48B Instruct. Check the results.
* `yorha pi kimi` or `yorha pi qwen "task"` starts [Pi](https://github.com/earendil-works/pi) in a Bubblewrap sandbox with only loopback networking, a private connection to llama.cpp and read-only access to the current project directory. Start in the intended folder. `yorha pi --edit qwen "task"` additionally permits writing in a clean, dedicated linked worktree. Pi gets no shell tool, host credentials from the environment, project extensions or MCP servers. Supply relevant project instructions in the task. Review the diff yourself.
* `yorha wan` and `yorha ltx` use the existing `Last-Click/animate` installation under the configured root. Use `--help` to pass a prompt, output, first frame, shape and frame count. LTX needs a first frame. Use a new MP4 filename.

The local tools share one GPU lock. Exit Pi to free the GPU. Chat and one-shot tasks release it after each answer. The model runtime uses local GGUF files and private Unix sockets. There is no paid API fallback.

### Project memory

Use `/save NOTE`, `/recall QUERY`, `/list` or `/forget ID` in chat, or `yorha memory save|recall|list|forget` with the same arguments. Only explicit saves persist. Chat and one-shot Pi tasks retrieve matching notes. Interactive Pi starts with up to four recent notes. All worktrees of a repo share its memory. Outside Git the current directory is the project. Project scope filters results. It does not enforce access control.

The local BGE embedding model runs on CPU. PostgreSQL uses a dedicated Docker volume and container, both called `yorha-memory`, with no network or published port. Only a local socket inside the container accepts connections. Docker users can read the data. Keep secrets out. Stopping the container retains notes. The next lookup starts it on demand.

### Worktree cleanup

**Checkouts → Clean up…** runs the scan in a local terminal. `yorha cleanup --list` is always read-only. Discovery uses Git registrations of repos directly under the configured root and its parent, including Claude, Codex and other agents’ worktrees. Eligibility requires a clean linked checkout with a HEAD reachable from the locally recorded origin default branch. The scan does not fetch. Squash merges may stay protected.

The scan checks locks, local operations, recent activity, reflogs, ignored and untracked files, hidden index entries, Herdr folders, terminal locations and visible local process paths. Some process paths are private. Check for open editors and inactive sessions yourself. Choose individual numbers and type `REMOVE` to confirm. Each checkout is rechecked before normal Git removal. Branches stay intact. No force, pruning or blanket deletion.

## Install or update

Tested with Herdr Desktop 0.1.21. Launch Herdr Desktop once to populate its stock files. Install Python 3.10+, GNU patch, Fish, Git, authenticated GitHub CLI, Codex and Claude Code. Enable deep-review in both CLIs, Slack in Codex and Linear in both. The My work board reads `LINEAR_API_KEY` from the environment or Fish. Keep credentials outside this checkout.

```sh
python3 install.py --duel-root /path/to/code/Duel --check
python3 install.py --duel-root /path/to/code/Duel
```

Pass `--channel-id` with the Slack channel ID to pin the watcher to that channel on each install. Otherwise it uses the name. Herdr's saved `yorha.defaultFolder` takes precedence over the initial folder. Keep task worktrees under the sibling `.codex/worktrees` directory. Use `HERDR_APP_HOME` to target another desktop profile.

The installer builds the five navigation mods from Herdr's local copies and `navigation.patch`, checks all six mods, then installs only changed files and merges the YoRHa bindings. A patch conflict stops installation before changes. The backup path is printed on each update. To roll back, restore the backed-up files to their corresponding paths and remove only the new files listed in that backup's `added-files.json`. For multiple updates, undo them newest first.

To match the desktop launchers, add `--codex-icon /usr/share/pixmaps/chatgpt.png --claude-icon /usr/share/pixmaps/claude-desktop.png` to the install command. This gives Codex the OpenAI knot on white and Claude Code the white starburst on orange. Either flag works independently. The installer copies the PNGs to Herdr’s personal icon folder under content-specific filenames so Herdr refreshes cached images. Later installs reuse the configured icons.

To put a local image behind boards and terminals, add `--wallpaper /path/to/art.jpg` once. The installer copies the JPEG or PNG into Herdr’s `backgrounds` folder and reuses it on later installs. Switch **Settings → Look → yorha options → Wallpaper** off to restore the solid layout. Navigation, selection and dialogs stay opaque either way.

The local artwork, machine-specific `local.js`, desktop state, generated SDK declarations, sessions and credentials stay outside version control.

### Local tools setup

For the local runtime use x86-64 Linux, a compatible NVIDIA driver for CUDA 12.8, around 45 GB of free disk, Node 22+, npm, Bubblewrap with user namespaces, a local Docker daemon, curl, tar and sha256sum. The pinned downloads include the [Qwen4 weights](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), [Kimi Linear weights](https://huggingface.co/bartowski/moonshotai_Kimi-Linear-48B-A3B-Instruct-GGUF), [BGE](https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf), llama.cpp, Pi and the terminal browser. The setup disables telemetry and update checks for this browser profile. Revisit pinned versions periodically.

```sh
bash local-runtime.sh
docker pull pgvector/pgvector:pg17
python3 install.py --duel-root /path/to/code/Duel --link-tools
~/.local/bin/yorha memory setup
```

Include the same channel flag as other installs. The runtime lives under `~/.local/share/herdr-yorha`. Video weights and the studio remain separate. The optional `--link-tools` flag links the CLI in `~/.local/bin` and the skill in both `~/.agents/skills/yorha-local` and `~/.claude/skills/yorha-local`. Remove only those links to undo that part. Fresh agent sessions discover the skill. A normal update reuses the existing runtime, symlinks and data.

## Check locally

```sh
python3 -m unittest discover -s tests
node --test tests/*.test.mjs
herdr-app check ~/.config/herdr-app/mods/yorha
herdr-app status
```

Use Node 22.12+ for tests. After installing, check the populated board and open the pickers in the live app. Herdr's static check only covers the initial render. Cancelling a picker should leave the current tab untouched.
