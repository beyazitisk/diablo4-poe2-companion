from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from d4companion.builds import (
    audit_character,
    check_torment_caps,
    export_d4lf_yaml,
    export_filter_checklist,
    import_build,
    load_build_profile,
)
from d4companion.data import DlcConfig, analyze_build_dlc_gaps
from d4companion.live import (
    DEFAULT_BRIDGE_PORT,
    fetch_world_event_status,
    generate_bookmarklet_js,
)
from d4companion.ocr import create_ocr_backend
from d4companion.parsing import scan_character_stats_image
from d4companion.paths import get_builds_dir, get_poe2_builds_dir
from d4companion.pipeline import TooltipScanner
from d4companion.poe2 import (
    Poe2EconomyStore,
    Poe2GearLedger,
    build_tablet_or_relic_regex,
    build_vendor_sniper_regex,
    build_waystone_regex,
    discover_poe2_builds,
    evaluate_poe2_item,
    export_poe2_loot_filter,
    export_to_ggg_build_file,
    generate_poe2_loot_filter,
    import_poe2_build,
    load_poe2_build,
    parse_poe2_clipboard,
    simulate_poe2_craft,
    sync_pob2_character_to_companion,
)
from d4companion.state import CodexTracker, GearLedger, ProgressStore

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


def _dlc_from_args(args: argparse.Namespace) -> DlcConfig:
    if getattr(args, "owns_dlc", False):
        return DlcConfig(vessel_of_hatred=True, lord_of_hatred=True)
    return DlcConfig(
        vessel_of_hatred=bool(getattr(args, "voh", False)),
        lord_of_hatred=bool(getattr(args, "loh", False)),
    )


def _cmd_audit(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion audit",
        description="Audit saved equipped gear in character_gear.json against a build profile.",
    )
    parser.add_argument("--build", type=Path, required=True, help="Path to YAML/JSON build profile.")
    parser.add_argument("--stage", default=None, help="Optional build stage (starter / ancestral / endgame).")
    parser.add_argument("--ledger", type=Path, default=None, help="Optional path to character_gear.json.")
    parser.add_argument("--character", default="Default", help="Character profile name (default: Default).")
    parser.add_argument("--voh", action="store_true", help="Enable Vessel of Hatred DLC features.")
    parser.add_argument("--loh", action="store_true", help="Enable Lord of Hatred DLC features.")
    parser.add_argument("--owns-dlc", action="store_true", help="Enable all expansion DLC recommendations.")
    parser.add_argument("--lang", choices=("en", "tr"), default="en", help="Coach language (en or tr).")
    args = parser.parse_args(argv)

    profile = load_build_profile(args.build, stage=args.stage)
    ledger = GearLedger(args.ledger) if args.ledger else GearLedger()
    report = audit_character(
        profile,
        ledger,
        dlc_config=_dlc_from_args(args),
        lang=args.lang,
        character=args.character,
    )
    print(report.format_text())
    return 0


def _cmd_dlc_guide(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion dlc-guide",
        description="Show No-DLC Base-Game alternatives (Skills, Gear, Runes, Farm, Buffs, Affix Mods, Trading) for a build.",
    )
    parser.add_argument("--build", type=Path, required=True, help="Path to YAML/JSON build profile.")
    parser.add_argument("--voh", action="store_true", help="Mark Vessel of Hatred as owned.")
    parser.add_argument("--loh", action="store_true", help="Mark Lord of Hatred as owned.")
    parser.add_argument("--owns-dlc", action="store_true", help="Mark all DLCs as owned.")
    parser.add_argument("--lang", choices=("en", "tr"), default="en", help="Language (en or tr).")
    args = parser.parse_args(argv)

    profile = load_build_profile(args.build)
    dlc_cfg = _dlc_from_args(args)
    audit = analyze_build_dlc_gaps(profile, dlc_cfg, lang=args.lang)
    print(f"=== {profile.name} ({profile.class_name}) | {dlc_cfg.label(args.lang)} ===")
    if audit.build_specific:
        print("\nBuild-Specific DLC Items / Skills / Runes:")
        for adv in audit.build_specific:
            status = "OWNED" if adv.is_owned else "NO-DLC ALT"
            print(f"  * [{status}] {adv.title}\n      -> {adv.alternative}")
    print("\nSystem Alternatives (Farming / Buffing / Affix Mod / Trading):")
    for sg in audit.system_guides:
        status = "OWNED" if sg.is_owned else "BASE ALT"
        print(f"  * [{sg.category.upper()} | {status}] {sg.title}\n      -> {sg.alternative}")
    return 0


def _cmd_export_filter(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion export-filter",
        description="Export a build profile to a loot filter checklist or d4lf YAML file.",
    )
    parser.add_argument("--build", type=Path, required=True, help="Path to YAML/JSON build profile.")
    parser.add_argument("--format", choices=("checklist", "d4lf"), default="checklist")
    parser.add_argument("--voh", action="store_true")
    parser.add_argument("--loh", action="store_true")
    parser.add_argument("--owns-dlc", action="store_true")
    parser.add_argument("--lang", choices=("en", "tr"), default="en")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    profile = load_build_profile(args.build)
    dlc_cfg = _dlc_from_args(args)
    text = (
        export_d4lf_yaml(profile, dlc_cfg)
        if args.format == "d4lf"
        else export_filter_checklist(profile, dlc_cfg, lang=args.lang)
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Exported {args.format} filter to: {args.output}")
    else:
        print(text)
    return 0


def _cmd_events(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion events",
        description="Show current Diablo IV Helltide, World Boss & Legion timers.",
    )
    parser.add_argument("--lang", choices=("en", "tr"), default="en")
    parser.add_argument("--offline", action="store_true", help="Use local clock only (no network).")
    args = parser.parse_args(argv)
    st = fetch_world_event_status(allow_network=not args.offline)
    print(st.format_short(lang=args.lang))
    return 0


def _cmd_scan_stats(argv: list[str]) -> int:
    import cv2

    parser = argparse.ArgumentParser(
        prog="d4companion scan-stats",
        description="OCR a Diablo IV Character Stats ('C' -> Stats & Materials) screenshot and check Torment caps.",
    )
    parser.add_argument("image", type=Path, help="Path to Character Stats screenshot.")
    parser.add_argument("--tier", type=int, choices=(0, 1, 2, 3, 4), default=1, help="Torment tier (0-4).")
    parser.add_argument("--engine", choices=("winrt", "rapidocr"), default="winrt")
    parser.add_argument("--lang", choices=("en", "tr"), default="en")
    parser.add_argument("--json", dest="as_json", action="store_true")
    args = parser.parse_args(argv)

    img = cv2.imread(str(args.image))
    if img is None:
        print(f"ERROR: Could not read image: {args.image}", file=sys.stderr)
        return 1

    backend = create_ocr_backend(args.engine)
    snap = scan_character_stats_image(img, backend)
    rep = check_torment_caps(
        args.tier,
        snap.armor if snap.armor is not None else 0,
        snap.resistances,
        already_penalized=True,
        lang=args.lang,
    )
    if args.as_json:
        print(json.dumps({"stats": snap.to_dict(), "torment_tier": rep.torment_tier, "armor_deficit": rep.armor_deficit, "recommendations": rep.recommendations}, indent=2, ensure_ascii=False))
        return 0

    print(snap.format_summary(lang=args.lang))
    print()
    for r in rep.recommendations:
        print(f"  * {r}")
    return 0


def _cmd_bookmarklet(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion bookmarklet",
        description="Print the 1-Click Browser Bookmarklet JavaScript URL for local build import (D4 & PoE 2).",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    args = parser.parse_args(argv)
    print(generate_bookmarklet_js(args.port))
    return 0


def _cmd_poe2_eval(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-eval",
        description="Evaluate a Path of Exile 2 Ctrl+C / Ctrl+Alt+C item text file (or '-' for stdin).",
    )
    parser.add_argument("source", help="Path to saved PoE 2 item text file, or '-' for stdin.")
    parser.add_argument("--build", type=Path, default=None, help="Path to PoE 2 YAML build profile.")
    parser.add_argument("--league", default="Standard", help="PoE 2 Trade league name (default: Standard).")
    parser.add_argument("--lang", choices=("en", "tr"), default="en")
    parser.add_argument("--json", dest="as_json", action="store_true")
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.source == "-" else Path(args.source).read_text(encoding="utf-8")
    item = parse_poe2_clipboard(raw)
    if args.build is not None:
        build = load_poe2_build(args.build)
    else:
        found = discover_poe2_builds(get_poe2_builds_dir())
        build = found[0][1] if found else None
    ev = evaluate_poe2_item(item, build=build, lang=args.lang, league=args.league)
    if args.as_json:
        print(
            json.dumps(
                {
                    "verdict": ev.verdict,
                    "score": ev.score,
                    "headline": ev.headline,
                    "item": item.to_dict(),
                    "matched_mods": [
                        {
                            "raw_text": mm.mod.raw_text,
                            "canonical_key": mm.mod.canonical_key,
                            "matched": mm.matched,
                            "priority": mm.priority,
                            "tier": mm.mod.tier,
                        }
                        for mm in ev.matched_mods
                    ],
                    "trade_alert": ev.trade_alert.__dict__ if ev.trade_alert else None,
                    "alt_match_label": ev.alt_match_label,
                    "waystone_report": ev.waystone_report.__dict__ if ev.waystone_report else None,
                    "craft_steps": [s.__dict__ for s in ev.craft_steps],
                    "salvage_tip": ev.salvage_tip,
                    "slot_target_summary": ev.slot_target_summary,
                    "reasons": list(ev.reasons),
                    "trade_search_url": ev.trade_search_url,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    print(f"[{ev.verdict}] {item.name} ({item.base_type or item.item_class}) — {ev.headline}")
    if ev.trade_alert:
        print(f"  * {ev.trade_alert.headline}: {ev.trade_alert.reason}")
    if ev.alt_match_label:
        print(f"  * {ev.alt_match_label}")
    if ev.next_craft_step:
        print(f"  * Craft [{ev.next_craft_step.action}]: {ev.next_craft_step.instruction}")
    if ev.waystone_report:
        print(f"  * {ev.waystone_report.summary}")
        for dm in ev.waystone_report.dangerous_mods:
            print(f"    ! {dm}")
    if ev.trade_search_url:
        print(f"  * Trade: {ev.trade_search_url}")
    return 0


def _cmd_poe2_import(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-import",
        description="Import a PoE 2 build from PoB2 code, pobb.in URL, GGG .build JSON, or pasted guide text.",
    )
    parser.add_argument("source", help="PoB2 code, pobb.in URL, .build/.xml/.txt file path, or '-' for stdin.")
    parser.add_argument("--builds-dir", type=Path, default=get_poe2_builds_dir())
    parser.add_argument("--name", default=None)
    args = parser.parse_args(argv)

    src = sys.stdin.read() if args.source == "-" else args.source
    res = import_poe2_build(src, builds_dir=args.builds_dir, override_name=args.name)
    if not res.success or res.profile is None:
        print(f"ERROR: {res.error}", file=sys.stderr)
        return 1
    print(
        f"Imported PoE 2 build '{res.profile.name}' ({res.profile.class_name}/{res.profile.ascendancy}, "
        f"{len(res.profile.slots)} slots, {len(res.profile.skill_groups)} skill groups)"
    )
    print(f"Saved to: {res.output_path}")
    for w in res.warnings:
        print(f"  Warning: {w}")
    return 0


def _cmd_poe2_export(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-export",
        description="Export a saved PoE 2 YAML build profile into an official PoE 2 BuildPlanner .build JSON file.",
    )
    parser.add_argument("--build", type=Path, required=True, help="Path to PoE 2 YAML build profile.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Optional output directory (defaults to PoE 2 BuildPlanner folder).")
    args = parser.parse_args(argv)

    prof = load_poe2_build(args.build)
    out = export_to_ggg_build_file(prof, out_dir=args.out_dir)
    print(f"Exported '{prof.name}' to: {out}")
    return 0


def _cmd_poe2_filter(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-filter",
        description="Generate a build-aware Path of Exile 2 native .filter file into Documents/My Games/Path of Exile 2.",
    )
    parser.add_argument("--build", type=Path, default=None, help="Optional PoE 2 YAML build profile path.")
    parser.add_argument(
        "--strictness",
        choices=("leveling", "maps", "endgame"),
        default="maps",
        help="Filter strictness preset (default: maps).",
    )
    parser.add_argument(
        "--no-salvage-bench",
        action="store_true",
        help="Disable Salvage Bench (socket/quality) highlight rules.",
    )
    parser.add_argument("--out-dir", type=Path, default=None, help="Optional output directory.")
    parser.add_argument("--filename", default=None, help="Optional output filename (.filter appended if omitted).")
    parser.add_argument("--stdout", action="store_true", help="Print the generated .filter text to stdout instead of writing a file.")
    args = parser.parse_args(argv)

    prof = load_poe2_build(args.build) if args.build else None
    if args.stdout:
        text, _summary = generate_poe2_loot_filter(
            prof,
            strictness=args.strictness,
            include_salvage_bench=not args.no_salvage_bench,
        )
        print(text)
        return 0
    out_path, summary = export_poe2_loot_filter(
        prof,
        strictness=args.strictness,
        include_salvage_bench=not args.no_salvage_bench,
        out_dir=args.out_dir,
        filename=args.filename,
    )
    print(
        f"Generated PoE 2 loot filter for '{summary.build_name}' ({summary.strictness}, "
        f"{summary.rule_blocks_count} rules, {summary.target_bases_count} target bases)"
    )
    print(f"Saved to: {out_path}")
    print("In PoE 2: Options -> Game -> Item Filter -> Select & Reload")
    return 0


def _cmd_poe2_sync_pob2(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-sync-pob2",
        description="Sync equipped PoE 2 gear and survival stats from a PoB2 code, pobb.in URL, or XML into Poe2GearLedger.",
    )
    parser.add_argument("source", help="PoB2 share code, pobb.in URL, XML file path, or '-' for stdin.")
    parser.add_argument("--build", type=Path, default=None, help="Optional PoE 2 YAML build profile path.")
    parser.add_argument("--ledger", type=Path, default=None, help="Optional Poe2GearLedger JSON path.")
    parser.add_argument("--progress", type=Path, default=None, help="Optional ProgressStore JSON path.")
    parser.add_argument("--character", default="Default", help="Character name (default: Default).")
    args = parser.parse_args(argv)

    src = sys.stdin.read() if args.source == "-" else args.source
    prof = load_poe2_build(args.build) if args.build else None
    ledger = Poe2GearLedger(args.ledger) if args.ledger else Poe2GearLedger()
    progress = ProgressStore(args.progress) if args.progress else ProgressStore()
    res = sync_pob2_character_to_companion(
        src,
        build=prof,
        ledger=ledger,
        progress=progress,
        character=args.character,
    )
    if not res.success:
        print(f"ERROR: {res.error}", file=sys.stderr)
        return 1
    print(
        f"Synced PoE 2 character '{res.character_name}' ({res.class_name}/{res.ascendancy or 'Base'} Lv.{res.level}): "
        f"{res.equipped_synced} equipped items, {len(res.survival_stats)} survival stats."
    )
    return 0


def _cmd_poe2_regex(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-regex",
        description="Generate a <=250-char PoE 2 Stash/Vendor/Waystone/Tablet/Relic search regex.",
    )
    parser.add_argument("--mode", choices=("waystone", "vendor", "tablet", "relic"), default="waystone")
    parser.add_argument("--build", type=Path, default=None, help="Optional PoE 2 YAML build profile.")
    parser.add_argument("--min-tier", type=int, default=15, help="Minimum Waystone tier (default: 15).")
    parser.add_argument("--min-drop", type=int, default=0, help="Minimum Waystone drop chance % (default: 0).")
    parser.add_argument("--preset", action="append", default=[], help="Preset key(s) for tablet/relic mode.")
    args = parser.parse_args(argv)

    prof = load_poe2_build(args.build) if args.build else None
    if args.mode == "waystone":
        res = build_waystone_regex(prof, min_tier=args.min_tier, min_drop_chance=args.min_drop)
    elif args.mode == "vendor":
        res = build_vendor_sniper_regex(prof)
    else:
        res = build_tablet_or_relic_regex(args.mode, args.preset)
    print(res.regex)
    print(f"# {res.char_count}/{res.max_chars} chars — {res.summary('en')}")
    return 0


def _cmd_poe2_economy(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-economy",
        description="Query live or cached poe.ninja Path of Exile 2 market prices.",
    )
    parser.add_argument("--league", default="", help="Optional league name (auto-selects active league if omitted).")
    parser.add_argument("--category", default="all", help="Filter category (Currency, Ritual, Delirium, etc.).")
    parser.add_argument("--lookup", default="", help="Optional specific item name to look up.")
    parser.add_argument("--offline", action="store_true", help="Use cached/offline baseline without live HTTP fetch.")
    parser.add_argument("--limit", type=int, default=15, help="Max items to display.")
    args = parser.parse_args(argv)

    store = Poe2EconomyStore()
    snap = store.snapshot if args.offline else store.refresh(league=args.league or None, force=bool(args.league))
    if args.lookup:
        ent = snap.lookup(args.lookup)
        if ent is None:
            print(f"No price found for '{args.lookup}' in {snap.league}.")
            return 1
        print(f"{ent.name} [{ent.category}]: {ent.format_price('en')}")
        return 0
    print(f"PoE 2 Economy ({snap.league}) — 1 Divine = {snap.divine_in_exalted:.1f} Ex | 1 Chaos = {snap.chaos_in_exalted:.2f} Ex")
    for ent in snap.top_entries(category=args.category, limit=args.limit):
        print(f"  {ent.name:34s}  {ent.exalted_value:8.2f} Ex  ({ent.divine_value:6.3f} Div)  [{ent.category}]")
    return 0


def _cmd_poe2_craft_sim(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion poe2-craft-sim",
        description="Simulate PoE 2 crafting odds, expected attempts, and live Exalted/Divine cost.",
    )
    parser.add_argument("--slot", default="weapon")
    parser.add_argument(
        "--method",
        choices=("exalt_slam", "omen_targeted_exalt", "greater_essence", "chaos_reroll", "omen_whittling", "vaal_corrupt"),
        default="omen_targeted_exalt",
    )
    parser.add_argument("--hits", type=int, default=2, help="Number of acceptable target mod groups.")
    parser.add_argument("--open-slots", type=int, default=2, help="Open affix slots.")
    parser.add_argument("--ilvl", type=int, default=80, help="Item level.")
    parser.add_argument("--budget-div", type=float, default=0.0, help="Optional trade buyout alternative in Divine.")
    args = parser.parse_args(argv)

    store = Poe2EconomyStore()
    res = simulate_poe2_craft(
        slot=args.slot,
        method=args.method,
        desired_mod_count=args.hits,
        open_slots=args.open_slots,
        item_level=args.ilvl,
        economy=store.snapshot,
        max_trade_budget_div=args.budget_div,
    )
    print(res.verdict("en"))
    print(res.breakdown("en"))
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "import-build":
        return _cmd_import_build(raw_argv[1:])
    if raw_argv and raw_argv[0] == "audit":
        return _cmd_audit(raw_argv[1:])
    if raw_argv and raw_argv[0] == "dlc-guide":
        return _cmd_dlc_guide(raw_argv[1:])
    if raw_argv and raw_argv[0] == "export-filter":
        return _cmd_export_filter(raw_argv[1:])
    if raw_argv and raw_argv[0] == "events":
        return _cmd_events(raw_argv[1:])
    if raw_argv and raw_argv[0] == "scan-stats":
        return _cmd_scan_stats(raw_argv[1:])
    if raw_argv and raw_argv[0] == "bookmarklet":
        return _cmd_bookmarklet(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-eval":
        return _cmd_poe2_eval(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-import":
        return _cmd_poe2_import(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-export":
        return _cmd_poe2_export(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-filter":
        return _cmd_poe2_filter(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-sync-pob2":
        return _cmd_poe2_sync_pob2(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-regex":
        return _cmd_poe2_regex(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-economy":
        return _cmd_poe2_economy(raw_argv[1:])
    if raw_argv and raw_argv[0] == "poe2-craft-sim":
        return _cmd_poe2_craft_sim(raw_argv[1:])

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
        "--character",
        default="Default",
        help="Character profile name inside GearLedger (default: Default).",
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
    parser.add_argument("--voh", action="store_true", help="Enable Vessel of Hatred DLC recommendations.")
    parser.add_argument("--loh", action="store_true", help="Enable Lord of Hatred DLC recommendations.")
    parser.add_argument(
        "--owns-dlc",
        action="store_true",
        help="Enable all expansion DLC recommendations instead of substituting Base-Game Gems/alternatives.",
    )
    parser.add_argument(
        "--lang",
        choices=("en", "tr"),
        default="en",
        help="Coaching language (en or tr; OCR remains English).",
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
    scanner = TooltipScanner(
        engine=args.engine,
        build=build_profile,
        ledger=ledger,
        dlc_config=_dlc_from_args(args),
        lang=args.lang,
    )
    res = scanner.scan_file(args.image, mode=args.mode, character=args.character)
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
