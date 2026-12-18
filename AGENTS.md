# AGENTS.md — Starfield BA2 Studio

## Token & Efficiency Rules (STRICT)
- NEVER read entire files (`ba2_gui.py` is ~1750 lines; `ba2_lang.py` is huge localization data).
- Use targeted line-range reads or `grep` to inspect only the specific function being edited.
- Do NOT touch `ba2_core.py`, `bsa_core.py`, `ba2_lang.py`, or docs unless explicitly requested.

## Repository Map
- `ba2_core.py` — Pure-Python BA2 v1/v2/v3/v7/v8 parser, compressor, DDS validator, `compare_archives()`, `zip_entries()`, `_safe_join()`.
- `bsa_core.py` — Pure-Python BSA v103/v104/v105 parser and extractor (`BSAArchive`).
- `ba2_audio.py` — Wwise `.wem` / `.wav` / `.ogg` decoder via `vgmstream-cli`.
- `ba2_lang.py` — 15-language dictionary (`TRANSLATIONS`). Always provide safe English fallbacks via `self.t(key, fallback)`.
- `ba2_gui.py` — Main PyQt6 desktop UI:
  - Lines 1–60: Imports, `APP_VERSION`, `GITHUB_API_LATEST`, `load_config()`, `save_config()`
  - Lines 156–420: `MainWindow.__init__`, `self.t()`, `_init_ui()` (menus, toolbar, Quick Access, archive tree)
  - Lines 440–505: `_apply_translations()`
  - Lines 534–595: Quick Access helpers (`_rebuild_custom_quick_buttons`, `_add_custom_quick_folder`, `_jump_to_abs_folder`)
  - Lines 592–648: `_show_about_dialog()`, `_check_for_updates()`, `_associate_ba2_files()`, `_compare_two_archives()`
  - Lines 1013–1335: DDS decoding & preview (`_dds_preview_image`, `_show_dds_preview`)
  - Lines 1353–1410: `filter_tree()`, `_run_async()`, `_on_progress()`, `_on_finished()`
  - Lines 1724–1755: `_install_excepthook()` and `main()`
- `build_deb.sh` / `build_flatpak.sh` / `build_appimage.sh` — Linux packaging scripts.

## Verification (Mandatory After Every Edit)
Run headless tests before finishing:
```bash
QT_QPA_PLATFORM=offscreen python test_ba2_manager.py
QT_QPA_PLATFORM=offscreen python test_gui_auto.py
```
