# Starfield BA2 Studio (v2.5.1)

Cross-platform **BA2 & BSA archive manager, extractor, repacker, and compressor** built with Python & PyQt6 for **Starfield**, **Fallout 4**, **Fallout 76**, **Skyrim (LE / SE / AE / VR)**, **Oblivion**, **Fallout 3**, and **Fallout: New Vegas**.

## Key Features
- **Full BA2 Support (`GNRL` & `DX10`):** Read, extract, repack, compare, and create BA2 archives across versions **v1, v2, v3, v7, and v8** (including **DX10 v3 LZ4** and **zlib** compression levels `0–9`).
- **Bethesda `.bsa` Archive Support (`v103 / v104 / v105`):** Open, browse, preview DDS/audio files, compare, and safely extract `.bsa` archives for **Skyrim LE (zlib)**, **Skyrim SE/AE/VR (LZ4)**, **Oblivion**, **Fallout 3**, and **Fallout: New Vegas**.
- **Automatic `.wem` Audio Protection:** Adding `.wem` files to an existing `.ba2` or modifying any archive containing Wwise `.wem` audio automatically forces **Compression Level 0 (No Compression)** so game voice and sound files always play reliably.
- **BA2 v2/v3 LZ4 & Raw Fallback:** Automatic fallback decompression handles mixed zlib/LZ4 and uncompressed blocks seamlessly.
- **Built-in DDS Texture & Audio Preview:**
  - Live DDS preview (`BC1–BC7`, `RGBA8`, `BGRA8`, `R8`) with mip-0 re-encoding test and header inspection.
  - Built-in `.wem` / `.wav` / `.ogg` playback powered by `vgmstream-cli`.
- **Customizable Quick Access & File Browser:**
  - One-click shortcuts to *Desktop*, *Documents*, *Downloads*, and *Home* below the drive tree, plus custom user-defined folders (`+ Add folder…` & *Settings -> Manage Custom Quick Access…*).
  - Drag-and-drop files or folders directly into open `.ba2` archives.
- **Archive Comparison & System Integration:**
  - Side-by-side `.ba2` / `.bsa` diff tool (*File -> Compare two archives…*) listing new, removed, and modified entries.
  - One-click `.ba2` file association (*Settings -> Associate .ba2 files with Starfield BA2 Studio*) on Windows and Linux.
  - Built-in GitHub update checker (*Help -> Check for Updates…*).
- **15 Languages:** English, Slovak, Czech, Polish, German, French, Spanish, Portuguese, Italian, Russian, Ukrainian, Turkish, Chinese, Japanese, and Korean.
- **Strict Archive Validation & Path-Traversal Protection:** Verifies DDS/DXGI headers, detects truncated `.ba2`/`.bsa` archives safely, and blocks path-traversal entries during extraction.


## Installation & Usage
1. Download the latest prebuilt binary for **Windows (x64)** or **Linux (x64 / AppImage / DEB / Flatpak)** from [GitHub Releases](https://github.com).
2. Or run from source:
   ```bash
   pip install -r requirements.txt
   python ba2_gui.py
   ```
## Python API (`ba2_core` & `bsa_core`)

Both core modules have zero GUI dependencies and can be imported directly in your own Python build or validation scripts:

### Reading & Extracting (`.ba2` and `.bsa`)
```python
from ba2_core import BA2Archive, compare_archives, zip_entries
from bsa_core import BSAArchive

# Open and extract a BA2 or BSA archive safely (with path-traversal protection)
arc = BA2Archive("MyMod - Main.ba2")   # or BSAArchive("Skyrim - Misc.bsa")
entries = arc.parse()
arc.extract(entries, "./extracted_out")

# Read a single entry into memory
with open(arc.path, "rb") as f:
    raw_bytes = arc.read_entry(f, entries[0])

# Export selected entries directly to a ZIP file
zip_entries(arc, entries, "MyMod.zip", path_sep="/")
```

### Creating, Repacking & Comparing `.ba2` Archives
```python
from ba2_core import collect_files, create_ba2, create_ba2_dx10, add_to_ba2, BA2Archive, compare_archives

# Pack a Data-structured folder into Starfield BA2 v2 (GNRL) or v3 (DX10 LZ4)
files = collect_files("./MyMod/Data", use_root=True)
create_ba2(files, "MyMod - Main.ba2", compress=True, comp_level=6, ba2_version=2)
create_ba2_dx10(files, "MyMod - Textures.ba2", compress=True, dx10_v3=True, ba2_version=3)

# Add or replace files in an existing BA2 (automatically enforces level 0 if .wem is present)
arc = BA2Archive("MyMod - Main.ba2")
arc.parse()
add_to_ba2(arc, [("./new_script.pex", "Scripts/new_script.pex")])

# Compare two BA2 or BSA archives
a1, a2 = BA2Archive("old.ba2"), BA2Archive("new.ba2")
a1.parse(); a2.parse()
diff = compare_archives(a1, a2)  # {"new": [...], "removed": [...], "changed": [...], "same": int}
```

## License
See `LICENSE` for details.
