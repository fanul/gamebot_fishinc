# Fishing Inc - Enterprise CMD Auto-Fishing Bot + HUD Telemetry Overlay

Bot memancing otomatis berbasis **CMD** + **HUD Overlay Transparan (Click-Through)** untuk game Steam **Fishing Inc (`FishingInc.exe`)**, dirancang dengan **Enterprise Hexagonal Architecture (Ports & Adapters)**, pure Python + Win32 API + Windows Built-in WinRT OCR (tanpa install library eksternal), dan terintegrasi **Trail-Code**.

## Cara Menjalankan

1. Buka game **Fishing Inc** (`FishingInc.exe`).
2. Jalankan **`start_bot.bat`** (klik dua kali) atau lewat CMD:
   ```cmd
   python bot.py
   ```
3. Arahkan kursor mouse ke titik air tempat ingin memancing di **Fishing Inc**, lalu tekan **`SPACE`**.
4. *(Opsional)* Saat panel **Summary** muncul pertama kali, arahkan mouse ke tombol **Next Day** dan tekan **`F7`** untuk mengunci koordinatnya (atau biarkan **OCR Auto-Detect** menemukan tombol **Next Day** secara otomatis).

## Alur Memancing & Siklus Harian (4x Quota → Summary → Next Day)

1. **Cast:** Klik kiri pada koordinat air target.
2. **Wait Bite (`1.00s`):** Menunggu ikan menyambar (default `1.0` detik).
3. **Hook:** Klik kiri cepat untuk mengaitkan ikan + jeda `0.10s`.
4. **Hold Reel (`3.00s`):** Klik kiri **tahan** untuk mengisi gauge reel (atau mode **Rapid Click** via `F5`), sembari melacak **Kondisi Reel** dan **Max Reel**.
5. **Quota Check (`4/4`):** Setelah siklus mencapai quota harian (default **4x**, sinkron otomatis dengan quota di tengah layar via OCR) atau panel **Summary** terdeteksi:
   - **Wait Summary (`1.20s`):** Menunggu animasi panel Summary tampil penuh.
   - **Click Next Day:** Klik tombol **Next Day** (prioritas: **OCR Bounding Box** → **Pin `F7`** → **Fallback 50%, 78%**).
   - **Next Day Cooldown (`1.00s`):** Reset quota ke `0/4`, tambah `Day #`, dan langsung lanjut memancing!

## Telemetri Live (HUD Overlay Click-Through & CMD Dashboard)

Overlay transparan (`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_NOACTIVATE`) menempel di pojok kiri atas jendela `FishingInc` tanpa mengganggu klik mouse atau fokus game:

- **Aktivitas Bot:** Status `RUNNING / PAUSED`, fase saat ini, progress bar & countdown.
- **Keuangan:** Saldo live (`$...`) + selisih profit sesi (`+$...`) dibaca lewat Windows WinRT OCR.
- **Quota & Day:** Progres harian (`2/4 ●●○○`), `Day #N`, dan jumlah hari selesai.
- **Kondisi Reel & Max Reel:** Status reel (`LEMPAR`, `MENARIK`, `MAX REEL`, `TERTANGKAP`), timer reel aktif vs target, dan rekor Peak/Max Reel.
- **Kondisi Tertangkap:** Status tangkapan terakhir (termasuk rarity/Perfect jika terdeteksi OCR), total tangkapan, dan estimasi tangkapan/jam.

## Daftar Hotkey

| Tombol | Fungsi |
|---|---|
| **`SPACE`** | **Toggle ON / OFF bot** (otomatis mencegah Space bocor ke game) |
| **`F6`** | Tampilkan / sembunyikan **HUD Overlay Transparan** |
| **`F7`** | Kunci koordinat tombol **Next Day** di posisi kursor saat ini (relatif terhadap jendela game) |
| **`F11`** | Toggle **Show Posisi Next Day** (menampilkan crosshair target transparan di koordinat tombol Next Day: hijau = aktif OCR/Pin F7, kuning = default, merah = nonaktif) |
| **`F8`** | Kunci koordinat spot memancing di posisi kursor saat ini |
| **`F9`** | Lepas kunci spot memancing (mode auto-kursor saat tekan `SPACE`) |
| **`F1` / `F2`** | Kurangi / tambah **Bite Delay** (`-0.1s` / `+0.1s`) |
| **`F3` / `F4`** | Kurangi / tambah **Hold Duration** (`-0.25s` / `+0.25s`) |
| **`F5`** | Ganti mode reel: **HOLD (Klik Tahan)** ↔ **RAPID CLICK** |
| **`F10`** | Keluar bot dengan aman (atau `Ctrl+C`) |

## Opsi CLI

```cmd
python bot.py --bite 1.0 --hold 3.0 --quota 4 --summary-delay 1.2 --next-day-delay 1.0
```

- `--quota N` : Target siklus per hari sebelum Summary/Next Day (default `4`)
- `--summary-delay S` : Jeda sebelum klik Next Day saat panel Summary muncul (default `1.2`)
- `--next-day-delay S` : Jeda transisi setelah klik Next Day (default `1.0`)
- `--no-next-day` : Matikan auto-klik Next Day
- `--no-overlay` : Jalankan tanpa HUD Overlay
- `--show-next-day` : Langsung tampilkan crosshair posisi Next Day saat startup (bisa toggle via `F11`)
- `--no-ocr` : Matikan pembacaan OCR layar

## Arsitektur Enterprise (Hexagonal / Ports & Adapters)

```text
src/fishinc_bot/
├── domain/          # Pure models, enums, ports (Protocol), OCR telemetry parser
├── application/     # BotStateStore, TelemetryTracker, FishingCycleRunner, BotOrchestrator
├── infrastructure/  # JsonConfigRepository, Win32 SendInput/Hook/Window/GDI/WinRT-OCR/Tk-Overlay
└── presentation/    # CLI Composition Root (DI) & Flicker-free ANSI CMD Dashboard
```

## Menjalankan Test & Trail-Code

```cmd
set PYTHONPATH=src
python -m unittest discover -s tests -v
trail build --check
trail status
```
