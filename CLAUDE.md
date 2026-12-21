# CLAUDE.md

Guidance for Claude sessions developing MCPymol in this repository.

## What this repository is

A personal fork of `chemrich/MCPymol`, maintained by one person, developed
with Claude sessions in the cloud. It is **independent of upstream**:

- Never sync from, open PRs against, or file issues on `chemrich/MCPymol`.
  When GitHub suggests the upstream repository as a PR base, change it to
  `ezekwyan/MCPymol`.
- `CONTRIBUTING.md` still describes upstream's process (CI-gated merges,
  `gh pr merge --auto`, Dependabot auto-merge). Where it disagrees with this
  file, **this file wins**. Its technical sections (hooks, bridge protocol,
  test layout) remain accurate.
- GitHub Actions is deliberately off in this fork. No CI runs on push or PR:
  the checks below are run by the session itself, before every push.

## Branches and permissions

```
feature/<topic>  ──►  dev  ──PR──►  main
```

- `main`: stable. The user's installation tracks it. Protected; changes land
  only through a pull request **from `dev`**, which the user merges.
- `dev`: integration and test branch. The user installs it on Windows to test
  before anything reaches `main`.
- `feature/<topic>`: one per change, branched from `dev`, short-lived.

| Action | Claude may |
| --- | --- |
| Commit and push to a `feature/*` branch | without asking |
| Merge a `feature/*` branch into `dev` | only after the user's OK |
| Open the PR `dev` → `main` | only after the user's OK |
| Merge into `main` | never; the user merges the PR |
| Force-push or rewrite `dev` or `main` | never |
| Delete a branch | after the user's OK, once it is merged |

A PR to `main` is ready only after the user has tested `dev` manually on
Windows (Claude Code or Claude Desktop). Automated checks are necessary, not
sufficient. Ask the user to run that test; do not assume it.

## Every change

- Run before each push, and report failures with their output:
  ```bash
  uv run ruff check src tests && uv run ruff format --check src tests
  uv run mypy src
  uv run pytest -q
  ```
- Run the live suite (below) when a change touches anything that talks to
  PyMOL: the plugin, the bridge, a tool's `send_request` calls. The mocked
  suite checks what is sent, not whether PyMOL accepts it.
- Add a test for every fix. Add an entry under `## [Unreleased]` in
  `CHANGELOG.md`. Record a defect that is diagnosed but not fixed in
  `KNOWN-ISSUES.md`.
- Bump the version **only** in the PR from `dev` to `main`: set `version` in
  `pyproject.toml`, run `uv lock`, and turn `[Unreleased]` into a dated
  section. Breaking changes raise the major version.

## Language

Code, comments, commit messages, docs and PR texts: English, as in the rest of
the repository. Conversation with the user: German, written with "ss" instead
of "ß" (Swiss spelling).

## Architecture: what is easy to get wrong

Two processes on the same machine. `src/mcpymol/plugin.py` runs **inside
PyMOL** (PyMOL's own Python, ≥ 3.10, no third-party imports) and listens on
TCP 9876. Everything else is the MCP bridge (Python ≥ 3.11), launched by the
client. They exchange files through the filesystem, so they cannot be split
across machines. A change to `plugin.py` takes effect only after PyMOL is
restarted; tell the user when one needs it.

- **Failures are `mcpymol.failure.Failure`.** A tool that could not do what it
  was asked returns `Failure(text)`, a `str` subclass; the wrapper in
  `app.py` raises it as `ToolError`, so the client sees `isError: true`.
  Return a plain `str` only for success. Wrap the finished text: an f-string
  drops the mark, `+` keeps it.
- **Toolset groups** (`app.py`): `core` is always registered; `primitives`
  (one-per-`pymol.cmd` wrappers outside `CORE_PRIMITIVES`) and `cryoem`
  (`mcpymol.wiggles`) are opt-in via `MCPYMOL_TOOLSET`. A new tool in
  `primitives.py` is hidden by default unless added to `CORE_PRIMITIVES`.
  The test suite runs with `MCPYMOL_TOOLSET=full` (set in `tests/conftest.py`);
  `tests/test_toolset.py` covers the default.
- **New tools** need: an annotation-set entry in `app.py` where it applies,
  a re-export in `server.py` and its `__all__`, a mention in `README.md` and
  in `.claude/skills/mcpymol-guide/SKILL.md` (`tests/test_docs.py` enforces
  both, and that every `MCPYMOL_*` variable is in the README).
- **Mock `send_request` on the module under test**, e.g.
  `mcpymol.views.send_request`, never on the `mcpymol.server` facade.
- `.claude/skills/mcpymol-guide/SKILL.md` is for agents that *use* MCPymol.
  Keep it in step with tool changes; it is not developer guidance.

## Running the live suite in a cloud session

```bash
apt-get install -y libopengl0          # pymeshlab, for the print extra
uv sync --all-extras --all-groups
uv venv /tmp/pm --python 3.12 && VIRTUAL_ENV=/tmp/pm uv pip install pymol-open-source-whl
MCPYMOL_PORT=9898 /tmp/pm/bin/python -m pymol -ckqK src/mcpymol/plugin.py &
MCPYMOL_TEST_PORT=9898 uv run --extra print pytest -m live -q
```

The live suite clears the session it reaches, so it runs only against
`MCPYMOL_TEST_PORT`. Fetch tests need `files.rcsb.org`, `data.rcsb.org`,
`files.wwpdb.org`, `files-versioned.wwpdb.org` and `alphafold.ebi.ac.uk`; the
cloud environment "mcpymol" allows them. Three tests need a GUI PyMOL or macOS
and are skipped headless. `pytest -m longrun` is Windows-only and cannot run
in the cloud. Stop the PyMOL you started when done.

## The user's environment

Windows is not supported upstream (CI there is Ubuntu-only); bugs seen only
here can be Windows-specific. Keep paths generic (`$env:...`), not tied to the
account name: this repository is public.

- PyMOL: open-source, from conda-forge, embedded Python 3.10.
- Clients: Claude Code (PowerShell) and Claude Desktop from the Microsoft
  Store. The Store build does not read `%APPDATA%\Claude`; a config was found
  under `$env:LOCALAPPDATA\Claude-Data\<package>\claude_desktop_config.json`
  (not yet confirmed to be the one the app reads).
- Installation, from Git with `uv tool`, never from PyPI (PyPI has upstream's
  1.6.0). To test `dev`, give the user these PowerShell commands:
  ```bash
  uv tool install --force "mcpymol[print] @ git+https://github.com/ezekwyan/MCPymol@dev"
  mcpymol --install-plugin
  ```
  then restart PyMOL and the client. The installed commit is in
  `$env:APPDATA\uv\tools\mcpymol\Lib\site-packages\mcpymol-*.dist-info\direct_url.json`
  (`vcs_info.commit_id`); the version number does not distinguish branches.
  After the test, the user switches back with `@main`.
- Main uses: **visualisation and analysis** (`*_view` presets, `*_report`
  tools, `render`). Weigh changes by their effect there; the 3D-print and
  cryo-EM tools are secondary.
