from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .artifacts import read_json
from .config import Config, ConfigError
from .errors import CreatorError
from .factory import build_adapters, build_llm, tool_status
from .pipeline import STAGE_NAMES, Pipeline
from .site import build_site

DEFAULT_CONFIG = "config/creator.yaml"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _config_path(args: argparse.Namespace) -> Path:
    return Path(args.config or os.environ.get("CREATOR_CONFIG") or DEFAULT_CONFIG)


def _load_config(args: argparse.Namespace, *, validate: bool = True) -> Config:
    return Config.load(_config_path(args), validate=validate)


def _runs_dir(config: Config, args: argparse.Namespace) -> Path:
    return Path(args.runs_dir) if getattr(args, "runs_dir", None) else config.project_root / "runs"


def _latest_run(runs_dir: Path) -> str | None:
    if not runs_dir.exists():
        return None
    runs = [path for path in runs_dir.iterdir() if path.is_dir() and (path / "run.json").exists()]
    return max(runs, key=lambda path: path.stat().st_mtime).name if runs else None


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.dir)
    config_path = target / "config" / "creator.yaml"
    if config_path.exists() and not args.force:
        print(f"{config_path} already exists (use --force to overwrite)")
        return 0
    config_path.parent.mkdir(parents=True, exist_ok=True)
    template = PROJECT_ROOT / "config" / "creator.example.yaml"
    config_path.write_text(template.read_text() if template.exists() else _minimal_config())
    for name in ("runs", "video", "memory", ".agents/skills"):
        (target / name).mkdir(parents=True, exist_ok=True)
    env_example = target / ".env.example"
    if not env_example.exists() and (PROJECT_ROOT / ".env.example").exists():
        env_example.write_text((PROJECT_ROOT / ".env.example").read_text())
    print(f"created {config_path}")
    print("next: fill in .env, run `creator-os doctor`, then `creator-os run --topic \"...\"`")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    config = _load_config(args)
    adapters = build_adapters(config)
    llm = None if args.offline else build_llm(config)
    pipeline = Pipeline(
        config=config,
        adapters=adapters,
        llm=llm,
        runs_dir=_runs_dir(config, args),
        dry_run=args.dry_run,
        offline=args.offline,
        strict=args.strict,
        force=args.force,
        from_stage=args.from_stage,
        until=args.until,
    )
    ctx = pipeline.run(args.topic, run_id=args.run_id)
    print(f"\nrun: {ctx.run.root}")
    print((ctx.run.root / "summary.md").read_text())
    if args.json:
        print(json.dumps(read_json(ctx.run.root / "run.json"), indent=2))
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    config = _load_config(args)
    runs_dir = _runs_dir(config, args)
    run_id = args.run or _latest_run(runs_dir)
    if not run_id:
        print("no runs found; run `creator-os run --topic \"...\"` first", file=sys.stderr)
        return 2
    state = read_json(runs_dir / run_id / "run.json") or {}
    topic = args.topic or state.get("topic")
    if not topic:
        print(f"run {run_id} has no topic", file=sys.stderr)
        return 2
    adapters = build_adapters(config)
    llm = None if args.offline else build_llm(config)
    pipeline = Pipeline(
        config=config,
        adapters=adapters,
        llm=llm,
        runs_dir=runs_dir,
        dry_run=args.dry_run,
        offline=args.offline,
        strict=args.strict,
        force=True,
        from_stage=args.stage,
        until=args.stage,
    )
    ctx = pipeline.run(topic, run_id=run_id)
    print(f"\nrun: {ctx.run.root}")
    print((ctx.run.root / "summary.md").read_text())
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    config = _load_config(args, validate=False)
    runs_dir = _runs_dir(config, args)
    run_id = args.run or _latest_run(runs_dir)
    if not run_id:
        print("no runs yet")
        return 0
    run_dir = runs_dir / run_id
    if args.json:
        print(json.dumps(read_json(run_dir / "run.json"), indent=2))
        return 0
    summary = run_dir / "summary.md"
    print(summary.read_text() if summary.exists() else f"run {run_id}: no summary")
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    config = _load_config(args, validate=False)
    runs_dir = _runs_dir(config, args)
    limits = config.get("limits") or {}
    try:
        count = build_site(
            runs_dir,
            Path(args.out),
            limits={str(key): value for key, value in limits.items()},
            run_ids=[args.run] if args.run else None,
        )
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(f"site: {args.out} ({count} run)")
    return 0


def cmd_channels(args: argparse.Namespace) -> int:
    config = _load_config(args, validate=False)
    adapters = build_adapters(config)
    if adapters.postiz is None:
        print("POSTIZ_API_KEY is not set", file=sys.stderr)
        return 2
    try:
        integrations = adapters.postiz.list_integrations()
    except CreatorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for item in integrations:
        print(f"{item.get('id')}  {item.get('platform') or item.get('providerIdentifier') or '?':<16} {item.get('name', '')}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    config = _load_config(args, validate=False)
    problems = config.problems()
    print("config:", config.path)
    for problem in problems:
        print(f"  ! {problem}")

    adapters = build_adapters(config)
    status = tool_status(adapters)
    print("\ntools:")
    for name, ok in status.items():
        print(f"  {'ok  ' if ok else 'MISS'} {name}")

    if status["last30days"] and args.probe:
        try:
            report = adapters.last30days.diagnose()
            sources = report.get("available_sources") or []
            print(f"  last30days sources: {', '.join(map(str, sources)) or 'none'}")
        except CreatorError as exc:
            print(f"  last30days diagnose failed: {exc}")

    required = set()
    for key in ("strategy.strategy_skills", "strategy.copy_skills", "strategy.video_skills"):
        required.update(str(item) for item in (config.get(key) or []))
    required.add("humanizer")
    installed = adapters.skills.scan()
    missing = sorted(name for name in required if name not in installed)
    print(f"\nskills: {len(installed)} installed")
    if missing:
        print(f"  MISS {', '.join(missing)}  -> run scripts/install_skills.sh")
    else:
        print("  all required skills found")

    if adapters.postiz is not None:
        try:
            integrations = adapters.postiz.list_integrations()
            print(f"\npostiz: {len(integrations)} channel(s)")
            for item in integrations:
                print(f"  {item.get('id')}  {item.get('platform') or '?'}")
        except CreatorError as exc:
            print(f"\npostiz: unreachable ({exc})")
    print(f"\nllm: {'configured' if config.api_key else 'not configured (deterministic mode)'}")
    return 1 if problems else 0


def _minimal_config() -> str:
    return """brand:
  name: "My Brand"
  audience: "Who this is for"
  voice: "Direct and specific."
platforms:
  - platform: x
    integration_id: "${POSTIZ_X_INTEGRATION_ID}"
publishing:
  type: draft
"""


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="path to creator.yaml")
    common.add_argument("--runs-dir", help="where run artifacts live")
    common.add_argument("--json", action="store_true", help="machine-readable output")

    parser = argparse.ArgumentParser(prog="creator-os", description="One connected content-creator agent.")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create config and directories")
    init.add_argument("--dir", default=".")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)

    run = sub.add_parser("run", help="run the full pipeline", parents=[common])
    run.add_argument("--topic", required=True)
    run.add_argument("--run-id", help="resume an existing run id")
    run.add_argument("--offline", action="store_true", help="no network, no LLM: fixtures and rules")
    run.add_argument("--dry-run", action="store_true", help="build payloads, never publish")
    run.add_argument("--strict", action="store_true", help="fail instead of falling back")
    run.add_argument("--force", action="store_true", help="rerun stages that already have artifacts")
    run.add_argument("--from", dest="from_stage", choices=STAGE_NAMES)
    run.add_argument("--until", choices=STAGE_NAMES)
    run.set_defaults(func=cmd_run)

    stage = sub.add_parser("stage", help="rerun one stage of an existing run", parents=[common])
    stage.add_argument("stage", choices=STAGE_NAMES)
    stage.add_argument("--run", help="run id (default: latest)")
    stage.add_argument("--topic", help="override the topic")
    stage.add_argument("--offline", action="store_true")
    stage.add_argument("--dry-run", action="store_true")
    stage.add_argument("--strict", action="store_true")
    stage.set_defaults(func=cmd_stage)

    status = sub.add_parser("status", help="show a run", parents=[common])
    status.add_argument("--run", help="run id (default: latest)")
    status.set_defaults(func=cmd_status)

    site = sub.add_parser("site", help="build a static dashboard from run artifacts", parents=[common])
    site.add_argument("--out", default="docs", help="output directory (default: docs)")
    site.add_argument("--run", help="only this run id")
    site.set_defaults(func=cmd_site)

    channels = sub.add_parser("channels", help="list Postiz channels", parents=[common])
    channels.set_defaults(func=cmd_channels)

    doctor = sub.add_parser("doctor", help="check tools, skills and channels", parents=[common])
    doctor.add_argument("--probe", action="store_true", help="run the last30days source diagnostic")
    doctor.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    except CreatorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
