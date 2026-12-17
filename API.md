\# Python API Reference (`ba2\_core`, `bsa\_core`, `ba2\_audio`)



All core modules are completely independent of PyQt6 and can be imported directly in headless Python build pipelines, mod validators, or batch-processing scripts.



\---



\## 1. Reading, Extracting \& Exporting (`.ba2` \& `.bsa`)



Both `BA2Archive` and `BSAArchive` share the same unified read/extract interface with built-in path-traversal protection (`\_safe\_join`).



```python

from ba2\_core import BA2Archive, BA2Error, zip\_entries

from bsa\_core import BSAArchive



\# Open and parse either a .ba2 (v1, v2, v3, v7, v8) or .bsa (v103, v104, v105)

arc = BA2Archive("MyMod - Main.ba2")   # or BSAArchive("Skyrim - Misc.bsa")

entries = arc.parse()



for entry in entries:

&#x20;   print(entry.name, entry.size, entry.packed\_size, entry.compressed)



\# Extract all or filtered entries safely (raises BA2Error on path traversal or truncation)

extracted\_count = arc.extract(entries, "./extracted\_out")



\# Read a single entry directly into memory

with open(arc.path, "rb") as f:

&#x20;   raw\_bytes = arc.read\_entry(f, entries\[0])



\# Export selected entries directly into a standard ZIP archive

zip\_entries(arc, entries, "MyMod.zip", path\_sep="/")

```



\---



\## 2. Creating, Repacking \& Modifying `.ba2` Archives



```python

from ba2\_core import (

&#x20;   BA2Archive,

&#x20;   collect\_files,

&#x20;   create\_ba2,

&#x20;   create\_ba2\_dx10,

&#x20;   add\_to\_ba2,

&#x20;   repack\_ba2,

&#x20;   inspect\_dx10\_warnings,

)



\# Collect files laid out like a game Data/ folder

files = collect\_files("./MyMod/Data", use\_root=True)



\# 1) Create a General (GNRL) BA2 archive

\#    ba2\_version: 2 (Starfield), 1 (Fallout 4 / FO76), 8 (Fallout 4 Next-Gen)

create\_ba2(

&#x20;   files,

&#x20;   "MyMod - Main.ba2",

&#x20;   compress=True,

&#x20;   comp\_level=6,

&#x20;   path\_sep="\\\\",

&#x20;   ba2\_version=2,

)



\# 2) Check DDS files before packing a DX10 texture archive

warnings = inspect\_dx10\_warnings(files)

if warnings:

&#x20;   print("DX10 compatibility warnings:", warnings)



\# 3) Create a Texture (DX10) BA2 archive (dx10\_v3=True uses LZ4 for Starfield)

create\_ba2\_dx10(

&#x20;   files,

&#x20;   "MyMod - Textures.ba2",

&#x20;   compress=True,

&#x20;   comp\_level=6,

&#x20;   path\_sep="\\\\",

&#x20;   dx10\_v3=True,

&#x20;   ba2\_version=3,

)



\# 4) Add or replace files in an existing BA2 in-place

\#    (Automatically enforces comp\_level=0 if .wem audio files are added or present)

arc = BA2Archive("MyMod - Main.ba2")

arc.parse()

result = add\_to\_ba2(

&#x20;   arc,

&#x20;   \[("./build/MyScript.pex", "Scripts/MyScript.pex")],

&#x20;   comp\_level=6,

)

print(result)  # {"added": 1, "replaced": 0, "skipped": 0, "total": ...}



\# 5) Repack selected entries into a new BA2 (e.g., recompressing or converting v2 <-> v3)

repack\_ba2(

&#x20;   arc,

&#x20;   arc.entries,

&#x20;   "MyMod - Repacked.ba2",

&#x20;   compress=True,

&#x20;   comp\_level=6,

&#x20;   dx10\_v3=False,

)

```



\---



\## 3. Comparing Archives (`compare\_archives`)



Works across any combination of `.ba2` and `.bsa` archives (including compressed vs. uncompressed files):



```python

from ba2\_core import BA2Archive, compare\_archives

from bsa\_core import BSAArchive



a1 = BSAArchive("OldVersion.bsa")

a2 = BSAArchive("NewVersion.bsa")

a1.parse()

a2.parse()



diff = compare\_archives(a1, a2)

print("New:", diff\["new"])

print("Removed:", diff\["removed"])

print("Changed:", diff\["changed"])

print("Identical count:", diff\["same"])

```



\---



\## 4. DDS Header Validation \& Compression Inspection



```python

from ba2\_core import BA2Archive, parse\_dds, inspect\_dds, compression\_report



\# Validate a standalone .dds file from disk

with open("texture.dds", "rb") as f:

&#x20;   dds\_bytes = f.read()



meta, pixel\_data = parse\_dds(dds\_bytes, label="texture.dds")

print(f"{meta\['width']}x{meta\['height']}, mips={meta\['mips']}, DXGI={meta\['dxgi']}")



\# Detailed completeness check (header size vs. expected mipmap byte length)

info = inspect\_dds(dds\_bytes, label="texture.dds")

print("Complete:", info\["complete"], "Header bytes:", info\["header\_size"])



\# Inspect how a DDS entry is stored inside a BA2 archive

arc = BA2Archive("MyMod - Textures.ba2")

arc.parse()

report = compression\_report(arc, arc.entries\[0])

print(report\["codec"], report\["stored\_size"], "/", report\["raw\_size"])

```



\---



\## 5. Audio Detection \& `.wem` Decoding (`ba2\_audio`)



Requires `vgmstream-cli` on `PATH` (or bundled next to the application) for Wwise `.wem` files:



```python

import tempfile

import ba2\_audio

from ba2\_core import BA2Archive



arc = BA2Archive("MyMod - Voices.ba2")

arc.parse()



with open(arc.path, "rb") as f, tempfile.TemporaryDirectory() as tmp\_dir:

&#x20;   for entry in arc.entries:

&#x20;       if ba2\_audio.is\_audio(entry.name):

&#x20;           raw\_audio = arc.read\_entry(f, entry)

&#x20;           wav\_path = ba2\_audio.decode\_to\_wav(raw\_audio, entry.name, tmp\_dir)

&#x20;           print("Decoded playable WAV:", wav\_path)

```



