"""Jadro pre Starfield BA2 archívy: čítanie, export, prebalenie, tvorba (GNRL aj DX10) a ZIP.

Hlavička:
  'BTDX'(4) | version u32 | type 4B ('GNRL'/'DX10') | file_count u32 | name_table_offset u64
  version >= 2: + u64 ;  version == 3: + u32 (compression: 0 = zlib, 3 = LZ4)
GNRL záznam (36 B): nameHash, ext[4], dirHash, flags, offset u64, packed u32, size u32, 0xBAADF00D
DX10 záznam (24 B + n*24 B chunkov): nameHash, ext[4], dirHash, u8 unk, u8 nChunks, u16 chunkHdr(24),
  u16 height, u16 width, u8 mips, u8 dxgi, u16 flags(bit0 = cubemap, vyšší bajt = tileMode);
  chunk: offset u64, packed u32, size u32, startMip u16, endMip u16, 0xBAADF00D
"""
import fnmatch
import os
import re
import shutil
import struct
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Callable, List, Optional

try:
    import lz4.block as lz4_block  # pip install lz4
except ImportError:
    lz4_block = None

Progress = Optional[Callable[[int, int], None]]

# Oddeľovač ciest v tabuľke názvov BA2 a v ZIPe. Predvolene '\\' (Windows / spôsob zápisu
# Bethesdy), nezávisle od OS. Pri čítaní sa obe formy normalizujú na '/'.
PATH_SEP = "\\"


def _check_sep(sep: str) -> str:
    if sep not in ("\\", "/"):
        raise BA2Error("Oddeľovač ciest musí byť '\\' alebo '/'.")
    return sep


class BA2Error(Exception):
    pass


# ----------------------------------------------------------------- DDS / DXGI
_BLOCK_BYTES = {70: 8, 71: 8, 72: 8, 73: 16, 74: 16, 75: 16, 76: 16, 77: 16, 78: 16,
                79: 8, 80: 8, 81: 8, 82: 16, 83: 16, 84: 16, 94: 16, 95: 16, 96: 16,
                97: 16, 98: 16, 99: 16}
_BPP = {2: 128, 10: 64, 24: 32, 26: 32, 28: 32, 29: 32, 34: 32, 35: 32,
        41: 32, 49: 16, 54: 16, 56: 16, 61: 8, 65: 8, 67: 32, 85: 16,
        86: 16, 87: 32, 88: 32, 89: 32, 91: 32, 93: 32}
_LEGACY_FOURCC = {b"DXT1": 71, b"DXT2": 74, b"DXT3": 74, b"DXT4": 77, b"DXT5": 77,
                  b"ATI1": 80, b"BC4U": 80, b"BC4S": 81, b"ATI2": 83,
                  b"BC5U": 83, b"BC5S": 84}


def mip_size(dxgi: int, w: int, h: int) -> int:
    if dxgi in _BLOCK_BYTES:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * _BLOCK_BYTES[dxgi]
    if dxgi in _BPP:
        return w * h * _BPP[dxgi] // 8
    return 0


# Formáty, ktoré sa dajú zapísať starou (DX9) hlavičkou bez DX10 rozšírenia.
# Staré prehliadače (Okular/KImageFormats, Windows náhľady, staršie editory) DX10 hlavičku
# nevedia čítať, preto ju používame len tam, kde inak nejde (BC6H, BC7, sRGB, …).
_LEGACY_WRITE = {71: b"DXT1", 74: b"DXT3", 77: b"DXT5", 80: b"ATI1", 83: b"ATI2"}
# nekomprimované: dxgi -> (pf_flags, bitcount, R, G, B, A)
_LEGACY_RGB = {28: (0x41, 32, 0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000),
               85: (0x40, 16, 0xF800, 0x07E0, 0x001F, 0),
               86: (0x41, 16, 0x7C00, 0x03E0, 0x001F, 0x8000),
               87: (0x41, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000),
               88: (0x40, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0x00000000)}


def build_dds_header(width: int, height: int, mips: int, dxgi: int, cubemap: bool,
                     legacy: bool = True) -> bytes:
    """DDS hlavička pre dáta z BA2. S legacy=True sa použije stará 128-bajtová hlavička
    všade, kde to formát dovoľuje; inak 128 B + 20 B DX10 rozšírenie."""
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000
    pitch = 0
    if dxgi in _BLOCK_BYTES:
        flags |= 0x80000
        pitch = mip_size(dxgi, width, height)
    elif dxgi in _BPP:
        flags |= 0x8
        pitch = width * _BPP[dxgi] // 8
    caps = 0x1000
    if mips > 1 or cubemap:
        caps |= 0x8 | 0x400000
    caps2 = 0xFE00 if cubemap else 0
    use_legacy = legacy and (dxgi in _LEGACY_WRITE or dxgi in _LEGACY_RGB)
    if not use_legacy:
        pixfmt = struct.pack("<II4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0)
    elif dxgi in _LEGACY_WRITE:
        pixfmt = struct.pack("<II4s5I", 32, 4, _LEGACY_WRITE[dxgi], 0, 0, 0, 0, 0)
    else:
        pf, bits, r, g, b, a = _LEGACY_RGB[dxgi]
        pixfmt = struct.pack("<8I", 32, pf, 0, bits, r, g, b, a)
    out = (b"DDS " + struct.pack("<7I", 124, flags, height, width, pitch, 0, mips)
           + b"\0" * 44 + pixfmt + struct.pack("<5I", caps, caps2, 0, 0, 0))
    if not use_legacy:
        out += struct.pack("<5I", dxgi, 3, 4 if cubemap else 0, 1, 0)
    return out


def _dds_meta(data: bytes, label: str = ""):
    """Z hlavičky .dds vráti (meta, offset_pixelových_dát). Stačí prvých 148 bajtov."""
    if len(data) < 128 or data[:4] != b"DDS ":
        raise BA2Error(f"Neplatný DDS súbor: {label}")
    header_size, flags, height, width, _p, _d, mips = struct.unpack_from("<7I", data, 4)
    if header_size != 124:
        raise BA2Error(f"Neplatná veľkosť DDS hlavičky: {label}")
    pf_flags, fourcc = struct.unpack_from("<I4s", data, 80)
    bitcount, rmask = struct.unpack_from("<II", data, 88)
    caps2, = struct.unpack_from("<I", data, 112)
    cubemap = bool(caps2 & 0x200)
    offset = 128
    if pf_flags & 4 and fourcc == b"DX10":
        if len(data) < 148:
            raise BA2Error(f"Neplatný DDS súbor: {label}")
        dxgi, dimension, misc, arr = struct.unpack_from("<4I", data, 128)
        offset = 148
        if dimension != 3:
            raise BA2Error(f"Nepodporovaný rozmer DDS textúry: {label}")
        if arr != 1:
            raise BA2Error(f"Textúrové polia (array) nie sú podporované: {label}")
        cubemap = cubemap or bool(misc & 4)
    elif pf_flags & 4:
        dxgi = _LEGACY_FOURCC.get(fourcc)
        if dxgi is None:
            raise BA2Error(f"Nepodporovaný DDS formát {fourcc!r}: {label}")
    elif pf_flags & 0x40 and bitcount == 32 and rmask in (0xFF, 0xFF0000):
        dxgi = 28 if rmask == 0xFF else (87 if pf_flags & 1 else 88)
    elif bitcount == 8 and (pf_flags & (0x20000 | 0x40 | 0x2)):
        dxgi = 65 if (pf_flags & 0x2) and not (pf_flags & (0x20000 | 0x40)) else 61
    elif pf_flags & 0x40 and bitcount == 16 and rmask == 0xF800:
        dxgi = 85
    elif pf_flags & 0x40 and bitcount == 16 and rmask == 0x7C00:
        dxgi = 86
    elif bitcount == 16 and (pf_flags & (0x20000 | 0x40)):
        dxgi = 49
    else:
        raise BA2Error(f"Nepodporovaný DDS formát (flags={hex(pf_flags)}, bpp={bitcount}, rmask={hex(rmask)}): {label}")
    if not (0 < width < 65536 and 0 < height < 65536):
        raise BA2Error(f"Neplatné rozmery textúry: {label}")
    if not mip_size(dxgi, 1, 1):
        raise BA2Error(f"Nepodporovaný DXGI formát {dxgi}: {label}")
    mips = max(1, mips) if flags & 0x20000 else 1
    meta = {"width": width, "height": height, "mips": mips, "dxgi": dxgi,
            "tile": 0x0801 if cubemap else 0x0800}
    return meta, offset


def parse_dds(data: bytes, label: str = ""):
    """Vráti (meta, pixelové_dáta) z .dds súboru."""
    meta, offset = _dds_meta(data, label)
    body = data[offset:]
    w, h, mips, dxgi = meta["width"], meta["height"], meta["mips"], meta["dxgi"]
    if mip_size(dxgi, w, h):
        expected = sum(mip_size(dxgi, max(1, w >> i), max(1, h >> i))
                       for i in range(mips)) * (6 if meta["tile"] & 1 else 1)
        if len(body) < expected:
            raise BA2Error(f"DDS súbor je neúplný: {label}")
        body = body[:expected]
    return meta, body


def inspect_dds(data: bytes, label: str = "") -> dict:
    """Validate a DDS header and report expected versus actual top-level surface data."""
    meta, header_size = _dds_meta(data, label)
    mip_sizes = [
        mip_size(meta["dxgi"], max(1, meta["width"] >> level), max(1, meta["height"] >> level))
        for level in range(meta["mips"])
    ]
    expected = sum(mip_sizes) * (6 if meta["tile"] & 1 else 1)
    actual = len(data) - header_size
    return {
        "meta": meta,
        "header_size": header_size,
        "expected_data_size": expected,
        "actual_data_size": actual,
        "complete": bool(expected) and actual >= expected,
        "trailing_data_size": max(0, actual - expected) if expected else 0,
    }


# Delenie textúry na chunky – zistené z reálneho Starfield archívu (Archive2):
# mipmapy s veľkosťou >= 128 KiB majú každá vlastný chunk, zvyšné malé sú spolu v poslednom.
CHUNK_MIN_BYTES = 128 * 1024


def chunk_plan(meta: dict):
    """[(startMip, endMip, bajty), ...] pre jednu textúru."""
    w, h, mips, dxgi = meta["width"], meta["height"], meta["mips"], meta["dxgi"]
    sizes = [mip_size(dxgi, max(1, w >> i), max(1, h >> i)) for i in range(mips)]
    if meta["tile"] & 1 or not sizes[0]:           # cubemapa / neznámy formát: jeden chunk
        return [(0, mips - 1, sum(sizes) * (6 if meta["tile"] & 1 else 1))]
    plan, i = [], 0
    while i < mips - 1 and sizes[i] >= CHUNK_MIN_BYTES:
        plan.append((i, i, sizes[i]))
        i += 1
    plan.append((i, mips - 1, sum(sizes[i:])))
    return plan


# ---------------------------------------------------------------- hash
_CRC_TABLE = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ 0xEDB88320 if _c & 1 else _c >> 1
    _CRC_TABLE.append(_c)


def bethesda_crc(data: bytes) -> int:
    """CRC32 (init 0, bez finálneho XOR) – overené na reálnom Starfield BA2."""
    c = 0
    for b in data:
        c = _CRC_TABLE[(c ^ b) & 0xFF] ^ (c >> 8)
    return c


# ---------------------------------------------------------------- čítanie
@dataclass
class BA2Entry:
    index: int
    name: str
    ext: str
    offset: int = 0
    packed_size: int = 0      # 0 = nekomprimované
    size: int = 0             # rozbalená veľkosť (pri DX10 veľkosť výsledného .dds)
    dx10: bool = False
    chunks: list = field(default_factory=list)   # DX10: (offset, packed, size, startMip, endMip)
    width: int = 0
    height: int = 0
    mips: int = 0
    dxgi: int = 0
    tile: int = 0x0800


class BA2Archive:
    def __init__(self, path: str):
        self.path = path
        self.version = 0
        self.type = ""
        self.compression = 0  # 0 = zlib, 3 = lz4
        self.entries: List[BA2Entry] = []

    def parse(self) -> None:
        try:
            self._parse()
        except struct.error:
            raise BA2Error("Archív je poškodený alebo neúplný.")

    def _parse(self) -> None:
        file_size = os.path.getsize(self.path)
        with open(self.path, "rb") as f:
            if f.read(4) != b"BTDX":
                raise BA2Error("Neplatný BA2 (chýba BTDX hlavička).")
            self.version, = struct.unpack("<I", f.read(4))
            self.type = f.read(4).decode("ascii", "ignore")
            count, name_offset = struct.unpack("<IQ", f.read(12))
            if self.version not in (1, 2, 3, 7, 8):
                raise BA2Error(f"Nepodporovaná verzia BA2: {self.version}.")
            if self.version in (2, 3):
                f.read(8)
            if self.version == 3:
                self.compression, = struct.unpack("<I", f.read(4))
            if self.type not in ("GNRL", "DX10"):
                raise BA2Error(f"Nepodporovaný typ archívu: {self.type!r}")

            self.entries = []
            for i in range(count):
                if self.type == "GNRL":
                    _h, ext, _d, _fl, off, packed, size, _pad = struct.unpack(
                        "<I4sIIQIII", f.read(36))
                    self.entries.append(BA2Entry(
                        i, f"file_{i:08X}", ext.strip(b"\0").decode("ascii", "ignore"),
                        off, packed, size))
                else:
                    _h, ext, _d = struct.unpack("<I4sI", f.read(12))
                    _u, nchunks, chs, hgt, wid, mips, fmt, tile = struct.unpack("<BBHHHBBH", f.read(12))
                    e = BA2Entry(i, f"tex_{i:08X}.dds", ext.strip(b"\0").decode("ascii", "ignore"),
                                 dx10=True, width=wid, height=hgt, mips=mips, dxgi=fmt, tile=tile)
                    for _ in range(nchunks):
                        raw = f.read(chs or 24)
                        off, packed, size, s, en, _pad = struct.unpack_from("<QIIHHI", raw)
                        e.chunks.append((off, packed, size, s, en))
                    if e.chunks:
                        e.offset = e.chunks[0][0]
                    e.size = len(build_dds_header(wid, hgt, mips, fmt, bool(tile & 1))) + sum(c[2] for c in e.chunks)
                    e.packed_size = sum(c[1] for c in e.chunks)
                    self.entries.append(e)

            if 0 < name_offset < file_size:
                f.seek(name_offset)
                for e in self.entries:
                    raw = f.read(2)
                    if len(raw) < 2:
                        break
                    n, = struct.unpack("<H", raw)
                    data = f.read(n)
                    if len(data) < n:
                        break
                    e.name = data.decode("utf-8", "replace").replace("\\", "/")

    # --------------------------------------------------------------- dáta
    def _decompress(self, data: bytes, packed: int, size: int) -> bytes:
        if len(data) != (packed or size):
            raise BA2Error("Archív je skrátený alebo poškodený.")
        if packed == 0:
            return data
        if self.compression == 3:
            if lz4_block is None:
                raise BA2Error("Archív používa LZ4 – nainštaluj: pip install lz4")
            return lz4_block.decompress(data, uncompressed_size=size)
        try:
            return zlib.decompress(data)
        except zlib.error as e:
            if lz4_block is not None:
                try:
                    return lz4_block.decompress(data, uncompressed_size=size)
                except Exception:
                    pass
            if packed == size and len(data) == size:
                return data
            raise BA2Error(f"Chyba dekompresie: {e}")

    def read_entry(self, f, e: BA2Entry) -> bytes:
        """Rozbalené dáta súboru; pri DX10 kompletný .dds (hlavička + pixely)."""
        if e.dx10:
            parts = [build_dds_header(e.width, e.height, e.mips, e.dxgi, bool(e.tile & 1))]
            for off, packed, size, _s, _e in e.chunks:
                f.seek(off)
                parts.append(self._decompress(f.read(packed or size), packed, size))
            return b"".join(parts)
        f.seek(e.offset)
        return self._decompress(f.read(e.packed_size or e.size), e.packed_size, e.size)

    @staticmethod
    def _safe_join(base: str, rel: str, resolver: "Optional[_CaseResolver]" = None) -> str:
        rel = rel.replace("\\", "/").lstrip("/")
        path = resolver.resolve(base, rel) if resolver else os.path.join(base, rel)
        target = os.path.realpath(path)
        if not target.startswith(os.path.realpath(base) + os.sep):
            raise BA2Error(f"Nebezpečná cesta v archíve: {rel}")
        return target

    @staticmethod
    def _write_file(target: str, data: bytes) -> None:
        try:
            with open(target, "wb") as out:
                out.write(data)
        except PermissionError:
            # existujúci súbor len na čítanie – odstránime ho a zapíšeme nanovo
            os.remove(target)
            with open(target, "wb") as out:
                out.write(data)

    def extract(self, entries: List[BA2Entry], out_dir: str, progress: Progress = None) -> int:
        """Exportuje súbory. Cesty v BA2 nerozlišujú veľkosť písmen, preto sa použijú už
        existujúce priečinky a súbory s inou veľkosťou písmen (Textures vs textures) a prepíšu sa."""
        done = 0
        resolver = _CaseResolver()
        with open(self.path, "rb") as f:
            for n, e in enumerate(entries, 1):
                data = self.read_entry(f, e)
                target = self._safe_join(out_dir, e.name, resolver)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                self._write_file(target, data)
                done += 1
                if progress:
                    progress(n, len(entries))
        return done


class _CaseResolver:
    """Hľadá existujúce položky bez ohľadu na veľkosť písmen (s cache po priečinkoch)."""

    def __init__(self):
        self._dirs = {}

    def _names(self, d):
        if d not in self._dirs:
            try:
                listing = os.listdir(d)
            except OSError:
                listing = []
            self._dirs[d] = (set(listing), {n.lower(): n for n in listing})
        return self._dirs[d]

    def resolve(self, base: str, rel: str) -> str:
        cur = base
        for part in (p for p in rel.split("/") if p):
            exact, lower = self._names(cur)
            if part in exact:
                real = part
            elif part.lower() in lower:
                real = lower[part.lower()]
            else:
                real = part
                exact.add(part)
                lower[part.lower()] = part
            cur = os.path.join(cur, real)
        return cur


# ---------------------------------------------------------------- výber súborov
def _root_prefix(src: str, use_root: bool) -> str:
    if use_root:
        return ""
    base = os.path.basename(os.path.abspath(src).rstrip("\\/"))
    return base + "/" if base else ""


def collect_files(src: str, use_root: bool = True):
    """use_root=True : cesty v archíve sú relatívne k zdrojovému priečinku (priečinok = koreň).
    use_root=False: názov zdrojového priečinka ostane prvou zložkou cesty.
    Absolútna cesta sa do archívu nikdy nedostane."""
    src = os.path.abspath(src)
    prefix = _root_prefix(src, use_root)
    files = []
    for root, _, names in os.walk(src):
        for n in names:
            full = os.path.join(root, n)
            files.append((full, prefix + os.path.relpath(full, src).replace("\\", "/")))
    files.sort(key=lambda x: x[1].lower())
    return files


def example_path(src: str, use_root: bool = True) -> Optional[str]:
    """Rýchly náhľad: aká cesta by vznikla v archíve (prvý nájdený súbor)."""
    src = os.path.abspath(src)
    prefix = _root_prefix(src, use_root)
    for root, _, names in os.walk(src):
        if names:
            full = os.path.join(root, sorted(names)[0])
            return prefix + os.path.relpath(full, src).replace("\\", "/")
    return None


# ---------------------------------------------------------------- zápis BA2
def _name_fields(rel: str):
    """(názov_do_tabuľky, nameHash, ext[4], dirHash). Tabuľka zachová veľkosť písmen,
    hashe sa počítajú z malých písmen s '\\' ako oddeľovačom."""
    stored = rel.replace("\\", "/")
    key = stored.replace("/", "\\").lower()
    directory, _, fname = key.rpartition("\\")
    stem, ext = os.path.splitext(fname)
    return (stored, bethesda_crc(stem.encode("utf-8")),
            ext.lstrip(".").encode("ascii", "ignore")[:4].ljust(4, b"\0"),
            bethesda_crc(directory.encode("utf-8")))


def have_lz4() -> bool:
    return lz4_block is not None


_UNCOMPRESSED_EXTS = {".wem", ".wav", ".ogg", ".xwm", ".lip", ".fuz"}

def _is_uncompressed_file(name: str) -> bool:
    return os.path.splitext(name.lower())[1] in _UNCOMPRESSED_EXTS

def _method(compress: bool, kind: str, dx10_v3: bool = False):
    if not compress:
        return None
    if kind == "GNRL":
        return "zlib"
    if dx10_v3:
        if lz4_block is None:
            raise BA2Error("DX10 v3 (LZ4) vyžaduje Python modul 'lz4'.")
        return "lz4"
    return "zlib"

def _pack(data: bytes, method, level: int = 6):
    size = len(data)
    if size >= 0xFFFFFFFF:
        raise BA2Error("Súbor je príliš veľký pre BA2 (>4 GiB).")
    lvl = max(1, min(9, int(level)))
    if method and size:
        if method == "zlib":
            z = zlib.compress(data, lvl)
        elif lvl <= 3:
            z = lz4_block.compress(data, mode="default", store_size=False)
        else:
            z = lz4_block.compress(data, mode="high_compression", compression=lvl, store_size=False)
        if len(z) < size:
            return z, len(z), size
    return data, 0, size


def compression_report(archive: "BA2Archive", entry: BA2Entry) -> dict:
    """Measure stored data and test BA2-compatible codecs with lossless round trips."""
    chunks = []
    with open(archive.path, "rb") as f:
        if entry.dx10:
            for offset, packed, size, _start, _end in entry.chunks:
                f.seek(offset)
                stored = f.read(packed or size)
                raw = archive._decompress(stored, packed, size)
                if len(raw) != size:
                    raise BA2Error(f"Neplatná veľkosť chunku DDS: {entry.name}")
                chunks.append((raw, packed or size))
            dds_data = build_dds_header(
                entry.width, entry.height, entry.mips, entry.dxgi, bool(entry.tile & 1)
            ) + b"".join(raw for raw, _stored in chunks)
        else:
            f.seek(entry.offset)
            stored = f.read(entry.packed_size or entry.size)
            raw = archive._decompress(stored, entry.packed_size, entry.size)
            if len(raw) != entry.size:
                raise BA2Error(f"Neplatná veľkosť súboru v archíve: {entry.name}")
            chunks.append((raw, entry.packed_size or entry.size))
            dds_data = raw

    raw_size = sum(len(raw) for raw, _stored in chunks)
    stored_size = sum(stored for _raw, stored in chunks)

    def candidate_size(compressor, decompressor):
        size = 0
        for raw, _stored in chunks:
            compressed = compressor(raw)
            if len(compressed) < len(raw):
                if decompressor(compressed, len(raw)) != raw:
                    raise BA2Error("Kontrola spätného rozbalenia kompresie zlyhala.")
                size += len(compressed)
            else:
                size += len(raw)
        return size

    candidates = {"Bez kompresie": raw_size}
    for level in (1, 3, 6, 9):
        candidates[f"ZLIB {level}"] = candidate_size(
            lambda data, level=level: zlib.compress(data, level),
            lambda data, _size: zlib.decompress(data),
        )
    if lz4_block is not None:
        candidates["LZ4 Block"] = candidate_size(
            lambda data: lz4_block.compress(data, mode="default", store_size=False),
            lambda data, size: lz4_block.decompress(data, uncompressed_size=size),
        )
        for level in (6, 9):
            candidates[f"LZ4 HC {level}"] = candidate_size(
                lambda data, level=level: lz4_block.compress(
                    data, mode="high_compression", compression=level, store_size=False
                ),
                lambda data, size: lz4_block.decompress(data, uncompressed_size=size),
            )

    dds_check = None
    if entry.dx10 or entry.name.lower().endswith(".dds"):
        dds_check = inspect_dds(dds_data, entry.name)
        if entry.dx10:
            meta = dds_check["meta"]
            dds_check["matches_archive"] = (
                meta["width"] == entry.width and meta["height"] == entry.height
                and meta["mips"] == entry.mips and meta["dxgi"] == entry.dxgi
            )
        else:
            dds_check["matches_archive"] = True

    return {
        "version": archive.version,
        "archive_type": archive.type,
        "codec": "LZ4 Block" if archive.version == 3 and archive.compression == 3 else "zlib",
        "raw_size": raw_size,
        "stored_size": stored_size,
        "candidates": candidates,
        "dds": dds_check,
    }


def _guarded(out_path, fn):
    try:
        return fn()
    except BaseException:
        try:
            os.remove(out_path)
        except OSError:
            pass
        raise


def _name_table(out, names, sep=PATH_SEP):
    for rel in names:
        nb = rel.replace("\\", "/").replace("/", sep).encode("utf-8")
        out.write(struct.pack("<H", len(nb)) + nb)


def _write_gnrl(out_path, items, total, compress, progress, path_sep=PATH_SEP,
                comp_level: int = 6, ba2_version: int = 2):
    if total == 0:
        raise BA2Error("Žiadne súbory na zabalenie.")
    if ba2_version not in (1, 2, 7, 8):
        raise BA2Error(f"Verzia BA2 {ba2_version} nie je podporovaná pre GNRL.")
    _check_sep(path_sep)
    method = _method(compress, "GNRL")
    header_size = 32 if ba2_version == 2 else 24
    def run():
        records = []
        with open(out_path, "wb") as out:
            out.write(b"\0" * (header_size + 36 * total))
            for n, (name, data) in enumerate(items, 1):
                stored, h, ext, dh = _name_fields(name)
                fm = None if _is_uncompressed_file(stored) else method
                data, packed, size = _pack(data, fm, comp_level)
                off = out.tell()
                out.write(data)
                records.append((h, ext, dh, off, packed, size, stored))
                if progress: progress(n, total)
            name_offset = out.tell()
            _name_table(out, [r[6] for r in records], path_sep)
            out.seek(0)
            out.write(b"BTDX" + struct.pack("<I", ba2_version) + b"GNRL"
                      + struct.pack("<IQ", len(records), name_offset))
            if ba2_version == 2:
                out.write(struct.pack("<Q", 1))
            for h, ext, dh, off, packed, size, _ in records:
                out.write(struct.pack("<I4sIIQIII", h, ext, dh, 0x00100100, off, packed, size, 0xBAADF00D))
        return len(records)
    return _guarded(out_path, run)

def _write_dx10(out_path, items, nchunks, compress, progress, path_sep=PATH_SEP,
                comp_level: int = 6, ba2_version: int = 2):
    total = len(nchunks)
    if total == 0:
        raise BA2Error("Žiadne súbory na zabalenie.")
    if ba2_version not in (1, 2, 3, 7, 8):
        raise BA2Error(f"Nepodporovaná verzia BA2: {ba2_version}.")
    _check_sep(path_sep)
    dx10_v3 = ba2_version == 3
    head = 24 + (8 if ba2_version == 2 else 12 if dx10_v3 else 0)
    method = _method(compress, "DX10", dx10_v3=dx10_v3)
    def run():
        records = []
        with open(out_path, "wb") as out:
            out.write(b"\0" * (head + sum(24 + 24 * n for n in nchunks)))
            for n, (name, meta, chunks) in enumerate(items, 1):
                stored, h, _ext, dh = _name_fields(name)
                outc = []
                for start, end, data in chunks:
                    data, packed, size = _pack(data, method, comp_level)
                    outc.append((out.tell(), packed, size, start, end))
                    out.write(data)
                records.append((h, dh, meta, outc, stored))
                if progress: progress(n, total)
            name_offset = out.tell()
            _name_table(out, [r[4] for r in records], path_sep)
            out.seek(0)
            out.write(b"BTDX" + struct.pack("<I", ba2_version) + b"DX10"
                      + struct.pack("<IQ", len(records), name_offset))
            if ba2_version == 2:
                out.write(struct.pack("<Q", 1))
            elif dx10_v3:
                out.write(struct.pack("<QI", 1, 3))
            for h, dh, m, outc, _ in records:
                out.write(struct.pack("<I4sI", h, b"dds\0", dh))
                out.write(struct.pack("<BBHHHBBH", 0, len(outc), 24, m["height"], m["width"], m["mips"], m["dxgi"], m["tile"]))
                for off, packed, size, s, e in outc:
                    out.write(struct.pack("<QIIHHI", off, packed, size, s, e, 0xBAADF00D))
        return len(records)
    return _guarded(out_path, run)

def create_ba2(files, out_path: str, compress: bool = False, progress: Progress = None,
               path_sep: str = PATH_SEP, comp_level: int = 6, ba2_version: int = 2) -> int:
    out_real = os.path.realpath(out_path)
    # GNRL stores DDS files as regular files; skip nested BA2 archives and the output itself.
    picked = [(a, r) for a, r in files
              if not r.lower().endswith(".ba2") and os.path.realpath(a) != out_real]
    if not picked:
        raise BA2Error("Žiadne súbory na zabalenie.")
    def items():
        for abs_path, rel in picked:
            with open(abs_path, "rb") as sf: yield rel, sf.read()
    return _write_gnrl(out_path, items(), len(picked), compress, progress, path_sep, comp_level, ba2_version)

def inspect_dx10_warnings(files) -> list:
    """Vráti zoznam varovaní (non-DDS súbory alebo neoficiálne 8/16-bit DDS formáty)."""
    warns = []
    non_dds = [r for _, r in files if not r.lower().endswith(".dds")]
    if non_dds:
        warns.append(f"• {len(non_dds)} súborov nie je .dds (budú preskočené): {', '.join(non_dds[:3])}{'...' if len(non_dds) > 3 else ''}")
    for abs_path, rel in files:
        if rel.lower().endswith(".dds"):
            with open(abs_path, "rb") as sf:
                meta, _ = _dds_meta(sf.read(148), rel)
            if meta["dxgi"] in (49, 61, 65):
                warns.append(f"• Neštandardný uncompressed DDS formát (DXGI {meta['dxgi']}): {rel}")
    return warns

def create_ba2_dx10(files, out_path: str, compress: bool = False, progress: Progress = None,
                    path_sep: str = PATH_SEP, comp_level: int = 6, dx10_v3: bool = False,
                    ba2_version: int = 2) -> int:
    if dx10_v3:
        ba2_version = 3
    dds_files = [(a, r) for a, r in files if r.lower().endswith(".dds")]
    if not dds_files:
        raise BA2Error("V priečinku sa nenašli žiadne .dds textúry.")
    plans = []
    for abs_path, rel in dds_files:
        with open(abs_path, "rb") as sf:
            plans.append(len(chunk_plan(_dds_meta(sf.read(148), rel)[0])))
    def items():
        for abs_path, rel in dds_files:
            with open(abs_path, "rb") as sf: meta, body = parse_dds(sf.read(), rel)
            chunks, pos = [], 0
            for s, e, size in chunk_plan(meta):
                chunks.append((s, e, body[pos:pos + size])); pos += size
            yield rel, meta, chunks
    return _write_dx10(out_path, items(), plans, compress, progress, path_sep, comp_level, ba2_version)

def repack_ba2(archive: "BA2Archive", entries, out_path: str, compress: bool = False,
               progress: Progress = None, path_sep: str = PATH_SEP, comp_level: int = 6,
               dx10_v3: bool = False, ba2_version: Optional[int] = None) -> int:
    if os.path.realpath(out_path) == os.path.realpath(archive.path):
        raise BA2Error("Výstupný súbor sa musí líšiť od otvoreného archívu.")
    entries = list(entries)
    if dx10_v3:
        ba2_version = 3
    elif ba2_version is None:
        ba2_version = archive.version if archive.version in (1, 2, 3, 7, 8) else 2
    if archive.type == "GNRL":
        def items():
            with open(archive.path, "rb") as f:
                for e in entries: yield e.name, archive.read_entry(f, e)
        return _write_gnrl(out_path, items(), len(entries), compress, progress, path_sep,
                           comp_level, ba2_version)
    def items_dx():
        with open(archive.path, "rb") as f:
            for e in entries:
                chunks = []
                for off, packed, size, s, en in e.chunks:
                    f.seek(off)
                    chunks.append((s, en, archive._decompress(f.read(packed or size), packed, size)))
                yield e.name, {"width": e.width, "height": e.height, "mips": e.mips, "dxgi": e.dxgi, "tile": e.tile}, chunks
    return _write_dx10(out_path, items_dx(), [len(e.chunks) for e in entries], compress,
                       progress, path_sep, comp_level, ba2_version)

# ---------------------------------------------------------------- pridanie súborov do BA2
_ARCHIVE_ROOTS = {
    "meshes", "textures", "materials", "sound", "music", "video", "interface", "scripts",
    "strings", "geometries", "terrain", "lodsettings", "vis", "grass", "actors", "animations",
    "behaviors", "particles", "planetdata", "shadersfx", "space", "facegen", "dialogueviews",
}


def guess_archive_path(abs_path: str, fallback_root: Optional[str] = None,
                       use_root: bool = True):
    """Uhádne cestu súboru v archíve podľa umiestnenia na disku.
    Hľadá priečinok 'Data' (zprava) a za ním prvú známu zložku (Textures, Meshes, Sound...).
    Vráti (relatívna_cesta, nájdený_koreň). Ak koreň nenájde, použije cestu relatívnu
    k fallback_root (priečinok, ktorý používateľ pridával), inak len názov súboru."""
    parts = [p for p in os.path.abspath(abs_path).replace("\\", "/").split("/")
             if p and not p.endswith(":")]
    low = [p.lower() for p in parts]
    start = 0
    for i in range(len(parts) - 2, -1, -1):
        if low[i] == "data":
            start = i + 1
            break
    for i in range(start, len(parts) - 1):
        if low[i] in _ARCHIVE_ROOTS:
            return "/".join(parts[i:]), True
    if fallback_root:
        root = os.path.abspath(fallback_root)
        rel = os.path.relpath(abs_path, root).replace("\\", "/")
        return _root_prefix(root, use_root) + rel, False
    return parts[-1], False


def _norm_key(name: str) -> str:
    return name.replace("\\", "/").casefold()


def add_to_ba2(archive: "BA2Archive", new_files, compress: Optional[bool] = None,
               progress: Progress = None, path_sep: str = PATH_SEP, comp_level: int = 6) -> dict:
    """Pridá (alebo nahradí) súbory v existujúcom BA2. new_files = [(abs_cesta, cesta_v_archíve)].
    BA2 sa nedá dopisovať na mieste, preto sa zapíše nový súbor vedľa originálu a potom ním
    originál atomicky nahradí; pri chybe ostane originál nedotknutý.
    compress=None -> zachová stav archívu (ak mal komprimované súbory, zostane komprimovaný)."""
    self_real = os.path.realpath(archive.path)
    if archive.type == "DX10":
        picked = [(a, r) for a, r in new_files if r.lower().endswith(".dds")]
    else:
        picked = [(a, r) for a, r in new_files if not r.lower().endswith(".ba2")]
    picked = [(a, r) for a, r in picked if os.path.realpath(a) != self_real]
    uniq = {}
    for a, r in picked:
        uniq[_norm_key(r)] = (a, r.replace("\\", "/"))
    existing_names = {_norm_key(e.name): e.name for e in archive.entries}
    picked = [(a, existing_names.get(k, r)) for k, (a, r) in uniq.items()]
    if not picked:
        raise BA2Error("Žiadne vhodné súbory na pridanie (DX10 archív prijíma iba .dds).")
    skipped = len(new_files) - len(picked)

    kept = [e for e in archive.entries if _norm_key(e.name) not in uniq]
    replaced = len(archive.entries) - len(kept)
    if compress is None:
        compress = (any(e.packed_size for e in archive.entries)
                    or any(c[1] for e in archive.entries for c in e.chunks))
    version = archive.version if archive.version in (1, 2, 3, 7, 8) else 2
    tmp = archive.path + ".tmp"

    if archive.type == "GNRL":
        def items():
            with open(archive.path, "rb") as f:
                for e in kept:
                    yield e.name, archive.read_entry(f, e)
            for a, r in picked:
                with open(a, "rb") as sf:
                    yield r, sf.read()
        total = _write_gnrl(tmp, items(), len(kept) + len(picked), compress, progress,
                            path_sep, comp_level, version)
    else:
        plans = [len(e.chunks) for e in kept]
        for a, r in picked:
            with open(a, "rb") as sf:
                plans.append(len(chunk_plan(_dds_meta(sf.read(148), r)[0])))

        def items_dx():
            with open(archive.path, "rb") as f:
                for e in kept:
                    chunks = []
                    for off, packed, size, s, en in e.chunks:
                        f.seek(off)
                        chunks.append((s, en, archive._decompress(f.read(packed or size), packed, size)))
                    yield e.name, {"width": e.width, "height": e.height, "mips": e.mips,
                                   "dxgi": e.dxgi, "tile": e.tile}, chunks
            for a, r in picked:
                with open(a, "rb") as sf:
                    meta, body = parse_dds(sf.read(), r)
                chunks, pos = [], 0
                for s, e2, size in chunk_plan(meta):
                    chunks.append((s, e2, body[pos:pos + size]))
                    pos += size
                yield r, meta, chunks
        total = _write_dx10(tmp, items_dx(), plans, compress, progress, path_sep, comp_level, version)

    try:
        os.replace(tmp, archive.path)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise BA2Error(f"Archív sa nepodarilo nahradiť (používa ho hra alebo MO2?): {e}")
    return {"added": len(picked) - replaced, "replaced": replaced, "total": total, "skipped": skipped}


# ---------------------------------------------------------------- ZIP
def _zip_name(name: str, sep: str = PATH_SEP) -> str:
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    return sep.join(parts) or "unnamed"


def _zip_info(name: str, sep: str, mtime=None) -> zipfile.ZipInfo:
    """ZipInfo s názvom presne v zadanej podobe. Konštruktor ZipInfo na Windows prepisuje '\\' na '/',
    preto sa filename nastavuje až dodatočne (tá cesta sa už nenormalizuje)."""
    zi = zipfile.ZipInfo()
    zi.filename = _zip_name(name, _check_sep(sep))
    dt = tuple((mtime or time.localtime())[:6])
    if dt[0] < 1980:                                   # ZIP nepodporuje staršie časové pečiatky
        dt = (1980, 1, 1, 0, 0, 0)
    elif dt[0] > 2107:
        dt = (2107, 12, 31, 23, 59, 58)
    zi.date_time = dt
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    return zi


def create_zip(files, out_zip: str, progress: Progress = None, path_sep: str = PATH_SEP) -> int:
    """ZIP z dvojíc (absolútna_cesta, cesta_v_zipe)."""
    if not files:
        raise BA2Error("Žiadne súbory na zabalenie.")
    _check_sep(path_sep)

    def run():
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for n, (abs_path, rel) in enumerate(files, 1):
                st = os.stat(abs_path)
                zi = _zip_info(rel, path_sep, time.localtime(st.st_mtime))
                zi.file_size = st.st_size
                with open(abs_path, "rb") as src, z.open(zi, "w") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                if progress:
                    progress(n, len(files))
        return len(files)
    return _guarded(out_zip, run)


def zip_entries(archive: "BA2Archive", entries, out_zip: str, progress: Progress = None,
                path_sep: str = PATH_SEP) -> int:
    """Obsah archívu (DX10 ako .dds) do ZIPu."""
    entries = list(entries)
    if not entries:
        raise BA2Error("Žiadne súbory na zabalenie.")
    _check_sep(path_sep)

    def run():
        with open(archive.path, "rb") as f, zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for n, e in enumerate(entries, 1):
                z.writestr(_zip_info(e.name, path_sep), archive.read_entry(f, e))
                if progress:
                    progress(n, len(entries))
        return len(entries)
    return _guarded(out_zip, run)


# ---------------------------------------------------------------- hľadanie a porovnanie
def make_matcher(query: str, mode: str = "Text"):
    """Vráti funkciu name -> bool. mode: 'Text' (podreťazec + AND/OR/wildcardy), 'Wildcard' alebo 'Regex'.
    Veľkosť písmen sa ignoruje. Neplatný regex vyvolá re.error."""
    q = query.strip()
    if not q:
        return lambda name: True
    if mode == "Regex":
        rx = re.compile(q, re.IGNORECASE)
        return lambda name: rx.search(name) is not None
    ql = q.lower()
    if mode == "Wildcard" and any(ch in ql for ch in "*?[") and "|" not in ql and " " not in ql:
        def match(name):
            n = name.lower()
            return fnmatch.fnmatchcase(n, ql) or fnmatch.fnmatchcase(n.rsplit("/", 1)[-1], ql)
        return match

    or_groups = [[tok for tok in part.strip().split() if tok] for part in ql.split("|") if part.strip()]
    if not or_groups:
        return lambda name: True

    def _tok_matches(tok: str, n: str, base: str) -> bool:
        if any(ch in tok for ch in "*?["):
            return fnmatch.fnmatchcase(n, tok) or fnmatch.fnmatchcase(base, tok)
        return tok in n

    def smart_match(name: str) -> bool:
        n = name.lower()
        base = n.rsplit("/", 1)[-1]
        return any(all(_tok_matches(tok, n, base) for tok in grp) for grp in or_groups)

    return smart_match


def compare_archives(a: "BA2Archive", b: "BA2Archive", progress: Progress = None) -> dict:
    """Porovná archív a (pôvodný) s b (nový), mená bez ohľadu na veľkosť písmen.
    new = len v b, removed = len v a, changed = iný obsah, same = počet zhodných."""
    ma = {e.name.lower(): e for e in a.entries}
    mb = {e.name.lower(): e for e in b.entries}
    new = sorted((mb[k].name for k in mb if k not in ma), key=str.lower)
    removed = sorted((ma[k].name for k in ma if k not in mb), key=str.lower)
    common = [k for k in ma if k in mb]
    changed, same = [], 0
    with open(a.path, "rb") as fa, open(b.path, "rb") as fb:
        for n, k in enumerate(common, 1):
            ea, eb = ma[k], mb[k]
            if (a.type != 'BSA' and b.type != 'BSA' and ea.size != eb.size) or a.read_entry(fa, ea) != b.read_entry(fb, eb):
                changed.append(eb.name)
            else:
                same += 1
            if progress:
                progress(n, len(common))
    changed.sort(key=str.lower)
    return {"new": new, "removed": removed, "changed": changed, "same": same}


if __name__ == "__main__":
    import sys
    a = BA2Archive(sys.argv[1])
    a.parse()
    print(a.version, a.type, len(a.entries))
    for e in a.entries[:20]:
        print(e.name, e.size, e.packed_size)