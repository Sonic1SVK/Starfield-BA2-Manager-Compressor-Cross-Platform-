# Installation Guide

## Prerequisites

- **Python 3.10 or newer**
- **PyQt6** (`>= 6.5.0`)
- **lz4** (`>= 4.3.0`) — optional, required only for v3 LZ4-compressed `.ba2` archives
- **vgmstream-cli** — optional, required for `.wem` audio preview

## 1. Clone the Repository

```bash
git clone https://github.com<YOUR_USERNAME>/starfield-ba2-manager.git
cd Starfield-BA2-Manager-Compressor-Cross-Platform-
```

## 2. Install Python Dependencies

### Linux (Ubuntu / Kubuntu / Debian / Arch)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Windows (PowerShell / CMD)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Enable `.wem` Audio Preview (Optional)

Starfield stores voice and sound effects in Audiokinetic Wwise `.wem` format.

1. Download the latest release of **vgmstream-cli** from the [vgmstream GitHub Releases](https://github.comvgmstream/vgmstream/releases).
2. Extract `vgmstream-cli` (Linux/macOS) or `vgmstream-cli.exe` + required `.dll` files (Windows) directly into the `starfield-ba2-manager` folder (next to `ba2_gui.py`), or add it to your system `PATH`.
3. **Linux Audio Player:** Ensure at least one audio playback utility is installed (`ffmpeg` for `ffplay`, `pulseaudio-utils` for `paplay`, `pipewire-bin` for `pw-play`, or `alsa-utils` for `aplay`).

## 4. Run the Application

```bash
python3 ba2_gui.py
```
