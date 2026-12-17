import os
import struct
import zlib

from ba2_core import BA2Archive, BA2Error, _CaseResolver

try:
    import lz4.frame as lz4_frame
except Exception:
    lz4_frame = None


def _exact(f, n: int) -> bytes:
    data = f.read(n) if n >= 0 else b""
    if len(data) != n:
        raise BA2Error("BSA archiv je skrateny alebo poskodeny.")
    return data

class BSAEntry:
    def __init__(self, name: str, offset: int, raw_size: int, default_compressed: bool, embedded_name: bool):
        self.name = name
        self.ext = os.path.splitext(name)[1].lstrip(".").lower()
        self.offset = offset
        self.compressed = default_compressed ^ bool(raw_size & (1 << 30))
        self.packed_size = raw_size & ~(1 << 30)
        self.size = self.packed_size
        self.embedded_name = embedded_name
        self.dx10 = False
        self.chunks = []


class BSAArchive:
    def __init__(self, path: str):
        self.path = path
        self.type = "BSA"
        self.version = 0
        self.compression = 0
        self.flags = 0
        self.entries = []

    def parse(self):
        try:
            return self._parse()
        except struct.error:
            raise BA2Error("BSA archiv je skrateny alebo poskodeny.")

    def _parse(self):
        self.entries = []
        with open(self.path, "rb") as f:
            if _exact(f, 4) != b"BSA\x00":
                raise BA2Error("Neplatny BSA archiv.")
            self.version, offset, self.flags, folder_count, file_count, total_folder_len, total_file_len, _ = struct.unpack("<8I", _exact(f, 32))
            if self.version not in (103, 104, 105):
                raise ValueError(f"Nepodporovana verzia BSA: {self.version}")
            default_comp = bool(self.flags & 0x4)
            embedded_names = bool(self.flags & 0x100) and self.version >= 104
            f.seek(offset)
            rec_fmt = "<QIIQ" if self.version == 105 else "<QII"
            rec_sz = struct.calcsize(rec_fmt)
            folders = [struct.unpack(rec_fmt, f.read(rec_sz)) for _ in range(folder_count)]
            raw_records = []
            for fld in folders:
                cnt = fld[1]
                if self.flags & 0x1:
                    flen = struct.unpack("<B", f.read(1))[0]
                    fname = f.read(flen).rstrip(b"\x00").decode("cp1252", "replace").replace("\\", "/")
                else:
                    fname = ""
                for _ in range(cnt):
                    fhash, fsize, foff = struct.unpack("<QII", f.read(16))
                    raw_records.append((fname, fsize, foff))
            names_blob = f.read(total_file_len).split(b"\x00")
            for idx, (fname, fsize, foff) in enumerate(raw_records):
                fn = names_blob[idx].decode("cp1252", "replace") if idx < len(names_blob) and names_blob[idx] else f"file_{idx}"
                full_name = f"{fname}/{fn}" if fname else fn
                self.entries.append(BSAEntry(full_name, foff, fsize, default_comp, embedded_names))
        return self.entries

    def read_entry(self, f, entry: BSAEntry) -> bytes:
        f.seek(entry.offset)
        rem = entry.packed_size
        if entry.embedded_name:
            nlen = struct.unpack("<B", _exact(f, 1))[0]
            _exact(f, nlen)
            rem -= (1 + nlen)
        if not entry.compressed:
            data = _exact(f, rem)
            entry.size = len(data)
            return data
        orig_size, = struct.unpack("<I", _exact(f, 4))
        comp_data = _exact(f, rem - 4)
        entry.size = orig_size
        if len(comp_data) < rem - 4:
            raise BA2Error("BSA archiv je skrateny alebo poskodeny.")
        if self.version == 105:
            if lz4_frame is None:
                raise RuntimeError("Skyrim SE/AE BSA vyzaduje LZ4 (pip install lz4).")
            return lz4_frame.decompress(comp_data)
        return zlib.decompress(comp_data)

    def extract_bytes(self, entry: BSAEntry) -> bytes:
        with open(self.path, "rb") as f:
            return self.read_entry(f, entry)

    def extract(self, entries, out_dir: str, progress=None) -> int:
        items = list(entries) if entries is not None else self.entries
        total = len(items)
        resolver = _CaseResolver()
        with open(self.path, "rb") as f:
            for i, e in enumerate(items, 1):
                data = self.read_entry(f, e)
                dst = BA2Archive._safe_join(out_dir, e.name, resolver)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                BA2Archive._write_file(dst, data)
                if progress:
                    progress(i, total)
        return total
