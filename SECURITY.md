# Security & Anti-Cheat / ToS Policy

## 100% Read-Only Design (Blizzard & GGG ToS-Safe)

**SanctumForge** is strictly a **read-only** desktop companion for **Diablo IV** and **Path of Exile 2**:

- **Zero memory (RAM) reading or process inspection** (`ReadProcessMemory` is never used).
- **Zero DLL / DirectX / Vulkan injection** or game file modification.
- **Zero automated gameplay inputs** (no macros, no auto-clicking, no automated key presses).
- **Diablo IV:** Captures standard Windows screen frames (`mss`), runs local OCR (`WinRT` or local `ONNX`), and displays click-through PySide6 overlay windows.
- **Path of Exile 2:** Passively reads standard `Ctrl+C` / `Ctrl+Alt+C` item text copied by the player.
- **Local Bookmarklet Bridge:** Listens strictly on loopback `127.0.0.1:18444` (never exposed to LAN/Internet) and can be toggled off in Settings.
- **Offline-First & Private:** All user settings, gear ledgers, and imported builds stay locally in `%LOCALAPPDATA%\SanctumForge`. No telemetry, analytics, or account logins.

## Reporting a Vulnerability

If you discover a security issue (for example, in the localhost bookmarklet bridge or build importer), please open a private security advisory on GitHub Security Advisories for `beyazitisk/diablo4-poe2-companion` rather than posting exploit details publicly.
