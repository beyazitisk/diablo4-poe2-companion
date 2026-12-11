# Contributing to SanctumForge (Diablo IV & Path of Exile 2 Companion)

Thank you for helping improve **SanctumForge**! Contributions of all sizes are welcome:

- **Turkish / Localized D4 OCR Vocabulary:** Help refine Blizzard's official Turkish terms in [`src/d4companion/parsing/tr_catalog.yaml`](src/d4companion/parsing/tr_catalog.yaml).
- **Build Profiles:** Share clean YAML build profiles in [`builds/`](builds/) (Diablo IV) or [`builds/poe2/`](builds/poe2/) (Path of Exile 2).
- **Importers & Bug Fixes:** Improve Maxroll, Mobalytics, D4Builds, or PoB2 parsing with regression unit tests.

## Local Development Setup (Windows 10/11, Python 3.12)

```powershell
git clone https://github.com/beyazitisk/diablo4-poe2-companion.git
cd diablo4-poe2-companion
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"
```

## Running Tests (Headless / Zero Popups)

Tests automatically enforce `QT_QPA_PLATFORM=offscreen` via `tests/conftest.py` so no overlay windows pop up on your monitors:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Packaging a Portable Windows `.exe`

```powershell
.\build-portable.bat
```

## Core Rules for Pull Requests

1. **Stay 100% Read-Only:** Never introduce memory reading, game injection, or automated mouse/keyboard input.
2. **Keep Tests Passing:** Add unit tests for new parser/evaluator rules and run `pytest -q` before submitting.
3. **Never Commit Personal Data:** Keep local screenshots (`test-images/`), debug captures (`debug-captures/`), and `user_settings.json` untracked.
