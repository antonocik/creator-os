# AGENTS.md

Repository memory for agents working on Creator OS.

## What this repo is

One agent that composes five upstream projects into a content pipeline:
last30days (research) → marketingskills (brief + copy) → humanizer → hyperframes
(video) → postiz (publish) → analytics back into strategy.

## Commands

```bash
pip install -e .              # package + `creator-os` entry point
python -m pytest              # 63 tests, no network required
creator-os run --topic "..." --offline --dry-run   # end-to-end without keys
scripts/install_skills.sh     # clone the four skill repos into .agents/skills
creator-os doctor --probe     # tool, skill, config and channel check
```

## Architecture invariants

- Stage order is fixed in `src/creator_os/pipeline.py` (`STAGES`). Do not reorder
  without updating `SKILL.md` and the artifact table in `README.md`.
- Stage name ≠ artifact name for four stages. `STAGE_ARTIFACTS` is the single
  source of truth: strategy→brief, humanize→humanized, publish→schedule,
  analyze→analytics. Cache checks use the artifact name.
- Stages receive a `RunContext` and write exactly one JSON artifact. They never
  read another stage's file directly; use `ctx.read(<artifact>)`.
- `publish` is per-platform so a retry cannot double-post the others. It hashes
  `platform + title + content` and skips unchanged posts unless `ctx.force`.
- `analyze` always reruns (metrics change) but dedupes `memory/learnings.jsonl`
  by `(run_id, platform)`.
- Publishing defaults to `draft`. Never change the default to `now`.
- Failures degrade unless `--strict`: missing last30days → fixture, missing LLM →
  deterministic copy, missing render → `video.status = planned`. Always append a
  warning to `ctx.warnings` when degrading.

## External contracts

- last30days: `python <skill>/scripts/last30days.py <topic> --emit json --output <file>`.
  Output shape has changed across versions; `normalize_report()` accepts the
  common shapes. Add new shapes there, not in the stage.
- hyperframes: `npx hyperframes render <dir> --output <file> --quality <q> --format <f> --json`.
  Success must be verified by the file existing, not by the JSON alone.
- postiz: `POST /public/v1/posts` with `posts[].integration.id`, `value[].content`,
  `value[].image[]`, `settings.__type`. Required settings are validated before
  the request in `build_settings()`.
- Postiz fetches media by public URL, so `video.media_base_url` is required to
  attach a render.

## Conventions

- Python 3.11+, stdlib first: `urllib` for HTTP, `subprocess` for CLIs, `zoneinfo`
  for slots. Only runtime dependency is PyYAML.
- Tests exercise real subprocess and HTTP paths with fake executables and a local
  `ThreadingHTTPServer`. Do not replace those with mock libraries.
- Config values are expanded from `${VAR}`; unresolved variables must fail
  validation with the dotted path.
- Docs are in Indonesian (`README.md`); code, docstrings and `SKILL.md` are English.

## Automation plugin

`plugins/creator-automation` runs the pipeline from OpenHands automations with
`entrypoint.runner: "script"` (no agent conversation). Modes: `health`,
`pipeline_light`, `pipeline_full`, selected through the plugin config. The plugin
is fetched from `github:antonocik/creator-os` at `plugins/creator-automation`, so
push a change there before creating or updating an automation that uses it.
