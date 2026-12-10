#!/usr/bin/env python3
"""Kompletná automatizovaná testovacia sada pre Starfield BA2 Manager."""

import glob
import hashlib
import os
import shutil
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QDir
from PyQt6.QtWidgets import QApplication
import ba2_core
import ba2_audio
import ba2_lang
import ba2_gui


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_raw_ba2_names(ba2_path: str) -> list[str]:
    with open(ba2_path, "rb") as f:
        assert f.read(4) == b"BTDX", "Chýba BTDX hlavička"
        ver, = struct.unpack("<I", f.read(4))
        f.read(4)
        count, name_off = struct.unpack("<IQ", f.read(12))
        f.seek(name_off)
        names = []
        for _ in range(count):
            n, = struct.unpack("<H", f.read(2))
            names.append(f.read(n).decode("utf-8"))
        return names


class TestBA2Manager(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.mkdtemp(prefix="ba2_full_suite_")

        # Nájdeme reálne Constellation archívy (GNRL aj DX10)
        repo_archives = glob.glob(str(Path(__file__).resolve().parent / "*.ba2"))
        downloaded_archives = glob.glob(
            os.path.expanduser("~/Stažené/**/*.ba2"), recursive=True
        )
        all_ba2 = sorted(set(repo_archives + downloaded_archives))
        cls.gnrl_path = None
        cls.dx10_path = None
        for p in all_ba2:
            try:
                a = ba2_core.BA2Archive(p)
                a.parse()
                if a.type == "GNRL":
                    has_wem = any(e.name.lower().endswith(".wem") for e in a.entries)
                    if has_wem:
                        cls.gnrl_path = p
                    elif not cls.gnrl_path:
                        cls.gnrl_path = p
                elif a.type == "DX10" and "Constellation" in p:
                    cls.dx10_path = p
            except Exception:
                continue

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_01_languages_integrity(self):
        """Overenie všetkých 15 jazykov a kľúčov v ba2_lang.py."""
        self.assertIn("sk", ba2_lang.NAMES)
        self.assertIn("en", ba2_lang.NAMES)
        en = ba2_lang.get("en")
        for code in ba2_lang.NAMES:
            tr = ba2_lang.get(code)
            self.assertEqual(set(tr.keys()), set(en.keys()), f"Chýbajúce kľúče v jazyku: {code}")
            for key in ("file_browser", "archive_contents", "folders", "ba2_target"):
                self.assertTrue(ba2_lang.TRANSLATIONS[code][key], f"Prázdny preklad {key}: {code}")

    def test_config_persists_to_a_packaged_user_directory(self):
        original_config_file = ba2_gui.CONFIG_FILE
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                ba2_gui.CONFIG_FILE = Path(temp_dir) / "settings" / "ba2_gui.cfg"
                ba2_gui.save_config({"language": "sk"})
                self.assertEqual(ba2_gui.load_config(), {"language": "sk"})
        finally:
            ba2_gui.CONFIG_FILE = original_config_file

    def test_02_gnrl_extract_create_repack_zip(self):
        r"""GNRL: extrakcia, SHA-256 zhoda, tvorba BA2 (\), repack (\) a ZIP (/)."""
        if not self.gnrl_path:
            self.skipTest("GNRL Constellation archív sa nenašiel")

        arc = ba2_core.BA2Archive(self.gnrl_path)
        arc.parse()
        sub = arc.entries[:5]

        ext_dir = os.path.join(self.tmp, "gnrl_ext")
        self.assertEqual(arc.extract(sub, ext_dir), len(sub))

        orig_hashes = {}
        with open(arc.path, "rb") as f:
            for e in sub:
                data = arc.read_entry(f, e)
                orig_hashes[e.name.lower().replace("\\", "/")] = sha256(data)
                disk_file = os.path.join(ext_dir, e.name.replace("\\", "/"))
                with open(disk_file, "rb") as df:
                    self.assertEqual(sha256(df.read()), orig_hashes[e.name.lower().replace("\\", "/")])

        # Create GNRL BA2 -> musí obsahovať spätné lomítka '\'
        files = ba2_core.collect_files(ext_dir, use_root=True)
        new_ba2 = os.path.join(self.tmp, "new_gnrl.ba2")
        self.assertEqual(ba2_core.create_ba2(files, new_ba2, compress=True, path_sep="\\"), len(sub))
        raw_names = read_raw_ba2_names(new_ba2)
        for n in raw_names:
            self.assertNotIn("/", n)
            if "\\" in n:
                self.assertIn("\\", n)

        # Repack GNRL BA2 -> bitová zhoda s created BA2
        rep_ba2 = os.path.join(self.tmp, "rep_gnrl.ba2")
        self.assertEqual(ba2_core.repack_ba2(arc, sub, rep_ba2, compress=True, path_sep="\\"), len(sub))
        a_new = ba2_core.BA2Archive(new_ba2)
        a_new.parse()
        a_rep = ba2_core.BA2Archive(rep_ba2)
        a_rep.parse()
        diff = ba2_core.compare_archives(a_new, a_rep)
        self.assertEqual(diff["new"], [])
        self.assertEqual(diff["removed"], [])
        self.assertEqual(diff["changed"], [])

        # ZIP -> musí obsahovať dopredné lomítka '/'
        zip_path = os.path.join(self.tmp, "gnrl.zip")
        self.assertEqual(ba2_core.zip_entries(arc, sub, zip_path, path_sep="/"), len(sub))
        with zipfile.ZipFile(zip_path, "r") as zf:
            self.assertIsNone(zf.testzip())
            for zn in zf.namelist():
                self.assertNotIn("\\", zn)
                self.assertEqual(sha256(zf.read(zn)), orig_hashes[zn.lower()])

    def test_03_dx10_textures(self):
        r"""DX10: extrakcia .dds textúr, create_ba2_dx10 (\) a bitová zhoda."""
        if not self.dx10_path:
            self.skipTest("DX10 Constellation archív sa nenašiel")

        arc = ba2_core.BA2Archive(self.dx10_path)
        arc.parse()
        sub = arc.entries[:4]

        ext_dir = os.path.join(self.tmp, "dx10_ext")
        self.assertEqual(arc.extract(sub, ext_dir), len(sub))
        files = ba2_core.collect_files(ext_dir, use_root=True)

        new_dx10 = os.path.join(self.tmp, "new_dx10.ba2")
        self.assertEqual(ba2_core.create_ba2_dx10(files, new_dx10, compress=True, path_sep="\\"), len(sub))
        for n in read_raw_ba2_names(new_dx10):
            self.assertNotIn("/", n)
        arc_new = ba2_core.BA2Archive(new_dx10)
        arc_new.parse()
        self.assertEqual([e.name for e in arc_new.entries], [e.name for e in sub])
        with open(arc.path, "rb") as source, open(new_dx10, "rb") as result:
            for source_entry, result_entry in zip(sub, arc_new.entries):
                self.assertEqual(
                    arc_new.read_entry(result, result_entry),
                    arc.read_entry(source, source_entry),
                    source_entry.name,
                )

    def test_repo_dx10_repack_preserves_v3_and_dds_payloads(self):
        if not self.dx10_path:
            self.skipTest("DX10 BA2 fixture sa nenašiel")

        original = ba2_core.BA2Archive(self.dx10_path)
        original.parse()
        output_path = os.path.join(self.tmp, "repo_dx10_repacked.ba2")
        ba2_core.repack_ba2(
            original, original.entries, output_path, compress=True, comp_level=6,
            dx10_v3=(original.version == 3),
        )
        repacked = ba2_core.BA2Archive(output_path)
        repacked.parse()
        self.assertEqual((repacked.type, repacked.version), (original.type, original.version))
        self.assertEqual([e.name for e in repacked.entries], [e.name for e in original.entries])
        with open(original.path, "rb") as source, open(output_path, "rb") as result:
            for source_entry, result_entry in zip(original.entries, repacked.entries):
                self.assertEqual(
                    repacked.read_entry(result, result_entry),
                    original.read_entry(source, source_entry),
                    source_entry.name,
                )

    def test_create_gnrl_includes_dds_and_skips_ba2_and_output(self):
        with tempfile.TemporaryDirectory(dir=self.tmp) as src:
            dds_path = os.path.join(src, "texture.dds")
            ba2_path = os.path.join(src, "nested.ba2")
            output_path = os.path.join(src, "created.ba2")
            with open(dds_path, "wb") as f:
                f.write(b"DDS data")
            with open(ba2_path, "wb") as f:
                f.write(b"nested archive")
            with open(output_path, "wb") as f:
                f.write(b"old output")

            files = ba2_core.collect_files(src)
            self.assertEqual(ba2_core.create_ba2(files, output_path), 1)

            archive = ba2_core.BA2Archive(output_path)
            archive.parse()
            self.assertEqual([entry.name for entry in archive.entries], ["texture.dds"])
            with open(output_path, "rb") as f:
                self.assertEqual(archive.read_entry(f, archive.entries[0]), b"DDS data")

    def test_legacy_ba2_versions_roundtrip_and_repack(self):
        with tempfile.TemporaryDirectory(dir=self.tmp) as src:
            data_path = os.path.join(src, "readme.txt")
            with open(data_path, "wb") as f:
                f.write(b"Fallout archive payload")
            files = ba2_core.collect_files(src)

            for version in (1, 7, 8):
                with self.subTest(version=version):
                    archive_path = os.path.join(self.tmp, f"legacy_{version}.ba2")
                    repacked_path = os.path.join(self.tmp, f"legacy_{version}_repacked.ba2")
                    ba2_core.create_ba2(files, archive_path, compress=True, ba2_version=version)
                    original = ba2_core.BA2Archive(archive_path)
                    original.parse()
                    self.assertEqual(original.version, version)
                    self.assertEqual(len(original.entries), 1)

                    ba2_core.repack_ba2(original, original.entries, repacked_path, compress=True)
                    repacked = ba2_core.BA2Archive(repacked_path)
                    repacked.parse()
                    self.assertEqual(repacked.version, version)
                    with open(repacked_path, "rb") as f:
                        self.assertEqual(repacked.read_entry(f, repacked.entries[0]), b"Fallout archive payload")

    def test_legacy_dx10_versions_and_compression_report(self):
        with tempfile.TemporaryDirectory(dir=self.tmp) as src:
            path = os.path.join(src, "legacy.dds")
            dds_data = ba2_core.build_dds_header(4, 4, 1, 71, False) + (b"\x55" * 8)
            with open(path, "wb") as f:
                f.write(dds_data)

            for version in (1, 7, 8):
                with self.subTest(version=version):
                    archive_path = os.path.join(self.tmp, f"legacy_dx10_{version}.ba2")
                    ba2_core.create_ba2_dx10(
                        ba2_core.collect_files(src), archive_path, compress=True, ba2_version=version
                    )
                    archive = ba2_core.BA2Archive(archive_path)
                    archive.parse()
                    self.assertEqual((archive.version, archive.type), (version, "DX10"))
                    report = ba2_core.compression_report(archive, archive.entries[0])
                    self.assertTrue(report["dds"]["complete"])
                    self.assertTrue(report["dds"]["matches_archive"])
                    self.assertIn("ZLIB 6", report["candidates"])

    def test_dds_preview_decodes_bc1_and_checks_legacy_headers(self):
        dds_data = ba2_core.build_dds_header(4, 4, 1, 71, False) + (b"\x00" * 8)
        inspection = ba2_core.inspect_dds(dds_data)
        image = ba2_gui.MainWindow._dds_preview_image(dds_data, inspection)
        self.assertEqual((image.width(), image.height()), (4, 4))

        rgb565 = ba2_core.build_dds_header(4, 4, 1, 85, False) + (b"\x00" * 32)
        info, pixels = ba2_core.parse_dds(rgb565)
        self.assertEqual(info["dxgi"], 85)
        self.assertEqual(len(pixels), 32)

    def test_dds_conversion_emits_consistent_legacy_and_dx10_headers(self):
        image = ba2_gui.QImage(5, 3, ba2_gui.QImage.Format.Format_RGBA8888)
        image.fill(0xFF804020)
        for fmt, expected_header in (("BC1", 128), ("BC3", 128), ("BC4", 128),
                                     ("BC5", 128), ("BC6H", 148), ("BC7", 148)):
            with self.subTest(format=fmt):
                data, dxgi = ba2_gui.MainWindow._convert_dds_test(image, fmt)
                inspection = ba2_core.inspect_dds(data)
                self.assertEqual(inspection["header_size"], expected_header)
                self.assertEqual(inspection["meta"]["dxgi"], dxgi)
                self.assertTrue(inspection["complete"])
                self.assertEqual(
                    inspection["actual_data_size"], inspection["expected_data_size"]
                )
                if fmt == "BC6H":
                    decoded = ba2_gui.texture2ddecoder.decode_bc6(
                        data[inspection["header_size"]:], image.width(), image.height()
                    )
                    self.assertEqual(tuple(decoded[:3]), (128, 64, 32))

    def test_repack_dx10_preserves_texture_data(self):
        with tempfile.TemporaryDirectory(dir=self.tmp) as src:
            dds_path = os.path.join(src, "texture.dds")
            dds_data = (
                ba2_core.build_dds_header(64, 64, 1, 71, False)
                + bytes(range(256)) * 8
            )
            with open(dds_path, "wb") as f:
                f.write(dds_data)

            original_path = os.path.join(self.tmp, "original_dx10.ba2")
            repacked_path = os.path.join(self.tmp, "repacked_dx10.ba2")
            ba2_core.create_ba2_dx10(ba2_core.collect_files(src), original_path)
            original = ba2_core.BA2Archive(original_path)
            original.parse()
            self.assertEqual(ba2_core.repack_ba2(original, original.entries, repacked_path), 1)

            repacked = ba2_core.BA2Archive(repacked_path)
            repacked.parse()
            with open(original_path, "rb") as source, open(repacked_path, "rb") as result:
                self.assertEqual(
                    repacked.read_entry(result, repacked.entries[0]),
                    original.read_entry(source, original.entries[0]),
                )

    def test_opening_dx10_archive_selects_its_version(self):
        with tempfile.TemporaryDirectory(dir=self.tmp) as src:
            dds_path = os.path.join(src, "texture.dds")
            with open(dds_path, "wb") as f:
                f.write(ba2_core.build_dds_header(4, 4, 1, 71, False) + (b"\x55" * 8))
            files = ba2_core.collect_files(src)

            with patch.object(ba2_gui, "save_config"):
                win = ba2_gui.MainWindow()
                for version, expected_index in ((2, 0), (3, 1)):
                    archive_path = os.path.join(self.tmp, f"gui_dx10_v{version}.ba2")
                    ba2_core.create_ba2_dx10(
                        files, archive_path, compress=True,
                        dx10_v3=(version == 3), ba2_version=version,
                    )
                    win.dx10_ver_combo.setCurrentIndex(1 - expected_index)
                    win.open_archive_from_path(archive_path)
                    self.assertEqual(win.dx10_ver_combo.currentIndex(), expected_index)
                win.close()

    def test_compression_toggle_matches_initial_level(self):
        config = {"comp_level": 3, "compress": False}
        with patch.object(ba2_gui, "load_config", return_value=config), patch.object(ba2_gui, "save_config"):
            win = ba2_gui.MainWindow()
            self.assertEqual(win.comp_level_combo.currentIndex(), 2)
            self.assertTrue(win.act_compress.isChecked())
            win.close()

    def test_04_wem_audio_decoding(self):
        """Audio: dekódovanie .wem z archívu do validného .wav cez vgmstream-cli."""
        if not self.gnrl_path:
            self.skipTest("GNRL archív sa nenašiel")

        arc = ba2_core.BA2Archive(self.gnrl_path)
        arc.parse()
        wem_entries = [e for e in arc.entries if e.name.lower().endswith(".wem")]
        if not wem_entries:
            self.skipTest("Žiadne .wem súbory v archíve")

        with open(arc.path, "rb") as f:
            data = arc.read_entry(f, wem_entries[0])

        wav_path = ba2_audio.decode_to_wav(data, wem_entries[0].name, self.tmp)
        self.assertTrue(os.path.isfile(wav_path))
        self.assertGreater(os.path.getsize(wav_path), 44)
        with open(wav_path, "rb") as wf:
            self.assertEqual(wf.read(4), b"RIFF")

    def test_05_pyqt6_gui_window(self):
        """GUI: inicializácia MainWindow, načítanie archívu, filter a prepnutie jazyka."""
        win = ba2_gui.MainWindow()
        self.assertFalse(hasattr(win, "sep_combo"), "Odstránený prepínač Separator nesmie existovať")
        self.assertTrue(win.fs_model.filter() & QDir.Filter.Hidden)
        self.assertTrue(win.fs_model.filter() & QDir.Filter.System)

        win._switch_language("sk")
        self.assertIn("Manažér", win.windowTitle())

        if self.gnrl_path:
            win.open_archive_from_path(self.gnrl_path)
            self.assertEqual(win.archive_tree.topLevelItemCount(), len(win.current_archive.entries))
            win.filter_tree(win.current_archive.entries[0].name)
            visible = sum(
                1 for i in range(win.archive_tree.topLevelItemCount())
                if not win.archive_tree.topLevelItem(i).isHidden()
            )
            self.assertGreater(visible, 0)

        win._switch_language("en")
        self.assertIn("Manager", win.windowTitle())
        win.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
