# ctxforge

Use a separate profile for each way you work with Claude Code or Codex. Each profile
has a role prompt, a list of project files, work records and a session history.

## Get started

Install Python 3.10 or later and make sure `claude` or `codex` is available on your PATH.
The ctxforge integration for Claude Code has gone unmaintained for a long time.
Compatibility with recent Claude Code versions is unverified.

From the project directory, run

```bash
python -m pip install ctxforge
ctxforge init
```

Choose the response language, key files, profile name and CLI. Accept the launch prompt
to start immediately. To start again later, run `ctxforge run`.

With one profile, ctxforge selects it automatically. With several, choose from the menu
or pass the name directly, for example `ctxforge run reviewer`.

## Profiles and sessions

```bash
ctxforge profile create reviewer --desc "Code review" \
  --prompt "Review changes for regressions and missing tests." --files README.md
ctxforge profile edit reviewer
ctxforge ctx files reviewer
ctxforge run reviewer
```

Use `profile edit` to select the CLI, rename the profile, edit the description or role
prompt, and change automatic approval. When creating a profile, ctxforge uses the
project's legacy CLI selection or the only CLI detected at initialization, if available.

For a **new session**, ctxforge gives the CLI the role, language and paths of existing
context files to read. Work records take priority over key files. Use `C` to continue
the last saved session or `N` to start fresh.

Use `L` to choose a session saved by this profile. With Codex, `L` also works before
the profile has a history and lists sessions from the current working directory.
Use `LA` to browse interactive Codex sessions across projects. Inside either list,
use `N` and `P` to change pages, enter a displayed number to resume, or press Enter
to cancel. A successful resume saves the selected session to the current profile.

Choose **N** after changing the role or key files. Continuing reuses the previous
conversation and its original prompt.

## Project files

| Path | Purpose |
| --- | --- |
| `.ctxforge/project.toml` | Project details, detected CLIs and response language |
| `.ctxforge/profiles/<name>/profile.toml` | Role, CLI settings, injection order and key file paths relative to the project root |
| `journal.md` and `pitfalls.md` in each profile | Current work, open tasks and lessons learned |
| `usermemo.md` in each profile | User instructions that the AI may edit only on explicit request |
| `.session` and `sessions.json` in each profile | Current session ID and local history |

Edit `[key_files].paths` in the profile's TOML file to change its reading list.
Run `ctxforge ctx files reviewer` to check which files exist and how large they are.

## Commands

| Command | Purpose |
| --- | --- |
| `ctxforge init [PATH]` | Initialize a project or refresh its detected CLIs and language |
| `ctxforge run [PROFILE]` | Start or resume an interactive session |
| `ctxforge profile list` | List profiles |
| `ctxforge profile create NAME` | Create a profile with optional `--desc`, `--prompt` and `--files` |
| `ctxforge profile edit NAME` | Edit the profile interactively |
| `ctxforge profile show NAME` or `ctxforge ctx profile [PROFILE]` | Inspect a profile |
| `ctxforge ctx files [PROFILE]` | Inspect work records and key files |
| `ctxforge ctx update [PROFILE]` | Ask the profile's CLI to update work records and outdated key files |
| `ctxforge ctx compress [PROFILE]` | Ask the CLI to review and shorten the context |
| `ctxforge clean [PATH]` | Confirm removal of the project's `.ctxforge/` directory, generated commands and managed Claude memory hooks |

Use `--all` in place of a profile name with `ctx update` or `ctx compress` to process
every profile in sequence. In Claude Code, ctxforge also generates `/project:ctx-profile`,
`/project:ctx-files`, `/project:ctx-update` and `/project:ctx-compress` for the active profile.

## CLI credentials

After signing in through the native CLI, save a named snapshot. For example, to use
a Codex login named `work`, run

```bash
ctxforge cred capture work --cli codex
ctxforge cred list
ctxforge cred switch work --cli codex
ctxforge cred status
```

Use `--cli claude` for Claude Code. Omit the capture name to review the suggested name.
In `cred list`, **Current** marks a match with the live files and **Selected** marks
the last snapshot chosen by `switch`. Restart running CLI sessions after switching.

Snapshots live under `~/.ctxforge/credentials/` by default. The tracked files are
`~/.claude/.credentials.json`, `~/.claude.json` and `~/.codex/auth.json`.
Use `ctxforge cred remove NAME --cli codex` to remove an inactive snapshot or
`ctxforge cred clean` to clear managed snapshots. Both operations preserve live login files.

## License

MIT
