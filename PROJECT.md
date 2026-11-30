# Diablo IV Build Companion
I forked a git project and my new fork located at https://github.com/beyazitisk/d4-buidwatcher
## Project goal

Build a lightweight, Diablo IV-only build companion that can recognize item tooltips, extract item properties into structured data, compare items against a selected build, and eventually present useful results in an **in-game overlay**.

The goal is **not** to build a Mobalytics clone or a general-purpose gaming platform. The focus is a practical tool for understanding whether a found item is useful for the current Diablo IV build.

## Intended user experience

1. The user plays Diablo IV and opens an item's tooltip.
2. The companion captures or receives a game screenshot.
3. The application finds the tooltip in the screenshot, or accepts a screenshot that contains only the tooltip.
4. OCR reads the tooltip and extracts item information.
5. The application normalizes the extracted information into a consistent item data structure.
6. The item data is compared with the user's build priorities and relevant equipment.
7. The result is shown in an **in-game overlay**, such as whether the item is relevant to the build and which affixes or stats make it useful.

## Core features

### 1. Item screenshot capture and tooltip detection

- Support full-screen Diablo IV screenshots with automatic tooltip detection.
- Also support cropped screenshots that contain only the tooltip.
- Do not assume all screenshots have the same dimensions or tooltip placement.
- Make detection failures explicit and recover gracefully instead of crashing.

### 2. OCR and item parsing

Use the existing repository as the initial OCR foundation:

- Repository: <https://github.com/mxtsdev/d4-item-tooltip-ocr>
- Main script: `d4-item-tooltip-ocr.py`
- OCR engine: PaddleOCR with the repository's Diablo IV recognition model.

The intended parsed fields are:

- Item name
- Item type / rarity
- Item Power
- Upgrade level and maximum upgrades, when present
- Affixes and their values/ranges
- Other item stats
- Aspect name/description, when present
- Sockets and socket bonuses, when present

The parser should preserve the raw OCR text or equivalent debug information when useful, so incorrect reads can be diagnosed.

### 3. Build data and item evaluation

- Represent the player's build and its item/stat priorities as structured data.
- Compare extracted item affixes and stats against those priorities.
- Make the reason for an item's usefulness understandable; avoid unexplained scores.
- Keep the first version simple and Diablo IV-specific.

The exact build-data format, scoring rules, and support for different classes/builds still need to be designed and validated.

### 4. In-game overlay

- Display item evaluation inside or over the game.
- Do **not** use Windows toast notifications as the primary presentation method.
- Keep the overlay readable and unobtrusive during gameplay.

The overlay technology and game-capture/integration approach have not yet been selected.

## Agreed constraints and preferences

- Game: Diablo IV only.
- Target display setup: 1920×1080, SDR, HDR disabled.
- GPU: NVIDIA.
- Development environment: Windows and PowerShell.
- Python 3.11 is installed and is being used for the current OCR environment.
- C# is not a requirement. Choose technologies based on practicality and performance.
- Prefer a focused, maintainable application over a large all-in-one platform.
- Work step by step and test against real Diablo IV screenshots.

## Current repository and local environment

Expected project directory:

```text
C:\Users\beyaz\Desktop\D4BuildCompanion-OCR-Benchmark\d4-item-tooltip-ocr
```

The virtual environment is:

```text
.venv\
```

Use the virtual-environment interpreter directly in PowerShell:

```powershell
.\.venv\Scripts\python.exe
```

This avoids relying on PowerShell activation scripts or changing the system execution policy.

## Current OCR environment status

The following versions were verified in the virtual environment, and `from paddleocr import PaddleOCR` completed successfully:

| Package | Verified version |
|---|---:|
| Python | 3.11 (virtual environment) |
| PaddlePaddle | 2.6.2 |
| PaddleOCR | 2.6.1.3 |
| NumPy | 1.23.5 |
| Protobuf | 3.20.2 |
| SciPy | 1.10.1 |
| scikit-image | 0.21.0 |
| PyWavelets | 1.5.0 |

`python-Levenshtein` was also installed to satisfy the repository's `Levenshtein` import.

**Important:** Do not casually upgrade PaddleOCR to 3.x or NumPy to 2.x in this environment. The current repository uses the older PaddleOCR 2.6 API, and the dependency set was pinned to get that version importing successfully.

Also, do not blindly rerun the repository's original `pip install -r requirements.txt`: the old PaddleOCR dependency chain attempted to build `PyMuPDF==1.20.2` from source and failed on this Windows setup. PDF support is not needed for the screenshot-based OCR workflow at this stage.

## Current progress

### Completed

- Chose the existing `mxtsdev/d4-item-tooltip-ocr` repository as the OCR starting point.
- Set up a Python 3.11 virtual environment.
- Resolved the initial dependency compatibility issues.
- Verified that PaddleOCR imports successfully.
- Successfully ran OCR on a cropped Diablo IV item tooltip using `--find-tooltip=False`.
- Confirmed that structured JSON output can include item name, type, Item Power, affixes, stats, sockets, and aspect data.
- Prepared a PowerShell batch-processing script for multiple screenshots.

### Example successful OCR result

A cropped screenshot was parsed as:

- Name: `FIST STAR`
- Type: `Rare Gloves`
- Item Power: `850`
- Affixes: `+141 Strength`, `+14.0% Barrier Generation`, `+2,130 Fire Resistance`
- Stat: `638 Armor (-6.8% Toughness)`
- Aspect: `null` (expected for this Rare item)

### Not yet verified

- Automatic tooltip detection on a **full-screen** Diablo IV screenshot.
- The supplied tooltip-detector patch against real full-screen screenshots.
- Detection accuracy across different item types, screen states, and tooltip positions.
- Accuracy of extracted values across a larger screenshot set.
- Build evaluation and in-game overlay.

A previous `Failed to find tooltip` result came from screenshots cropped to the tooltip alone. The detector may rely on surrounding game-screen context. Therefore, that result does **not** prove that automatic detection fails on full-screen screenshots.

## Current command examples

Run a cropped tooltip screenshot without automatic detection:

```powershell
.\.venv\Scripts\python.exe .\d4-item-tooltip-ocr.py `
  --source-img="test-images\item-01 (1).png" `
  --find-tooltip=False `
  --json-output="test-results\item-01 (1).json"
```

Run a full-screen screenshot with automatic detection enabled (default behavior):

```powershell
.\.venv\Scripts\python.exe .\d4-item-tooltip-ocr.py `
  --source-img="test-images\full-screen.png" `
  --json-output="test-results\full-screen.json"
```

The automatic-detection command must be validated using an actual full-screen screenshot before treating the detector as fixed.

## Suggested project layout

```text
d4-item-tooltip-ocr/
├── .venv/
├── paddleocr-models/
├── examples/
├── test-images/          # Local screenshots; do not commit private screenshots by default
├── test-results/         # Generated JSON and debug outputs
├── d4-item-tooltip-ocr.py
├── batch-ocr.ps1
└── PROJECT.md
```

The layout is a working suggestion; preserve the upstream repository's required files and model directories.

## Roadmap

### Milestone 1 — Reliable screenshot OCR

- Test at least one uncropped 1920×1080 Diablo IV screenshot with the tooltip open.
- Confirm automatic tooltip detection works on that full-screen image.
- If it fails, inspect the detector's color thresholds, contour rules, geometry assumptions, and debug images.
- Keep cropped-tooltip mode available as a fallback.
- Fix the source script so a missing tooltip produces a clear error and nonzero exit status instead of attempting to write `None` as JSON.

### Milestone 2 — Batch test and OCR quality

- Process the prepared screenshot set.
- Save one JSON result per screenshot.
- Compare output against manually verified item information.
- Track field-level accuracy for item name, Item Power, affixes, stats, sockets, and aspect text.
- Record common OCR errors and add targeted preprocessing or corrections only when supported by test evidence.

### Milestone 3 — Normalize item data

- Define a stable internal item schema.
- Normalize numeric values, percentages, ranges, item types, and missing values.
- Keep raw OCR output available for troubleshooting.
- Add automated tests using known screenshot/JSON pairs.

### Milestone 4 — Build configuration and item comparison

- Define a build profile containing class, build identity, desired affixes, and item/stat priorities.
- Compare a newly scanned item with those priorities.
- Explain which properties match or do not match the build.
- Avoid pretending to know an item's value when required build rules or game data are missing.

### Milestone 5 — In-game overlay

- Choose a practical capture and overlay implementation for Windows.
- Show the latest scanned item and its build evaluation in an unobtrusive overlay.
- Test performance and usability while Diablo IV is running.

## Immediate next step

Capture and test **one complete 1920×1080 game screenshot with an item tooltip open**. Run the automatic-detection command above. Keep the cropped screenshots for OCR tests, but use the full-screen image to validate the tooltip-finding algorithm.

## Definition of a useful first release

The first useful release should be able to:

1. Capture or receive a Diablo IV screenshot.
2. Detect and read an item tooltip reliably, with a cropped-image fallback.
3. Produce valid, normalized item JSON without crashing on detection failures.
4. Compare the item against one configured build profile.
5. Present a clear item evaluation in an in-game overlay.

Everything beyond this focused workflow can wait until the core loop is reliable.
