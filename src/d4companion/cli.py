from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from d4companion.builds import audit_character, import_build, load_build_profile
from d4companion.paths import get_builds_dir
from d4companion.pipeline import TooltipScanner
from d4companion.state import GearLedger

_DEFAULT_BUILDS_DIR = get_builds_dir()


def _cmd_import_build(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion import-build",
        description="Import a Maxroll/Mobalytics/D4Builds URL, JSON/YAML file, or pasted build text into builds/.",
    )
    parser.add_argument("source", help="Planner URL, path to text/JSON/YAML file, or '-' to read pasted text from stdin.")
    parser.add_argument("--builds-dir", type=Path, default=_DEFAULT_BUILDS_DIR)
    parser.add_argument("--name", default=None, help="Optional override build name.")
    args = parser.parse_args(argv)

    src = sys.stdin.read() if args.source == "-" else args.source
    res = import_build(src, builds_dir=args.builds_dir, override_name=args.name)
    if not res.success or res.profile is None:
        print(f"ERROR: {res.error}", file=sys.stderr)
        return 1
    print(f"Imported '{res.profile.name}' ({res.profile.class_name}, {len(res.profile.slots)} slots)")
    print(f"Saved to: {res.output_path}")
    for w in res.warnings:
        print(f"  Warning: {w}")
    return 0


def _cmd_audit(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion audit",
        description="Audit saved equipped gear in character_gear.json against a build profile.",
    )
    parser.add_argument("--build", type=Path, required=True, help="Path to YAML/JSON build profile.")
    parser.add_argument("--stage", default=None, help="Optional build stage (starter / ancestral / endgame).")
    parser.add_argument("--ledger", type=Path, default=None, help="Optional path to character_gear.json.")
    parser.add_argument(
        "--owns-dlc",
        action="store_true",
        help="Enable expansion DLC recommendations (Vessel of Hatred Runewords, etc.).",
    )
    args = parser.parse_args(argv)

    profile = load_build_profile(args.build, stage=args.stage)
    ledger = GearLedger(args.ledger) if args.ledger else GearLedger()
    report = audit_character(profile, ledger, owns_dlc=args.owns_dlc)
    print(report.format_text())
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "import-build":
        return _cmd_import_build(raw_argv[1:])
    if raw_argv and raw_argv[0] == "audit":
        return _cmd_audit(raw_argv[1:])

    parser = argparse.ArgumentParser(
        prog="d4companion",
        description="Scan a Diablo IV screenshot or cropped tooltip and optionally evaluate against a build profile.",
    )
    parser.add_argument("image", type=Path, help="Path to full-screen screenshot or cropped tooltip.")
    parser.add_argument(
        "--build",
        type=Path,
        default=None,
        help="Optional path to a YAML/JSON build profile to evaluate the scanned item against.",
    )
    parser.add_argument(
        "--stage",
        default=None,
        help="Optional progression stage (e.g. starter, ancestral, endgame).",
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=None,
        help="Optional GearLedger JSON path to record equipped items and compare new drops.",
    )
    parser.add_argument(
        "--engine",
        choices=("winrt", "rapidocr"),
        default="winrt",
        help="OCR backend to use (default: winrt).",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "fullscreen", "cropped"),
        default="auto",
        help="Tooltip detection mode (default: auto).",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Force JSON output even when --build is provided.",
    )
    parser.add_argument(
        "--owns-dlc",
        action="store_true",
        help="Keep expansion DLC Runeword recommendations instead of substituting Base-Game Gems.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write JSON output.",
    )
    args = parser.parse_args(raw_argv)

    build_profile = load_build_profile(args.build, stage=args.stage) if args.build else None
    ledger = GearLedger(args.ledger) if args.ledger else None
    scanner = TooltipScanner(engine=args.engine, build=build_profile, ledger=ledger, owns_dlc=args.owns_dlc)
    res = scanner.scan_file(args.image, mode=args.mode)
    if not res.found or not res.items:
        print(f"ERROR: {res.error or 'Tooltip not found.'}", file=sys.stderr)
        return 1

    # Human-readable summary when --build is supplied without --json/--output
    if build_profile is not None and not args.as_json and args.output is None:
        if res.is_compare_view and res.comparison is not None:
            print(f"=== COMPARE VIEW: {res.comparison.status} — {res.comparison.summary} ===")
            for d in res.comparison.deltas:
                print(f"  * {d}")
            print()
        for ev in res.evaluations:
            print(ev.format_summary())
            print(f"  (scan time: {res.total_ms:.1f} ms via {res.ocr_engine})\n")
        return 0

    if len(res.items) == 1:
        payload = (
            {"item": res.items[0].to_dict(), "evaluation": res.evaluations[0].to_dict()}
            if res.evaluations
            else res.items[0].to_dict()
        )
    else:
        payload = {
            "is_compare_view": res.is_compare_view,
            "comparison": res.comparison.__dict__ if res.comparison else None,
            "tooltips": [
                {"item": it.to_dict(), "evaluation": ev.to_dict()}
                if res.evaluations
                else it.to_dict()
                for it, ev in (
                    zip(res.items, res.evaluations)
                    if res.evaluations
                    else ((it, None) for it in res.items)
                )
            ],
        }

    out_text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(out_text + "\n", encoding="utf-8")
    else:
        print(out_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
