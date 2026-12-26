# Fishing Inc - CMD Auto-Fishing Bot

Bot memancing otomatis berbasis **CMD (Command Prompt)** untuk game Steam **Fishing Inc (`FishingInc.exe`)**, dirancang dengan **Enterprise Hexagonal Architecture (Ports & Adapters)**, pure Python + Win32 API (tanpa dependensi eksternal), dan dilengkapi unit test otomatis serta integrasi **Trail-Code**.

## Cara Menjalankan

1. Buka game **Fishing Inc** (`FishingInc.exe`).
2. Jalankan **`start_bot.bat`** (klik dua kali) atau lewat CMD:
   ```cmd
   python bot.py
   ```
   atau sebagai modul Python:
   ```cmd
   set PYTHONPATH=src
   python -m fishinc_bot
   ```
3. Arahkan kursor mouse ke titik air tempat ingin memancing di dalam game **Fishing Inc**.
4. Tekan **`SPACE`** untuk mengaktifkan bot — tekan **`SPACE`** lagi kapan saja untuk mematikan.

## Arsitektur Enterprise (Hexagonal / Ports & Adapters)

Setiap modul mengikuti **Single Responsibility Principle (SRP)** dengan ukuran LOC ringkas (~50–190 baris per file):

```text
gamebot_fishinc/
├── bot.py                                  # Thin backward-compatible CLI launcher
├── start_bot.bat                           # One-click Windows CMD launcher
├── pyproject.toml                          # Packaging metadata
├── src/fishinc_bot/
│   ├── domain/                             # Layer 1: Pure Domain (zero OS/UI deps)
│   │   ├── enums.py                        # ReelMode, FishingPhase, MessageLevel, HotkeyAction
│   │   ├── models.py                       # Point, WindowRect, GameWindowInfo, BotConfig, BotSnapshot
│   │   └── ports.py                        # Protocol interfaces (MousePort, WindowManagerPort, ...)
│   ├── application/                        # Layer 2: Use Cases & Orchestration
│   │   ├── state_store.py                  # Thread-safe BotStateStore & immutable snapshots
│   │   ├── fishing_cycle.py                # FishingCycleRunner (Cast -> Bite -> Hook -> Reel -> Cooldown)
│   │   └── orchestrator.py                 # BotOrchestrator (hotkey dispatch, lifecycle, focus guard)
│   ├── infrastructure/                     # Layer 3: OS & Persistence Adapters
│   │   ├── config_repository.py            # Atomic JsonConfigRepository
│   │   └── win32/
│   │       ├── bindings.py                 # 64-bit safe Win32 ctypes ABI definitions
│   │       ├── console.py                  # DPI awareness (Per-Monitor V2) & ANSI VT console
│   │       ├── mouse.py                    # Win32MouseAdapter (SendInput + guaranteed auto-release)
│   │       ├── window_manager.py           # FishingInc.exe discovery, focus tracking, cursor
│   │       └── hotkey_hook.py              # WH_KEYBOARD_LL hook (blocks Space leak into game)
│   └── presentation/                       # Layer 4: CLI Composition Root & CMD UI
│       ├── cli.py                          # Argparse CLI & Dependency Injection wiring
│       └── dashboard.py                    # Flicker-free ANSI CMD dashboard renderer
└── tests/                                  # Deterministic unit tests (zero external deps)
```

## Alur Memancing Bot

1. **Cast:** Klik kiri pada koordinat air target.
2. **Wait Bite (`1.00s`):** Menunggu ikan menyambar (default `1.0` detik).
3. **Hook:** Klik kiri cepat untuk mengaitkan ikan + jeda `0.10s`.
4. **Hold Reel (`3.00s`):** Klik kiri **tahan** selama durasi reel lalu lepas (atau mode **Rapid Click** via `F5`).
5. **Cooldown (`0.50s`):** Jeda singkat sebelum lemparan berikutnya.

## Daftar Hotkey

| Tombol | Fungsi |
|---|---|
| **`SPACE`** | **Toggle ON / OFF bot** (mencegah Space bocor ke game, normal di aplikasi lain saat OFF) |
| **`F8`** | Kunci koordinat memancing di posisi mouse saat ini (relatif terhadap jendela game) |
| **`F9`** | Lepas kunci koordinat (mode auto-ambil posisi mouse saat tekan `SPACE`) |
| **`F1` / `F2`** | Kurangi / tambah **Bite Delay** (`-0.1s` / `+0.1s`) secara live |
| **`F3` / `F4`** | Kurangi / tambah **Hold Duration** (`-0.25s` / `+0.25s`) secara live |
| **`F5`** | Ganti mode reel: **HOLD (Klik Tahan)** ↔ **RAPID CLICK** |
| **`F10`** | Keluar dari bot dengan aman (atau `Ctrl+C` di CMD) |

## Menjalankan Unit Test & Trail-Code

```cmd
set PYTHONPATH=src
python -m unittest discover -s tests -v
trail status
trail build --check
```
