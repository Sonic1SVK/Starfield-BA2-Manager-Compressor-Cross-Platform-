import os, struct, zlib
try:
    import lz4.frame as lz4_frame
except Exception:
    lz4_frame = None

class BSAEntry:
    def __init__(self, name: str, offset: int, raw_size: int, default_compressed: bool, embedded_name: bool):
        self.name = name
        self.offset = offset
        self.compressed = default_compressed ^ bool(raw_size & (1 << 30))
        self.packed_size = raw_size & ~(1 << 30)
        self.size = self.packed_size
        self.embedded_name = embedded_name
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
        self.entries = []
        with open(self.path, "rb") as f:
            if f.read(4) != b"BSA\x00":
                raise ValueError("Neplatný BSA archív.")
            self.version, offset, self.flags, folder_count, file_count, total_folder_len, total_file_len, _ = struct.unpack("<8I", f.read(32))
            if self.version not in (103, 104, 105):
                raise ValueError(f"Nepodporovaná verzia BSA: {self.version}")
            default_comp = bool(self.flags & 0x4)
            embedded_names = bool(self.flags & 0x100) and self.version >= 104
            f.seek(offset)
            rec_fmt = "<QIIQ" if self.version == 105 else "<QII"
            rec_sz = struct.calcsize(rec_fmt)
            folders = [struct.unpack(rec_fmt, f.read(rec_sz)) for _ in range(folder_count)]
            raw_records = []
            for fld in folders:
                cnt = fld[1]
                flen = struct.unpack("<B", f.read(1))[0]
                fname = f.read(flen).rstrip(b"\x00").decode("cp1252", "replace")
                for _ in range(cnt):
                    fhash, fsize, foff = struct.unpack("<QII", f.read(16))
                    raw_records.append((fname, fsize, foff))
            names_blob = f.read(total_file_len).split(b"\x00")
            for idx, (fname, fsize, foff) in enumerate(raw_records):
                fn = names_blob[idx].decode("cp1252", "replace") if idx < len(names_blob) and names_blob[idx] else f"file_{idx}"
                full_name = f"{fname}\\{fn}" if fname else fn
                self.entries.append(BSAEntry(full_name, foff, fsize, default_comp, embedded_names))
        return self.entries

    def extract_bytes(self, entry: BSAEntry) -> bytes:
        with open(self.path, "rb") as f:
            f.seek(entry.offset)
            rem = entry.packed_size
            if entry.embedded_name:
                nlen = struct.unpack("<B", f.read(1))[0]
                f.seek(nlen, 1)
                rem -= (1 + nlen)
            if not entry.compressed:
                data = f.read(rem)
                entry.size = len(data)
                return data
            orig_size, = struct.unpack("<I", f.read(4))
            comp_data = f.read(rem - 4)
            entry.size = orig_size
            if self.version == 105:
                if lz4_frame is None:
                    raise RuntimeError("Skyrim SE/AE BSA vyžaduje LZ4 (pip install lz4).")
                return lz4_frame.decompress(comp_data)
            return zlib.decompress(comp_data)

    def extract(self, out_dir: str, entries=None, progress=None) -> int:
        items = list(entries) if entries is not None else self.entries
        total = len(items)
        for i, e in enumerate(items, 1):
            rel = e.name.replace("\\", os.sep).replace("/", os.sep).lstrip(os.sep)
            dst = os.path.join(out_dir, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(self.extract_bytes(e))
            if progress:
                progress(i, total, e.name)
        return total
