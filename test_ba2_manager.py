import pathlib
import os
import struct
import tempfile
import unittest
import zipfile
import zlib

import lz4.frame
import ba2_core
import bsa_core


def _build_synthetic_bsa(path: str, version: int = 104, files: dict[str, bytes] | None = None, compressed: bool = True):
    """Vytvorí platný syntetický BSA archív (v104 zlib alebo v105 LZ4) pre testy."""
    if files is None:
        files = {
            "textures/test.dds": b"DDS " + b"\x00" * 124,
            "scripts/hello.txt": b"Hello from BSA!",
        }

    folders: dict[str, list[tuple[str, bytes]]] = {}
    for rel_path, payload in files.items():
        norm = rel_path.replace("\\", "/")
        if "/" in norm:
            fld, fn = norm.rsplit("/", 1)
        else:
            fld, fn = "", norm
        folders.setdefault(fld, []).append((fn, payload))

    folder_items = list(folders.items())
    folder_count = len(folder_items)
    file_count = sum(len(v) for _, v in folder_items)

    flags = 0x1 | 0x2 | (0x4 if compressed else 0)
    header_size = 36
    rec_size = 24 if version == 105 else 16

    folder_records_size = folder_count * rec_size
    file_blocks_size = sum(1 + len(fld.encode("cp1252")) + 1 + len(flist) * 16 for fld, flist in folder_items)
    names_blob = b"".join(fn.encode("cp1252") + b"\x00" for _, flist in folder_items for fn, _ in flist)
    total_folder_len = sum(len(fld.encode("cp1252")) + 1 for fld, _ in folder_items)
    total_file_len = len(names_blob)

    data_offset = header_size + folder_records_size + file_blocks_size + total_file_len
    cur_offset = data_offset

    encoded_blobs = []
    file_meta = []
    for fld, flist in folder_items:
        f_entries = []
        for fn, raw in flist:
            if compressed:
                comp = lz4.frame.compress(raw) if version == 105 else zlib.compress(raw)
                blob = struct.pack("<I", len(raw)) + comp
            else:
                blob = raw
            f_entries.append((fn, len(blob), cur_offset))
            encoded_blobs.append(blob)
            cur_offset += len(blob)
        file_meta.append((fld, f_entries))

    with open(path, "wb") as f:
        f.write(b"BSA\x00")
        f.write(struct.pack("<8I", version, header_size, flags, folder_count, file_count, total_folder_len, total_file_len, 0))
        for idx, (fld, f_entries) in enumerate(file_meta):
            if version == 105:
                f.write(struct.pack("<QIIQ", idx + 1, len(f_entries), 0, 0))
            else:
                f.write(struct.pack("<QII", idx + 1, len(f_entries), 0))
        for fld, f_entries in file_meta:
            fb = fld.encode("cp1252") + b"\x00"
            f.write(struct.pack("<B", len(fb)) + fb)
            for idx, (fn, sz, off) in enumerate(f_entries):
                f.write(struct.pack("<QII", idx + 100, sz, off))
        f.write(names_blob)
        for blob in encoded_blobs:
            f.write(blob)


class TestArchiveManagers(unittest.TestCase):
    def test_ba2_roundtrip_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src", "Data", "Scripts")
            os.makedirs(src)
            sample = os.path.join(src, "test.pex")
            with open(sample, "wb") as f:
                f.write(b"PEX_DATA_12345")

            ba2_path = os.path.join(tmp, "Test - Main.ba2")
            files = ba2_core.collect_files(os.path.join(tmp, "src"), use_root=True)
            ba2_core.create_ba2(files, ba2_path, compress=True, comp_level=6)

            arc = ba2_core.BA2Archive(ba2_path)
            arc.parse()
            self.assertEqual(len(arc.entries), 1)

            out_dir = os.path.join(tmp, "out")
            arc.extract(arc.entries, out_dir)
            extracted = os.path.join(out_dir, "Data", "Scripts", "test.pex")
            self.assertTrue(os.path.isfile(extracted))
            with open(extracted, "rb") as f:
                self.assertEqual(f.read(), b"PEX_DATA_12345")

            with self.assertRaises(ba2_core.BA2Error):
                ba2_core.BA2Archive._safe_join(out_dir, r"..\..\evil.txt")

    def test_bsa_v104_and_v105_extract_read_zip(self):
        for ver in (104, 105):
            with tempfile.TemporaryDirectory() as tmp:
                bsa_path = os.path.join(tmp, f"test_{ver}.bsa")
                _build_synthetic_bsa(bsa_path, version=ver, compressed=True)

                arc = bsa_core.BSAArchive(bsa_path)
                entries = arc.parse()
                self.assertEqual(len(entries), 2)

                with open(bsa_path, "rb") as f:
                    raw = arc.read_entry(f, entries[1])
                self.assertEqual(raw, b"Hello from BSA!")

                out_dir = os.path.join(tmp, "extracted")
                count = arc.extract(entries, out_dir)
                self.assertEqual(count, 2)
                self.assertTrue(os.path.isfile(os.path.join(out_dir, "scripts", "hello.txt")))

                zip_path = os.path.join(tmp, "out.zip")
                ba2_core.zip_entries(arc, entries, zip_path, path_sep="/")
                with zipfile.ZipFile(zip_path, "r") as zf:
                    self.assertIn("scripts/hello.txt", zf.namelist())
                    self.assertEqual(zf.read("scripts/hello.txt"), b"Hello from BSA!")

    def test_bsa_path_traversal_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            bsa_path = os.path.join(tmp, "malicious.bsa")
            _build_synthetic_bsa(
                bsa_path,
                version=104,
                files={r"..\..\escaped\pwn.txt": b"evil"},
                compressed=False,
            )
            arc = bsa_core.BSAArchive(bsa_path)
            arc.parse()

            out_dir = os.path.join(tmp, "safe_out")
            os.makedirs(out_dir)
            with self.assertRaises(ba2_core.BA2Error):
                arc.extract(arc.entries, out_dir)
            self.assertFalse(os.path.exists(os.path.join(tmp, "escaped", "pwn.txt")))



    def test_bsa_backslash_folders_and_compare(self):
        with tempfile.TemporaryDirectory() as tmp:
            bsa1 = os.path.join(tmp, "a.bsa")
            bsa2 = os.path.join(tmp, "b.bsa")
            files = {r"meshes\actors\character\test.nif": b"NIF_PAYLOAD_DATA"}
            _build_synthetic_bsa(bsa1, version=104, files=files, compressed=True)
            _build_synthetic_bsa(bsa2, version=104, files=files, compressed=False)

            a1 = bsa_core.BSAArchive(bsa1)
            a1.parse()
            self.assertEqual(a1.entries[0].name, "meshes/actors/character/test.nif")

            a2 = bsa_core.BSAArchive(bsa2)
            a2.parse()
            diff = ba2_core.compare_archives(a1, a2)
            self.assertEqual(diff["changed"], [])
            self.assertEqual(diff["same"], 1)

    def test_dxgi_validation_and_truncated_ba2(self):
        hdr = bytearray(148)
        hdr[0:4] = b"DDS "
        struct.pack_into("<I", hdr, 4, 124)
        struct.pack_into("<I", hdr, 8, 0x1007)
        struct.pack_into("<I", hdr, 12, 4)
        struct.pack_into("<I", hdr, 16, 4)
        struct.pack_into("<I", hdr, 28, 1)
        struct.pack_into("<I", hdr, 76, 32)
        struct.pack_into("<I", hdr, 80, 0x4)
        hdr[84:88] = b"DX10"
        struct.pack_into("<I", hdr, 128, 11)
        struct.pack_into("<I", hdr, 132, 3)
        struct.pack_into("<I", hdr, 140, 1)
        with self.assertRaises(ba2_core.BA2Error):
            ba2_core.parse_dds(bytes(hdr) + b"\x00" * 64, "bad_dxgi11.dds")

        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src", "Data")
            os.makedirs(src)
            sample = os.path.join(src, "big.bin")
            with open(sample, "wb") as f:
                f.write(b"A" * 1000)
            ba2_path = os.path.join(tmp, "trunc.ba2")
            ba2_core.create_ba2(ba2_core.collect_files(os.path.join(tmp, "src")), ba2_path, compress=False)
            raw = bytearray(pathlib.Path(ba2_path).read_bytes())
            pathlib.Path(ba2_path).write_bytes(bytes(raw[:-500]))
            arc = ba2_core.BA2Archive(ba2_path)
            arc.parse()
            with self.assertRaises(ba2_core.BA2Error):
                arc.extract(arc.entries, os.path.join(tmp, "out"))

if __name__ == "__main__":
    unittest.main()

