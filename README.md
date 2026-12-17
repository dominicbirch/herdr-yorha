# YoRHa for Herdr Desktop

A personal Linux layout for working across local checkouts, Linear and GitHub. Open the **YoRHa** layout in Herdr Desktop. The new task shortcuts start interactive sessions in the local Duel folder, even when a remote space is selected. Normal tabs still inherit the selected checkout.

| Key | Destination |
| --- | --- |
| Ctrl+Shift+1 | My work |
| Ctrl+Shift+2 | Reviews |
| Ctrl+Shift+3 | Agents |
| Ctrl+Shift+4 | Checkouts |
| Ctrl+Shift+5 | Terminals |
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

## Check locally

```sh
python3 -m unittest discover -s tests
node --test tests/*.test.mjs
herdr-app check ~/.config/herdr-app/mods/yorha
herdr-app status
```

Use Node 22.12+ for tests. After installing, check the populated board and open the pickers in the live app. Herdr's static check only covers the initial render. Cancelling a picker should leave the current tab untouched.
