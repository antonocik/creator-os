---
name: creator-os
description: >
  Run a content creator's full loop as one connected agent: research what people
  actually engaged with in the last 30 days, turn it into a brief and platform
  copy, strip AI writing tells, render a short video, schedule it with Postiz,
  then feed analytics back into the next run. Use when asked to make, plan,
  schedule, or automate social content, creator posts, short-form video, or a
  recurring content pipeline.
license: MIT
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, WebSearch, WebFetch
---

# Creator OS

One agent that connects five tools. Each tool keeps its own job; this skill owns
the handoffs, the artifacts, and the order.

```
last30days ──▶ marketingskills ──▶ humanizer ──▶ hyperframes ──▶ postiz
   research        brief + copy        de-AI text       MP4 + captions    schedule
       ▲                                                                    │
       └──────────────────── analytics → memory/learnings.jsonl ◀───────────┘
```

## The five tools

| Tool | Job | Invoked as |
|---|---|---|
| [last30days](https://github.com/mvanhorn/last30days-skill) | What real people engaged with in the last 30 days | `python .agents/skills/last30days-skill/skills/last30days/scripts/last30days.py "<topic>" --emit json` |
| [marketingskills](https://github.com/coreyhaines31/marketingskills) | Positioning, strategy, copy, platform rules | Skill docs read by the LLM prompt builder |
| [humanizer](https://github.com/blader/humanizer) | Remove AI writing tells without losing claims | Skill doc + deterministic `audit()` checks |
| [hyperframes](https://github.com/heygen-com/hyperframes) | HTML → MP4 video with captions | `npx hyperframes render <project> --output <file> --json` |
| [postiz](https://github.com/gitroomhq/postiz-app) | Schedule and publish to 30+ channels, read analytics | `POST /public/v1/posts`, `GET /public/v1/analytics/{id}` |

## Run it

```bash
scripts/install_skills.sh              # clone the four skill repos
creator-os init                        # config/creator.yaml + directories
creator-os doctor --probe              # tools, skills, channels
creator-os run --topic "AI agents for solo founders" --until publish
```

Stages run in order and each writes one JSON artifact under `runs/<run-id>/`.
Re-running the same run id reuses artifacts; pass `--force` to rerun.

| Stage | Artifact | What must be true before it runs |
|---|---|---|
| `research` | `research.json` | a topic |
| `strategy` | `brief.json` | at least one trend, or a fixture |
| `copy` | `copy.json` | brief has angle + key points |
| `humanize` | `humanized.json` | copy exists |
| `video` | `video.json` | humanized copy exists |
| `publish` | `schedule.json` | every platform has copy + a channel id |
| `analyze` | `analytics.json` | published posts with ids |

Stop anywhere: `--until copy`. Rerun one stage: `creator-os stage video --run <id>`.

## How to behave

1. **Research first.** Never invent a trend. If the research engine is missing,
   say so and stop, or run `--offline` and label the output as a fixture.
2. **One angle.** The brief picks the single strongest angle. Copy follows the
   brief, not the other way around.
3. **Claims are load-bearing.** Every number, name, and quote must trace to
   `research.json` or `brief.proof`. The humanizer keeps claims; it does not add them.
4. **Draft by default.** `publishing.type` is `draft`. Switch to `schedule` or
   `now` only with explicit human approval.
5. **Video is a plan until it renders.** `video.json` with `status: planned`
   means the agent still has to write `index.html` in the project directory,
   then run `creator-os stage video --run <id>`.
6. **Learn, don't guess.** `analyze` appends one line per platform to
   `memory/learnings.jsonl`; the strategist reads the last 12 lines next run.
7. **Report what actually happened.** Surface `run.json` warnings, failed
   platforms, and skipped stages. Never report success from a log line alone;
   check the artifact.

## Copy rules the agent must enforce

- Platform limits come from `config.limits`; the pipeline trims and warns.
- No `not just X, but Y`, one-line closers, staged openers, forced triads,
  dash spam, bold labels, or chatbot wrappers.
- Match `brand.sample` when it exists. The sample beats generic style rules.
- Banned words from `brand.banned_words` are checked in `humanize.audit`.

## Failure handling

| Symptom | Do this |
|---|---|
| `last30days not installed` | `scripts/install_skills.sh`, or `--offline` for a fixture run |
| `hyperframes CLI not found` | install Node 22.19+ and FFmpeg, then `npx hyperframes --help` |
| render skipped, `status: planned` | write `index.html` from `video/PROMPT.md`, rerun the video stage |
| `POSTIZ_API_KEY is not set` | `creator-os doctor`, fill `.env`, run `creator-os channels` |
| `unresolved environment variables` | the config references a missing env var; fix `.env` |
| platform `missing required settings` | add them under `platforms[].settings` in the config |

## Files this skill owns

```
SKILL.md                     this contract
config/creator.example.yaml  brand, platforms, limits, cadence
src/creator_os/              the pipeline (stages, adapters, CLI)
runs/<run-id>/               research, brief, copy, humanized, video, schedule, analytics
video/                       HyperFrames project (plan.json, PROMPT.md, index.html)
memory/learnings.jsonl       one line per platform per run
```
