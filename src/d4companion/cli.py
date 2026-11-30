from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from d4companion.builds import load_build_profile
from d4companion.pipeline import TooltipScanner


def main(argv: list[str] | None = None) -> int:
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
        "--output",
        type=Path,
        default=None,
        help="Optional path to write JSON output.",
    )
    args = parser.parse_args(argv)

    build_profile = load_build_profile(args.build) if args.build else None
    scanner = TooltipScanner(engine=args.engine, build=build_profile)
    res = scanner.scan_file(args.image, mode=args.mode)
    if not res.found or not res.items:
        print(f"ERROR: {res.error or 'Tooltip not found.'}", file=sys.stderr)
        return 1

    # Human-readable summary when --build is supplied without --json/--output
    if build_profile is not None and not args.as_json and args.output is None:
        for ev in res.evaluations:
            print(ev.format_summary())
            print(f"  (scan time: {res.total_ms:.1f} ms via {res.ocr_engine})")
        return 0

    if len(res.items) == 1:
        payload = (
            {"item": res.items[0].to_dict(), "evaluation": res.evaluations[0].to_dict()}
            if res.evaluations
            else res.items[0].to_dict()
        )
    else:
        payload = {
            "tooltips": [
                {"item": it.to_dict(), "evaluation": ev.to_dict()}
                if res.evaluations
                else it.to_dict()
                for it, ev in (
                    zip(res.items, res.evaluations)
                    if res.evaluations
                    else ((it, None) for it in res.items)
                )
            ]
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
