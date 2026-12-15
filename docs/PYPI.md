# ctxforge

Give Claude Code or Codex a project-specific role, reading list and work records.
Switch between profiles to keep development and review sessions separate.

## Quick start

Use Python 3.10 or later with `claude` or `codex` on your PATH.
The ctxforge integration for Claude Code has gone unmaintained for a long time.
Compatibility with recent Claude Code versions is unverified.

Run these commands from the project directory.

```bash
python -m pip install ctxforge
ctxforge init
```

Choose your files and CLI, then accept the offer to launch. On your next visit,
run `ctxforge run` to continue or start fresh. If you have multiple profiles,
pass a name or choose one interactively.

```bash
ctxforge profile list
ctxforge ctx files
ctxforge run
```

Profiles and local session history live in `.ctxforge/`. See the
[usage guide](https://github.com/lijihangmk2/ContextForge#readme) for profile editing,
context maintenance and credential management.

## License

MIT
