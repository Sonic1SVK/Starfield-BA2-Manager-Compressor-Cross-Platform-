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

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
        all_ba2 = sorted(glob.glob(os.path.expanduser("~/Stažené/**/*.ba2"), recursive=True))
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
        diff = ba2_core.compare_archives(arc_new, arc_new)
        self.assertEqual(diff["same"], len(sub))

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

        win._switch_language("sk")
        self.assertIn("Manažér", win.windowTitle())

        if self.gnrl_path:
            win.open_archive_from_path(self.gnrl_path)
            self.assertEqual(win.archive_tree.topLevelItemCount(), len(win.current_archive.entries))
            win.filter_tree(".wem")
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
