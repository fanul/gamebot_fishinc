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

## Alur Memancing Adaptif 6-Langkah (Vision + Fast OCR)

1. **Idle Waiting to Cast:** Menangkap referensi kolam idle (`160×90` in-memory) & cek guard Summary agar tidak salah klik.
2. **Cast Waiting to Bite (Dinamis):** Setelah cast & jeda settle `0.35s`, bot memantau **gerakan/splash kail @ ~28 Hz** (`numpy` + GDI32 ~2ms) dan **Fast ROI OCR** (~30–50ms) sehingga langsung mendeteksi gigitan baik cepat (`0.6s`) maupun lambat (`3.0s+`).
3. **Bite Click:** Langsung klik kiri hook begitu gigitan terdeteksi.
4. **Reel Hold (Dinamis sesuai ukuran ikan):** Menahan klik kiri (min `0.70s`, max `7.00s` untuk ikan besar/Legendary) dan langsung melepas begitu **Fast OCR** mendeteksi tangkapan/perubahan quota/Summary **atau** layar kembali ke tampilan kolam idle — diulang sampai quota cast habis (default **4x**).
5. **Summary Dashboard Wait (Fast OCR):** Begitu quota habis, bot memantau panel Summary secara aktif lewat Fast OCR sampai tombol **Next Day** muncul.
6. **Next Day Click + Verifikasi:** Klik tombol **Next Day** (prioritas: **Bounding Box OCR** → **Pin `F7`** → **Fallback 50%, 78%**), lalu memverifikasi lewat Fast OCR bahwa panel Summary benar-benar tertutup (otomatis retry jika klik pertama meleset) sebelum kembali ke langkah 1.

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
| **`INSERT`** | Ganti mode timing: **ADAPTIVE (Vision + Fast OCR)** ↔ **FIXED (Timer Tetap)** |
| **`F6`** | Tampilkan / sembunyikan **HUD Overlay Transparan** |
| **`F7`** | Kunci koordinat tombol **Next Day** di posisi kursor saat ini (relatif terhadap jendela game) |
| **`F11`** | Toggle **Show Posisi Next Day** (menampilkan crosshair target transparan di koordinat tombol Next Day: hijau = aktif OCR/Pin F7, kuning = default, merah = nonaktif) |
| **`F8`** | Kunci koordinat spot memancing di posisi kursor saat ini |
| **`F9`** | Lepas kunci spot memancing (mode auto-kursor saat tekan `SPACE`) |
| **`F1` / `F2`** | Kurangi / tambah **Max Bite Wait** (`ADAPTIVE`) atau **Bite Delay** (`FIXED`) secara live |
| **`F3` / `F4`** | Kurangi / tambah **Max Reel Hold** (`ADAPTIVE`) atau **Hold Duration** (`FIXED`) secara live |
| **`F5`** | Ganti mode reel: **HOLD (Klik Tahan)** ↔ **RAPID CLICK** |
| **`F10`** | Keluar bot dengan aman (atau `Ctrl+C`) |

## Opsi CLI

```cmd
python bot.py --timing adaptive --bite-max 4.5 --hold-max 7.0 --quota 4 --show-next-day
```

- `--timing adaptive|fixed` : Pilih deteksi dinamis Vision+Fast OCR (`adaptive`, default) atau timer tetap (`fixed`)
- `--bite-max S` : Batas maksimal tunggu gigitan di mode adaptive (default `4.5`)
- `--hold-max S` : Batas maksimal tahan reel untuk ikan besar di mode adaptive (default `7.0`)
- `--sensitivity X` : Sensitivitas deteksi splash/gerakan gigitan (default `2.6`, makin kecil makin sensitif)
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
