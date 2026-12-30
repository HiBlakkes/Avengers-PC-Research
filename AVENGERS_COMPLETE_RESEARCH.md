# Marvel's Avengers — Complete Research Compendium

**Encryption, archive stack, file types, byte layouts, character structure, tooling, and open questions**

Compiled: 2026-12-30

This is one reference for how the PC version of *Marvel's Avengers* stores its data and how a playable hero is built. It collects the facts, byte layouts, working recipes, and open questions from the reverse-engineering and modding work on the game. Every chapter is written to stand on its own: it describes the data and the code that reads it, so you do not need private notes or files to use this document.

For a ready-made toolkit, see **VISION**: https://github.com/HiBlakkes/VISION. It is a Python library, CLI, and GUI that reads encrypted `.tiger` archives, browses assets, previews textures, models, and materials, and imports or exports assets.

## How to read this document

Labels used throughout:

| Label | Meaning |
|---|---|
| **FACT** | Proven by disassembly of `avengers.exe` and by shipped bytes. Function addresses are named where known. |
| **FACT (offline)** | Proven with offline parsers, writers, round-trips, or validators run against game archives. |
| **LIVE TRACE** | Observed in a log or trace from the running game. |
| **PLAYER CONFIRMED** | Seen working in the game on screen. |
| **HYPOTHESIS** | A reasonable reading of the data or code that is not yet proven. Do not rely on it as a fact. |
| **OPEN** | Not known or not verified. |
| **RETIRED** | A claim once made and then disproved. Do not use it. |
| **TOOL RULE** | A rule enforced by the builders. It can be stricter than the engine. |

Units and conventions:

- Offsets are hex unless a suffix says otherwise. `0x428` is a byte size.
- "RVA" is relative to the image base (`0x140000000`). "VA" is the full address, e.g. `0x141e57e20`.
- Coordinates are Z-up, centimetres. Time is usually ticks at 3000 ticks per second, or frames at 30 per second in move timelines.
- IDs are section IDs inside a type. A resource is named as `type:id`, e.g. `7:250749` = DTP section 250749. A DTP subtype is `(packed >> 1) & 127`; the packed section type is `type`.
- "DTP" = type 7 data table. "DRM" = manifest section list. "GPCD" = global playable character data.

---

# Part I — Foundations

## 1. What this project is and what it covers

*Marvel's Avengers* (Crystal Dynamics, 2020; Steam AppID 997070; internal engine "Foundation" / CDC) stores almost all game data in large archive files. Hero combat, animation, UI, progression, saves, and presentation are data-driven to an unusual degree. That is why adding a hero is possible at all.

This compendium answers these questions:

1. How does the game find, decrypt, decompress, and mount its files?
2. What is every resource type, and what are its bytes?
3. How is one playable character built, from the roster row to a punching animation?
4. What must a modder clone, patch, or generate to add or change a hero?
5. What was tested in the running game, and what is still only static analysis?

The core result, in one sentence: **the PC engine uses one archive stack (`.nfo` + TIGER + CDRM + DRM + relocation blob + DTP), and a playable hero is a hub object whose named components wire the roster record to a move table, a state machine, an animation bank, effects, sound, and presentation.**

The public asset toolkit **VISION** is at https://github.com/HiBlakkes/VISION. The other toolkits used in this work are described in §4 and §49–56.

## 2. Game builds and conventions

### 2.1 PC build

- `avengers.exe` used for this research: Steam build, version 2.8.2, AppID 997070, 64-bit Windows executable (also run through Proton on Linux).
- Game data live in the game root as `.tiger` files with sibling `.nfo` descriptors.
- Known archive/package ids:

| Package / archive id | Content |
|---|---|
| 1 | Base game (`bigfile`) |
| 10 | Update 1 |
| 11 | Update 2 (final PC update) |
| 20 | Spider-Man PS4→PC port archive (`bigfile._mod.ps4_spiderman.000.000`) |
| 21 | `spidey_on_kate` binding archive (self-contained port blobs) |
| 120 | Workshop mod (e.g. Cyclops release) |
| 255 | Workshop merged `workshop_heroes` pair |
| 44, 54–72, … | Custom hero build packages (Wasp, Scarlet Witch, …) |
| ≥12 | Mod/port archive range; the engine treats these differently for gating (see §13) |

### 2.2 PS4 build (source for the port)

- PS4 final build `1.000.055`, app `CUSA14030`. Archive package ids differ. The vanilla PC roster (archive 11) already has 13 records including `AV1_SpiderMan` at record 10; the PC executable's licence table has no Spider-Man licence, so the port edits that row (see §29, §48).
- PS4 uses the same container ideas (TIGER/DRM/DTP) but different payload encodings: GNF-tiled textures, PS4 shader binaries, PS4 vertex formats, and 64-bit pointer assumptions in places.
- PS4 content comes from the game's own PS4 package and its v1.79 update. Do not read PS4 payloads as PC payloads.

### 2.3 Coordinate and unit conventions

- Skeleton and world space: Z up, centimetres. `pos = sum of parent offsets`, and parents always precede children in a skeleton.
- Animation and move timing: move events use 30 frames per second (`+0xC` is a frame). Clip headers store a frame count and a millisecond-per-frame scale (`100` in vanilla clips), scaled by a game state factor. Engine nominal clock: 3000 ticks per second.
- Locale masks are 32-bit bitfields: bit 0 English … bit 15 Czech, plus special bits such as `0x20000000` (ultra/streamed variant) and `0xFFFFFFFF` (neutral, all locales — used by custom Wasp strings).

## 3. Research method and evidence labels

The rules followed in this work:

- Only two sources count as proof: the game's own bytes and the disassembly (Ghidra decompilation) of `avengers.exe`. Names, byte differences, and nearby offsets alone prove nothing.
- Each format claim is **FACT** (with an executable address and a byte test) or **HYPOTHESIS**. **WRONG** marks retired claims.
- Every ID task finds a reader and a writer/initializer, then follows one concrete example to a consumer. Compare a second hero where possible.
- Do not infer runtime order from on-disk order. Do not infer behavior from a successful parse.
- Game installs and saves are not edited during research. Read-only analysis plus recorded game observations is the method.
- Data censuses are append-only. Never overwrite a census with a partial scan.

Evidence levels used for runtime features, on top of FACT / HYPOTHESIS / OPEN:

- **FACT (offline):** a parser, writer, round-trip, or validator passes on game archives.
- **LIVE TRACE:** a log from the running game shows the event.
- **PLAYER CONFIRMED:** a person saw it work on screen.
- **Analysis grades** used in older notes: `[CONFIRMED]` (decompilation plus data/code agree), `[DATA]` (observed in game data), `[INFERRED]` (reasoned, not proven).

## 4. Toolkits

| Toolkit | Role | Where |
|---|---|---|
| **VISION** (`avtool`) | Public Python library, CLI, and GUI for archives, formats, export, and modding (models, textures, materials, animations, skeletons, FSB5, DXBC, DTP decode) | https://github.com/HiBlakkes/VISION |
| **Research reader** (the research reader) | Read-only Python readers for the archive stack, roster, hero chain, move tables, state graphs, and statecontrol; the source of most byte checks here | §49 |
| **Character SDK** (the character SDK) | Builds character packages from specs: roster rows, movesets, state graphs, animation sets, FX, audio, meshes, wardrobe, validators | §50 |
| **Runtime host** (the runtime host) | `winmm.dll` proxy for observation, hooks, and plugin-driven gameplay features | §52 |
| **Character Workshop / Studio** | Authoring UI and CLI: combo library, FX lab, skill book, preview, deployment | §53 |
| **Independent notes** | Earlier weapons, FX, heroics, and progression notes with their own tests | §54 |
| **Decompilation corpus** | Raw Ghidra decompilation of about 100,021 functions of `avengers.exe` plus lookup helpers | §55 |

VISION is public on GitHub. The other toolkits are companion research tools; this document carries their findings in full, so you do not need them to read or use it.

---

# Part II — The archive and encryption stack

## 5. Stack overview: from `.nfo` to loaded bytes

A game file travels through these layers:

```
.nfo (text mount descriptor)
  └─ TIGER archive (.tiger, "TAFS" v8, encrypted 0x800-byte sectors for stock archives)
       ├─ directory record → {name hash, locale mask, size, offset, archive id, part|stream}
       └─ record bytes
            ├─ raw stream (e.g. .ids lists; some audio; ~1% raw)
            └─ CDRM block container (stored / zlib / zstd blocks, 16-byte aligned, NEXT-tagged)
                 └─ payload = section body + relocation table (or a DRM manifest)
                      └─ DRM v22: section list {identities} + {locations = archive/offset/size/part}
                           └─ section payload, e.g. DTP type 7:
                                relocation blob (7 fixup kinds) + sub-typed data table
```

Key facts:

- **Stock archives are encrypted at sector level; mod archives are plaintext.** Custom archives (package ≥12) are read without the TIGER cipher. This is why a mod `.tiger` can be written by ordinary Python.
- **The manifest (DRM) is the identity authority.** A resource is resolved by `(type, id)` through the manifest that declares it. External references in relocation tables must point at resources listed in the same manifest (or the declared dependency), or the loader fails.
- **The loader streams resource blobs back to back.** Every blob is followed by padding to 16 bytes and a 16-byte `NEXT` tag (`NEXT`, `10 00 00 00`, `01..08`). Blobs must be written in ascending `decomp_offset` order. Violations cause the modal "Error while reading game data." (FACT, port and SDK experience).
- **DTP ids are global at runtime.** A clone that reuses a stock DTP id can lose to whichever copy loads first. Isolation requires fresh ids (see §12, §47).

## 6. `.nfo` mount descriptors

**FACT** (executable and shipped-data evidence): - The game finds mounts by scanning the game root with `FindFirstFileExA("*.nfo")`. Any file with an `.nfo` extension in the root is considered.
- An `.nfo` is plain text. The first line is **positional** fields, in this order:

 `name bap <id> package <n> chunk <n> version <n> required <0|1> bigfile <0|1> dlcindex <n> mount <0|1> unmount <0|1>`

 Example (Spider-Man port):

 ```
 _mod.ps4_spiderman bap 1737051083 package 20 chunk 0 version 8 required 1 bigfile 1 dlcindex 20 mount 0 unmount 1
 custom steamID:997070
 custom mod:ps4_spiderman
 ```

- Fields that matter:
 - `name` = archive base name. The data file is `bigfile<name>.tiger`? **No**: the actual file names follow the `<base>.<part>.tiger` pattern. For stock: `bigfile.000.tiger`, `bigfile.001.tiger`, … Mod archives look like `bigfile._mod.<label>.000.000.tiger` with the matching `.nfo`.
 - `package` = package id used by DRM location references and de-duplication. `dlcindex` = archive id stored in the TIGER header (`+0x10`) and records (`+0x14`) and used for cipher key selection (1 base, 10 update1, 11 update2, 20 port, …). `dlcindex` plays no part in ordering; it only makes `(package, chunk, dlcindex)` unique.
 - `version` = mount ordering version. The order is ascending `version`; ties break by `required != 0` first, then ascending `package`, then `chunk`. The **highest-ordered** archive lands at mount index 0 (searched first)..
 - `chunk` = chunk index within a multi-part archive.
 - `mount` / `unmount` are lifecycle flags. An entry whose `mount` is greater than the current pass is skipped. Normal mod archives use `mount 0 unmount 1`.
- Custom lines:
 - `custom steamID:<id>`: makes the archive visible only when the running Steam id matches. For the Steam build use `997070`. Research files also describe a wildcard/owned-app fallback: the archive loads if the app is owned or the custom id matches.
 - `custom mod:<label>`: label shown in logs.
 - **Never add a `license` line.** The engine waits forever on a DLC entitlement that never arrives (port lesson). The executable's licence-name table (`PTR_s_bigfile_000_142ae6ff0`) lists Kate Bishop, Hawkeye, Black Panther, Jane Foster and Winter Soldier, and no Spider-Man. After the first line, lines are parsed as `keyword value`: only `feature`, `license`, and `custom` are accepted; any other keyword ends parsing. CRLF and LF both parse.
- To disable a mod, rename its `.nfo` away (e.g. `.nfo.disabled`) or move the pair out of the root. The `.tiger` file without its `.nfo` is ignored.
- `.nfo` records are cached by the engine and logged. The ARIF DLL intercepts mount logic (hooks 1–35); see chapter 48.

## 7. TIGER (`TAFS` v8) archives

**FACT** (executable and shipped-data evidence).

### 7.1 Header

The TIGER header starts at file offset **0x3C** and is **0x3C bytes**:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | char[4] | Magic `TAFS` |
| +0x04 | u32 | Version = **8** (PC) |
| +0x08 | u32 | Part count |
| +0x0C | u32 | Record count |
| +0x10 | u32 | Archive id (equals `.nfo` `dlcindex`; compared with the requested archive id) |
| +0x14 | char[8] | Platform tag, e.g. `pcx64-w` (PS4 tag differs) |
| +0x1C..+0x37 | — | Reserved / flags, as documented in format notes |
| +0x38 | u32 | Locale table count |

Before the header (0x00–0x3B) sits a small pre-header: a leading marker and the 4-byte offset `0x3C` to the magic. Tools read the magic at 0x3C directly.

### 7.2 Locale table

At `0x3C + 0x3C` there are `locale count` entries of **0x18 bytes**:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Locale mask bit this entry describes |
| +0x04 | u32 | Flag |
| +0x08 | char[16] | Locale name (e.g. `english`) |

- Bits 0..15 map to the 16 shipping languages; English is bit 0, Czech is bit 15 (FACT).
- Special mask bit `0x20000000` marks "ultra"/streamed variants. `0xFFFFFFFF` is a neutral "all locales" mask used by mod strings.

### 7.3 Record table

Immediately after the locale table sits `record count` entries of **0x18 bytes**:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u64 | FNV-1a-64 hash of the record name/path, computed over the lowercased string |
| +0x08 | u32 | Locale mask |
| +0x0C | u32 | Size in bytes |
| +0x10 | u32 | Offset in archive file (to the raw record bytes) |
| +0x14 | u16 | Archive id (may differ from header in multi-part sets) |
| +0x16 | u16 | `(part << 6) OR stream`, where `stream` selects a sub-stream. `stream = -1` means the main stream |

Notes:

- Names are **not stored** in the record table. Only the FNV-1a-64 hash of the lowercase path. To find a file by name, hash the lowercase path and look it up.
- Records are sorted by hash, not by name. Lookups use binary search or a dictionary.
- A record can be a DRM manifest (e.g. `pcx64-w\spiderman.drm`) or a raw stream. Which one it is comes from context/name, not from the directory entry.
- The engine reads the record table, builds a name-hash lookup, and mounts manifests lazily or by request.

### 7.4 Sizes, parts, and streams

- Big archives are split into parts (`bigfile.000.tiger`, `bigfile.001.tiger`, …). `part` in the record selects the archive file part. The `.nfo` `chunk` and the `part` field work together.
- Locale streams open `<archive>_<name>.%03u.tiger` for locale-table entries whose flag is nonzero (e.g. `bigfile.update2.000_english.000.tiger`; headerless, encrypted with the set key at part 0). Ultra streams use the `0x20000000` mask and files such as `<archive>_ultra.%03u.tiger`; no ultra files are installed in the base game.
- Stream values above the main stream are used for things like streamed texture mips and alternate locale payloads. The low 6 bits hold the stream id; `-1` (i.e. 63) is main.
- The "game directory contains a bunch of bigfile.*.tiger files" layout is why the port authors edited many part files.

## 8. The TIGER sector cipher

**FACT** (executable and shipped-data evidence).

Stock archive data is encrypted in **0x800-byte sectors** (2048 bytes). The encryption is a custom stream cipher derived from Pearson hashing. Mod archives (id ≥ 12 in practice) are not encrypted.

### 8.1 Key material

- The key list is at `DAT_1430cccc0`: `{default0, default1, entries, count}`. Both defaults point at `0x142a58040`. Entries are 0x10 bytes `{u32 dlcindex, u32 pad, ptr wrapped_key}` with two entries: dlcindex 1 → `0x142a58040`, dlcindex 10 → `0x142a58150`.
- Each wrapped key is 0x101 bytes: a 0x100-byte key state plus one variant byte. `FUN_1412d1f70` decrypts the state with the master key `DAT_142a58bb0` (also 0x101 bytes) using the sector cipher at part 0, offset 0, and copies the variant byte. Variant bytes: key 1 → 0, key 10 → 1.
- Lookup (`FUN_1412ceec0`): the entry with the matching dlcindex, otherwise default1. Update 2 (dlcindex 11) therefore uses default1 (the base key).

### 8.2 Sector setup and cipher

- Per 0x800-byte sector of a part file:
 1. `S` = copy of the 0x100-byte key state.
 2. `h` = Pearson hash of the 8-byte little-endian `(part_index << 32) | sector_file_offset` (computed byte by byte with initial `dl = len`).
 3. **Variant 1 only:** two byte swaps run **once per sector setup**, using permutation table `T = DAT_142a58410`, with `a = h ^ 0x59` and `b = a + 2 + key[0x1D]`: `x = T[a+1]; i = T[a]; y = T[S[i]]; S[i] = T[S[x]]; S[x] = T[y]`.
 4. `counter = h`, `prev = 0`. Per byte `c`: `out = S[counter] ^ S[prev] ^ c; S[(counter + prev) & 0xFF] = c; counter++; prev = c`.
- Because the state `S` mutates inside a sector, partial-sector decryption requires running from the sector start. Sectors are independent, so random access works. **Moving encrypted data to a different offset breaks it** — always decrypt before rewriting.
- Pearson hash (`FUN_1412d0500`): a 256-byte permutation `P` of 0..255 is built on the stack; `dl = len`, then for each byte `dl = P[dl ^ b]`; returns `dl`.
- Byte check: base (1) with default0, update1 (10) with key 10, and update2 (11) via default1 all decrypt to `TAFS`, version 8, `pcx64-w`.

### 8.4 Sector-alignment rules

- Encrypted archives (stock) require every record/payload to start and end on 0x800-byte sector boundaries, with padding inside the archive. Offsets in the TIGER table reflect the real file offsets.
- Because sector decryption depends on absolute offset, an archive rewriter that inserts bytes must re-encrypt all shifted sectors (or only edit within fixed-size slots).
- For mod archives (plaintext), no sector cipher applies. That is the main reason mods are shipped as separate archives rather than patched stock ones.
- The Spider-Man port archive 20 is plaintext and uses the `_mod.` naming and `custom steamID:997070` gating instead of encryption.

### 8.5 Raw vs encrypted identification

- If decrypted bytes produce sane CDRM/`TAFS`/section data, the variant and key set are correct. The cipher reader includes auto-detection: try key sets and variants until the expected structure appears.
- Roughly 1% of records are stored raw even in stock archives: raw audio streams and some `.ids` lists. Their records are not run through CDRM decompression.

## 9. CDRM: the compressed block container

**FACT** (executable and shipped-data evidence).

Most section payloads and many streams are wrapped in a CDRM block container (the name comes from the container's header marker used by the engine; tools call it "CDRM"). It supports random access through a block descriptor table.

### 9.1 Header and descriptor table

| Part | Size | Meaning |
|---|---|---|
| Header | 16 bytes | `CDRM` magic, u32 (unknown), u32 block count (≤ `0x10000`), u32 extra |
| Descriptor `i` | 4 bytes | `a`: type = low nibble, sub = bits 4–7, usize = `a >> 8` (i.e. `type OR (sub << 4) OR (usize << 8)`) |
| Descriptor `i` | 4 bytes | `csize` = compressed size on disk |

- `type` (low nibble): **0 = stored**, **1 = stored**, **2 = zlib**, **3 = zstd**.
- `sub`: sub-stream selector used by the engine for streaming.
- `usize`: uncompressed size contribution, shifted left 8 bits (`usize << 8`).
- Descriptors and blocks are stored **in order 0..n−1**. Data starts at `16 + 8n + extra`, rounded up to 16 bytes.
- Every block except the last is padded to **16 bytes in both the compressed and the output (uncompressed) streams**. The padding is not part of `csize`.
- After the blocks, `"NEXT"` plus a u32 skip chains another CDRM container (magic `CDRMNEXT`).
- Byte check: 1,189 random records decompress with output length = Σ`usize` + padding. Not every record is CDRM: ~1% start with `80bb0000` or `803e0000` (probably raw audio).

### 9.2 Decompression

- `type 0/1`: copy `csize` bytes.
- `type 2`: zlib (raw deflate with zlib header).
- `type 3`: zstd.
- Concatenate block outputs in order until the expected uncompressed size is reached.
- Audio streams are frequently stored or compressed with a type that the FMOD/FSB5 reader consumes after peeling the outer wrapper.

### 9.3 Why "NEXT" and order matter

- The stream loader reads **all resource blobs back to back**: `[blob bytes][padding to 16][16-byte NEXT tag]` for each resource, in ascending `decomp_offset`.
- If you append data at the end, or reorder blobs, the reader loses sync. The game shows "Error while reading game data." and returns to the menu.
- The proven-safe writer is the archive rebuilder (part of the port tools): it lays out blobs in ascending decompressed-offset order, pads to 16, writes the NEXT tag, rebuilds the DRM locations and TIGER directory, and fixes checksums.
- format notes and the evidence note give the exact stream address formulas.

## 10. DRM v22 manifests

**FACT** (executable and shipped-data evidence).

A `.drm` record (e.g. `pcx64-w\ironman.drm`) is a manifest of sections and their locations. Hero DRM files contain only the header/name/section/location tables and no section payloads; their file length equals the computed header size exactly.

### 10.1 Header

Seven `u32` fields (0x1C bytes):

| Offset | Name | Meaning |
|---|---|---|
| +0x00 | version | **0x16** (22) |
| +0x04 | name2_len | Byte length of name list 2 (base `+0x1C + n*0x20 + h[2]`; loaded with flag 1) |
| +0x08 | name1_len | Byte length of name list 1 (base `+0x1C + n*0x20`; loaded with flag 0) |
| +0x0C | skip | Skip before section data (rounded when flags bit 0 is set) |
| +0x10 | flags | Manifest flags; bit 0 = 16-byte alignment |
| +0x14 | count | Section count (`n`) |
| +0x18 | main_index | Primary section index (−1 = none); its resource id is stored on the DRM object |

Layout order: header (`0x1C`) → `n × 0x20` section entries → name list 1 → name list 2 → `n × 0x18` location entries. Header size check in the loader: `h[1] + 0x1C + n*0x38 + h[2]`. Names are NUL-terminated strings; a name without `.` gets `.drm` appended.

### 10.2 Section identity entries (0x20 bytes each)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Section size (raw resource payload size, body + refs); also used in reload validation |
| +0x04 | u8 | Section **type** (2 animation, 5 texture, 7 DTP, …; see §15) |
| +0x05 | u8 | Flags (e.g. streamed, resident, optional) |
| +0x08 | u32 | Hash pair part 1 (name/hash of the section) |
| +0x0C | u32 | Hash pair part 2 |
| +0x10 | u32 | Packed: bits 8..11 handler argument (texture stream level 0..3); relocation size = `(v >> 10) & 0x3FFFFC` |
| +0x14 | u32 | Section **id** |
| +0x18 | u32 | Locale mask |

Pack details per format notes: the `+0x10` word packs several small ranges (decompressed-stream level bits at 8..11 and the relocation size starting at bit 10 by the older reading). The canonical field extraction is in the DRM reader (`Section.type`, `.sub`, `.ident`, `.loc`, `.ref_size`, `.body_size`, `.decomp_offset`). Use those accessors rather than hand-shifting for new code.

### 10.3 Location entries (0x18 bytes each)

After the two name lists, one location per section:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | `(type << 24) OR id` |
| +0x04 | u32 | 0 |
| +0x08 | u32 | Offset in the archive part |
| +0x0C | u16 | Archive id (may point into any mounted archive) |
| +0x0E | u16 | `(part << 6) OR stream` (low 6 bits signed, −1 = main) |
| +0x10 | u32 | Stored size |
| +0x14 | u32 | Unknown |

The stored blob is CDRM and decompresses to exactly `relocation + data` bytes. Byte check: every section of all 12 hero DRMs (264,701 sections including the ultra stream) matches, 0 errors.

Rules learned the hard way:

1. **External references resolve through the manifest that declares them.** If material A references shader lib S, then S must be listed in the same manifest (or a declared dependency) — and listed **before** A, so S loads first. Otherwise the material has no technique and the game crashes.
2. **Every reference to a vanilla resource must use the PC location** (PC archive id, PC offset, PC size), not a PS4 location. The port keeps the PC location map = map of `(type, id) -> PC location`.
3. **Header `size` must agree with the payload.** A record that declares `size`/`ref_size`/`streaming address` that does not match the payload fails the read (`0x15B354A` status path). The port's 5 shader libraries showed this mismatch class.
4. **Manifests can reference locations in other archives** (e.g. package 44 references archives 1, 10, 11 and 44). A self-contained hero ships its own copies of everything it needs so it does not depend on another mod's archive.
5. The relocation table (`ref_size` bytes) precedes the section body inside the resource bytes. See §11.

### 10.4 Manifest location versus loaded pointer

- On disk, location = `(archive id, offset, size, part, decomp_offset)`.
- At runtime, the engine maps the section into memory; relocation entries of kind `c0` and `c2` hold **offsets** inside the section (or inside the DTP body), not pointers.
- Never store a runtime pointer back to disk. Always convert through the section's relocation blob.

## 11. Relocation tables and cross-references

**FACT** (executable and shipped-data evidence).

Every resource starts with a relocation table of `ref_size` bytes (the DRM's relocation size). The loader reads it once (`FUN_1415abec0`, RVA `0x15ABEC0`) and patches the section. The base is the section data start.

### 11.1 Layout

```
u32 counts[7]          // counts for fixup kinds c0..c6 in fixed order
entries...             // stored in order c0, c1, c5, c6, c3, c4, c2
padding to 16 bytes    // vanilla fills with 0xCC
```

- The entry order on disk is **c0, c1, c5, c6, c3, c4, c2**, not numeric order.
- Entry sizes differ: c0/c3/c4/c5/c6 are 8 bytes; **c1 is 16 bytes**. Counts are for all 7 kinds; trailing padding aligns the table to 16 bytes.

### 11.2 Fixup kinds

| Kind | Size | Entry | Effect at load | Use in hero data |
|---|---|---|---|---|
| **c0** | 8 | `{u32 at, u32 target}` | `u64[base+at] = base + target` (internal pointer) | Yes: 2.38M in type 7; normal internal pointers |
| **c1** | 16 | `{u32 at, u32 type, u32 id, u32 add}` | `u64[base+at] = handler[type].data(index(id)) + add`; always DTP→DTP (`type 7`), target in the same DRM | Yes: 1.16M in type 7; components pointing at other DTPs |
| **c2** | 8 | packed u64: `at=(v&0x1FFFFFF)*4`, `type=(v>>25)&0x7F`, `id=v>>32` | Optional typed index: `u64[base+at] = index==-1 ? 0: data(index)` | Yes: optional refs (7→{4,5,7,10,12}, 10→{5,9}, 12→{10,12}, 14→7, 15→7) |
| **c3** | 8 | packed u64: `at=(v&0x1FFFFFF)*4`, `type=(v>>25)&0x7F`, `id=v>>32` | `u32[base+at] = handler[type].index(id)` | Never occurs in hero data |
| **c4** | 8 | packed u64: `at=v&0xFFFFFFFF`, `type=(v>>32)&0x7F`, `id=(v>>39)&0xFFFF` | zero `u16[base+at]`, then `u32[base+at]` = old value OR `index(id)` | Never occurs in hero data |
| **c5** | 8 | `{u32 at, u32 value}` | `u32[base+at] = value` (value fixup) | Yes: own clip id at +0x30 (type 2), AnimLib flags, move damage ids |
| **c6** | 8 | `{u32 at, u16 value, u16 0}` | zero `u16[base+at]`, then `u32[base+at]` = old value OR `value` (u16 value fixup) | Yes: 2.55M in type 2 (bone ids), state-graph symbols, the 10 DamageInfo fixups |

The full decode table is in; the relocation reader parses all 7 kinds and round-trips 37,001 blobs byte-identically.

### 11.3 External references and placeholders

- Fields patched by c0 and c1 hold **0 on disk**. Fields patched by c5, c6, and c2 hold the filler **`0f d0`** (u16 `0xD00F`) on disk; the relocation blob is the only source of their values. A raw `0xD00F` in data is a placeholder waiting for a relocation.
- A `(type, id)` reference must be listed in the same manifest (or dependency) and, for materials/shaders, before the referencing section.
- Example: `animated` layer slot `+0x00` is a c2 optional pointer to a StateGraph (`7:<id>`), resolved through the manifest.
- c2 targets listed by type: 7→{4,5,7,10,12}, 10→{5,9}, 12→{10,12}, 14→7, 15→7. 372 c2 refs name sections outside the hero DRM (they resolve to null or to a section another DRM loaded); 453 c2 entries have bit 63 set, which the applier masks off (meaning unknown).
- `ext_refs(blob)` in the port tools lists `(pos, type, ?, id)`; the research reader has equivalents.

### 11.4 Padding and round-trip

- Vanilla relocation tables are padded to 16 bytes with `0xCC`. The loader ignores the padding value; zero is fine for new blobs.
- **37,001 relocation blobs** in the 12 heroes round-trip through the research reader's parser and writer byte-identically, with no write outside its section's data.
- DTPs use the same relocation blob form: 7 counts + entries + body. A section's `ref_size` covers the whole relocation table; the DTP body follows it.
- c3 and c4 never occur in hero data. c1 targets are always type 7 in the same hero DRM.

## 12. DTP data tables and the global ID space

A **DTP** is a type-7 section. It is the workhorse container for all structured data (components, state graphs, move tables, FX, etc.). The subtype selects the layout. The subtype is stored in the packed section type: `subtype = (packed >> 1) & 127` (see format notes for the packed type; the DRM reader implements the extraction).

### 12.1 DTP relocation form

A DTP payload starts with a DTP relocation blob:

```
u32 counts[7]
entries in order c0, c1, c5, c6, c3, c4, c2
16-byte padding (0xCC in vanilla)
```

Then the body. The **7 kinds** for DTPs:

| Kind | Meaning |
|---|---|
| c0 | Internal offset → pointer inside the DTP (or inside the loaded section) |
| c1 | Cross-DTP pointer: write pointer to another DTP's body + addend (the target DTP is loaded first) |
| c5 | 32-bit value fixup (used for some ids and flags) |
| c6 | 16-bit fixup (symbol/global index; also used for the slot-6 references in clips and graphs) |
| c3, c4 | Unused in hero data; preserved on round-trip |
| c2 | Optional/internal pointer (null allowed) |

- the relocation reader splits a DTP into `reloc` + `body` and handles the fixups; the typed view reads the relocated body (`ptr`, `ext`, `opt`, `u32`).
- **First loaded wins:** DTP ids are looked up in a global registry keyed by id. If a mod ships a clone with the same id as a stock DTP, the stock one is often loaded first and the clone is ignored. New content must use **new ids** and repoint every reference.
- DTP ids are 32-bit. They overlap with other section types' ids. A `(type, id)` pair is the true key; type-7 DTPs in mods need unique ids within type 7.

### 12.2 DTP header and subtype

After the relocation blob, the first bytes of the DTP body hold a small generic header: the subtype determines layout. Tools read `subtype = (drm_section.packed >> 1) & 127`. Known subtypes are listed in §15.2. A DTP section's relocation can also carry the `c1` cross-DTP entries that make the DTP graph.

### 12.3 Example: the hero hub DTP (subtype 114)

- The hub is a DTP subtype 114. Header fields at `+0x28` and `+0x30` form an array of components:

```
struct ComponentEntry {
    u64 key;       // hash of the component name (low 32 bits used)
    u64 data_ref;  // pointer/offset to the sub-109 DTP body (with type/id)
}
```

- `hub.named` resolves each entry's key to a component name (e.g. `meleemove`, `animated`, `statecontrol`, `movesetprofile`, `powermeter`, `character`, …). Keys are hashes, not strings; the hash helpers and the atlases map them.
- 51 components are common to all 12 original core heroes; Hulk, Widow, Kamala, and Kate have 52–54 due to extra objects/components. 46 of 52 hub keys were named as of /`captures`.
- Each component's data is its own sub-109 DTP. The hub only stores the mapping and name hash.

### 12.4 Other important DTP relationships

- **Roster** `7:1133877` (subtype 25) is a global table in `globalplayablecharacterdata`; it is not per-hero.
- **Global trait/skill data** `7:1140227` holds skill costs and trait data.
- **Localization table** `7:91385` inside `globallocalization.drm` holds the string key map (2,173 entries + 82 remap pairs).
- **Input bindings** live in the general bank DTP `7:1127155` (6 binding schemes, subtype 15; see §32).
- **Components** reference each other by `(7, id)` external refs declared in the hero DRM.

## 13. Load order, identity, and validation rules

Collected from the port, SDK, and workshop rules. These are the rules that decide whether a mod loads, crashes, or silently does nothing.

### 13.1 Archive and file rules

1. `.nfo` must sit in the game root, with a matching `.tiger`. File base name must follow the archive's expected naming convention.
2. `package` and `dlcindex` in the `.nfo` must match the archive id inside the TIGER header and records. Keep package ids unique across installed mods.
3. Never add a `license` line. Use `custom steamID:997070`.
4. `required 1` first, ascending versions, highest version at mount index 0.
5. Mod archives are plaintext; stock archives are sector-encrypted. Do not write stock-format encrypted sectors into a mod archive (or vice versa).
6. Manifest (`.drm`) record paths are inside the TIGER record table: hash the lowercase path with FNV-1a-64. Keep the same DRM path (e.g. `pcx64-w\wasp.drm`) when replacing, or update references.
7. Every resource blob in an archive obeys: data, pad to 16 bytes, 16-byte `NEXT` tag, ascending `decomp_offset`. Rebuild through the archive rebuilder or the SDK writer, never by appending raw bytes.
8. DRM identity `size` must match payload; DRM location + `ref_size` must match reloc size. Validate after edits.
9. Manifest dependency/order: shader libs before materials; any referenced resource listed in the same manifest or a declared dependency; external reference locations point at the correct archive (PC location for PC resources).
10. The engine gates mod archives (id ≥12) with two conditions in the outfit/mesh path: archive id ≥12 and path containing `charactermesh__` or active-outfit ownership. Custom meshes must carry the `charactermesh__<hero>__<slot>...` name pattern and be equipped as an outfit; a mesh alone is invisible.
11. Only the **highest-numbered package member** of a roster set publishes the combined hero, gear, perk, outfit, catalog and zone tables. Keep all packages of a set together. Do not mix individual packages from different sets. The merged table's rows are not individually 16-byte aligned: row 0 starts at body `+0x18`; the `REC + 8` tail block stays 16-aligned (`REC = 0x248`, which is 8 mod 16, so only odd row counts align). Use the SDK's alignment checks, not the old assertion.

### 13.2 Relocation and ID rules

1. DTP global ids: first-loaded wins. Use fresh ids for clones.
2. Internal offsets and pointers must be expressed through the correct fixup kind: c0 for internal pointers, c1 for cross-DTP, c2 for optional, c5 for u32 values, c6 for 16-bit symbols. A hard-coded loaded pointer crashes.
3. Never move a DTP body's referenced strings/arrays without updating their relocation entries. String pointers are common (e.g. PowerMeter row names).
4. String constants that are `"Ironman"` or other owner names are real data, not labels. Clone and patch them (see PowerMeter clone, §43.2).
5. Offline data access: read via `avre.fs`, `hero`, `moves`; do not trust earlier AI reconstructions or high-level layouts without checking the executable.

### 13.3 The modal error and its causes

"Error while reading game data." on load usually means one of:

- blob order or `NEXT` tag wrong;
- declared size/ref size mismatch;
- missing external reference in the manifest;
- material listed before its shader libs;
- archive id/location mismatch;
- bad locale/stream entry.

On first load failure, check these in that order. Port crash logs and `stall_trace.log` identify which record the engine was reading (`hook 24` logs reads, `hook 25/26` log the error; see chapter 48).

## 14. Other ciphers and hashes: LocalString, saves, string IDs

### 14.1 LocalString (`type 17`) cipher

**FACT** (executable and shipped-data evidence).

Localized strings are stored obfuscated with a 6-step byte transform. The transform as recorded:

```
b = b ^ 0xC9
b = b - 0x21
b = rotate_right(b, 3)
b = b - 0x7D   (mod 256)
b = b ^ 0x1F
b = b - 0x7B   (mod 256)
```

- The exact direction (whether this sequence encodes or decodes) is fixed by the reader/writer in VISION and the research reader; decrypt with the inverse sequence.
- A `type 17` section holds the string table for **16 languages**; English is index 0. Section ids are per-string-table. `globallocalization.drm` also carries the **key map** in DTP `7:91385`: 2,173 entries plus 82 remap pairs.
- Prefix strings: names in the roster and UI reference string keys. Custom heroes add new string tables with new ids and `0xFFFFFFFF` locale mask (neutral), or per-locale entries.
- Mod strings for Wasp were written under string base 62500 (the spec file: `ui.string_base`).

### 14.2 Save/profile encryption

**FACT** (executable and shipped-data evidence).

Details in §46. Summary:

- Local `.pro` and `.sav` payloads are **not** plain JSON. The readable profile JSON keys are the in-game schema names, but the file payload is encrypted.
- Save file = encrypted payload + **8-byte CRC-64 trailer**.
- Encryption: **AES-128**, key derived from SHA-1 over salt `25 E2 E3 53 51 54 76 9D` plus an 8-byte seed; key via `CryptDeriveKey(0x6801)` (CALG_AES_128).
- `0xDEADBEEF` is used as a profile check value.
- Slots: `savegame%02d` (max `0x1000000` bytes) and `profile`/`.pro`. The 8-byte seed is part of the save header; the same seed is needed to decrypt.
- Save edits are done with the SDK's save tools; keep backups (the port save backups).

### 14.3 Name and string hashing

- **TIGER record names:** FNV-1a-64 over the **lowercased** UTF-8 path (e.g. `pcx64-w\ironman.drm`).
- **Component keys:** the hub stores each component name as a hash (`key = h64(name)` truncated to 32 bits). Named keys are catalogued in in-game captures and the hash helpers.
- **Prefixed IDs:** `prefixed_id(namespace, name)` is used for typed names such as `prefixed_id("dlc", "DLC_Hero_<Name>")` in the roster license field and `prefixed_id("FxEvent", name)` for FX events. FX events: 15 named plus 80 unnamed in the current FX namespace census.
- **Other hashes in data:** damage classes are 32-bit hashes (light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108`); move keys (`+0x168`) are 32-bit keys, not name hashes; event opcodes are bytes.

# Part III — Resource types and byte layouts

## 15. Section types and DTP subtypes: master tables

### 15.1 Section types

A section's type is the byte at DRM identity `+0x04`. Types confirmed across the PC archive set and VISION parsers:

| Type | Name | Layout chapter | Status |
|---|---|---|---|
| 1 | Empty | — | Named only |
| 2 | Animation (`type 2` clip) | §16 | Well studied |
| 3 | SpeedTree (`FUN_1416672d0`) | — | Named only |
| 4 | PoseSpaceDeformer | — | Named only |
| 5 | RenderResource, kind 5 (Texture) | §17 | Well studied |
| 6 | Wave / sound (FSB5) | §18 | Partly studied |
| 7 | DTPData (data table) | §12, §15.2 | Well studied |
| 9 | ShaderLib (DXBC) | §19 | Well studied |
| 10 | RenderResource, kind 10 (Material) | §20 | Well studied |
| 11 | Object | §21 | Mostly studied |
| 12 | RenderResource, kind 12 (Model/Nesh/DNADB) | §21 | Well studied |
| 13 | Enlighten | — | Named only; not a collision mesh |
| 14 | Zone | §22 | Studied for hero zones |
| 15 | AnimLib | §23 | Well studied |
| 16 | Biome | — | Named only |
| 17 | LocalString | §24 | Well studied |

There is no section type 8 in the handler table. Section type ids 1–17 map to `DAT_1436771a0[type]`.

Sections are identified by `(type, id)` through a manifest. A section also has a locale mask and flags; mods mostly use neutral masks.

### 15.2 DTP (type 7) subtypes

The subtype is `(packed >> 1) & 127` from the DRM section identity. Registered DTP subtypes with a finalize handler (`FUN_1415acd90`): **13, 19, 32, 42, 43, 74, 75, 80, 90, 99, 121**. Others (105, 106, 109, 114, 124, …) have no finalize handler. Model (subtype 26), Nesh mesh (27) and DNADB (126) are **type 12** subtypes, not DTP subtypes.

| Subtype | Name / role | Layout chapter |
|---|---|---|
| 13 | SoundPlex data (kind tags; reaches type-6 banks only as HYPOTHESIS) | §18 |
| 19 | DATFXA: animation event list (`7:19`) | §25 |
| 25 | GPCD: playable character roster record table (`7:1133877`, sub 25) | §29 |
| 32 | FX data (emitters, curves, colour LUT) | §25 |
| 40 | ActionGraph (behaviour graph nodes; 732 node types catalogued) | §25 |
| 42 | Camera | §25 |
| 43 | CameraShake | §25 |
| 74 | DialogueSheet | §26 |
| 75 | GraphicsOverride | — |
| 80 | DamageInfo (`7:80`) | §37 |
| 90 | LootTable | §26 |
| 99 | DynamicPercussionData | §26 |
| 105 | Skeleton (hub `+0x78`) | §40 |
| 106 | StateGraph (`7:106`) | §34 |
| 109 | Generic component data (most hub components are sub-109 DTPs) | §31 |
| 113 | Table reached from `7:19` type-0 events (sound/FX HYPOTHESIS; 57 × 0x28-byte entries) | §18, OPEN |
| 114 | Hero hub / core object (component map) | §30 |
| 121 | SpeedTreeTextures | — |
| 124 | Unknown (queued separately at load) | OPEN |

If a subtype is not listed, read its bytes through the relocation form (§11) and locate its handler/readers the same way.

## 16. Animation (`type 2`)

**FACT** (executable and shipped-data evidence).

Type-2 clips are the actual keyframe tracks sampled by the animation system. There are two internal encodings selected by header byte `+0xB3`.

### 16.1 Clip header

| Offset | Type | Meaning |
|---|---|---|
| +0x30 | u32 | Self id (slot-5 copy of the section id; update when cloning) |
| +0x34 | u16 | Frame count `nf` (`0` = empty/invalid; `1` takes the single-frame path) |
| +0x36 | i16 | Milliseconds-per-frame scale. Vanilla clips store `100`. Duration = `+0x36 * +0x34 * state_scale(FUN_141232f10)`. The engine clock is 3000 ticks/s |
| +0x38 | u16 | Bone count `nb` (length of the global bone-ID array at `+0x60`) |
| +0x3A | u16 | Extra track count A (camera/attribute/float curves) |
| +0x3C | u16 | Extra track count B |
| +0x3E | u16 | Extra track count C |
| +0x42 | u8 | Root-motion / delta flag (`FUN_141205ff0` line 72) |
| +0x48..+0xA8 | ptrs | Optional track/curve pointers (relocated, slot 0; zero allowed) |
| +0x60 | u16[nb] | Global bone-ID array (slot-6 symbol fixups; remapped at load) |
| +0xB0 | u8 | Batch count (`ceil(nf / 16)` for batch clips; 0 for keyframe) |
| +0xB3 | u8 | Format: `0` = keyframe, nonzero (`1`) = batch |
| +0xB8..+0xE0 | ptrs | Batch metadata: absent bitset, fixed bitset, fixed vec3s, anim ranges, batch sizes, batch blobs (relocated) |
| +0xF0 | ptr | Clip data pointer (relocated) |

Additional slot-6 fixups start at `0xF8 + 2*k` in the relocation table for the bone array (see the clip encoder).

### 16.2 The two encodings

| `+0xB3` | Format | Decoder | One-frame path | Secondary relocations | Iron Man sample |
|---|---|---|---|---|---|
| 0 | Keyframe | `FUN_141209030` → `FUN_1412266a0` | `FUN_1412095c0` | `0x60, 0x68, 0x70, 0x78, 0xF0` | 19 / 50 |
| nonzero (1) | Batch | `FUN_1411ff1f0` → `FUN_1411fe950` + `FUN_1412285a0` → `FUN_141227a30` | `FUN_1411ff740` | `0x60, 0x80..0x90, 0xB8..0xE0, 0xF0` | 31 / 50 |

- **Batch format** is what the clip encoder writes: `+0xB3 = 1`, `+0xB0 = ceil(nf/16)`, `+0x34 = nf`, `+0x38 = nb`, `+0x3A..0x3E = 0`, `+0x30 = self_id`. Bones whose mapped local index is `0xFFFF` are skipped (`FUN_14121bf00`).
- **Keyframe format** is the older/alternative encoding. The engine dispatches on `+0xB3` for every clip through vtable `+0xF0` (`DAT_1432b58f0[clip_id]`), so both formats must be handled by readers.
- Zero pointers in `+0x48..+0xA8` are valid; extra-curve consumers guard on count > 0. `drop_extras=True` zeroes `+0x3A..+0x3E` and drops the optional `+0x80..+0xA8` relocations.

### 16.3 Channels and sampling

The clip decoder notes (channel/compression cases) are covered by the animation evidence and analysis notes. Topics:

- Bone pose rows and caps; rotation, translation, scale channels; quantised rotation decoding; per-bone default pose.
- Masks and mask channels; additive/overlay layers; layered factor curves; segments and nested tracks.
- Selectors, receivers, listeners, indirect references, tail data, blend shapes, scalars.
- Root motion (delta) extraction; event timing; the runtime bone remap (see §40).

The work is validated offline: the SDK animation-set builder, the clip encoder, and the clip encoder build clips that the engine accepts in live tests (Wasp Kick `15513` replay, custom moves in live game; see chapter 47).

### 16.4 Runtime clip lookup

- `DAT_1432b58f0[clip_id]` holds the loaded clip pointer (set by `FUN_1412f7440` when the type-2 clip loads).
- `FUN_1412f7560` initialises AnimLib entries: `entry[+4] = entry[0]` only if the clip is already resident (`DAT_1433e0b60[clip_id] != 0`), otherwise `-1`. **This is a one-shot at bank init.** All clips a bank needs must be loaded in the same DRM before the bank initialises, or the entry stays `-1` forever (freezing the hero in a pose).
- The clip's resolved bank entry then points at `DAT_1432b58f0[clip_id]` via `FUN_14122daa0` → `FUN_14122cc80`.

## 17. Texture and render resources (`type 5`)

**FACT** (executable and shipped-data evidence).

`type 5` is the render-resource type for textures (the same type id covers other render resources in some listings; the texture layout is the one deeply documented).

### 17.1 Texture header

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u16 | Magic `0xC1CD` (little-endian `CD C1`) |
| +0x02 | u8 | Kind (0, 3, or 7 seen) |
| +0x03 | u8 | Flags |
| +0x04 | u32 | Engine pixel format |
| +0x08 | u32 | Total chain bytes |
| +0x0C | u32 | Chain bytes held in chunk 0 |
| +0x10 | u16 | unknown |
| +0x12 | u16 | unknown |
| +0x14 | u8 | Mip count |
| +0x15 | u8 | Dimension: 1/4 = 2D, 3 = cube |
| +0x16 | u16 | unknown |
| +0x18 | u16 | Width |
| +0x1A | u16 | Height |
| +0x1C | u16 | Depth |
| +0x1E | u16 | unknown (nonzero on some cubemaps) |

Header size: **0x28 bytes** (verified across 10,000+ textures).

- **Engine format → DXGI format = engine value + 3.** This offset is the single most common conversion mistake. VISION has the full table (block formats, 84 BGRA8, 91 BC6H, …).
- **Chunk layout (VISION):** chunk 0 = the 0x28 header, then `u32[mips]` mip offsets into the chain (only when `total != chunk0_bytes`), then an optional extra block (`28 + 16*N` bytes, ~5% of textures), then the small-mip tail (the last `c0_bytes` of chunk 0). Chunk `k>0` is one large mip each; the highest chunk holds mip 0. The top chunk is often in the ultra sub-archive (stream `0x10`). Full chain = chunks `k>0` in descending order (main and ultra) + chunk-0 tail. Some ids carry two complete single-chunk textures (main and ultra); both are exposed as variants. There is no separate "RCEN chunk header".
- **Ultra/streamed mips:** high-resolution mips can live in ultra stream records (mask `0x20000000`, stream ≠ main). The engine loads them on demand; a mod should keep the streamed record and update its sizes when replacing a texture.
- **PS4 GNF:** PS4 textures are tiled (GNF layout). Conversion to PC requires detiling with the GNF block layout for the format, then writing the PC linear layout. The port tools do this.
- **PC UI textures (PCD):** some UI texture sets are stored in `type 5` with special format flags and a PCD tail; the `ingame_menus` / `global_menus` DTPs reference those sets.
- **Hero textures:** hero bodies/suits are `type 5` resources referenced from materials, usually packed into the same DRM as the outfit mesh. `charactermesh__…` naming applies to the mesh/material side; textures are referenced by id through material slots.

## 18. Sound: FSB5 (`type 6`) and SoundPlex (`7:13`)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

### 18.1 Type 6 (FMOD FSB5)

- A `type 6` section payload has a wrapper header, and the FMOD sample bank **FSB5** starts at **+0x14** with the magic `FSB5`.
- Header `+0x14`: `FSB5` signature, version, sample count, sample header size, name table size, data size, mode/flags, hash. The sample modes include FMOD's standard codecs (PCM, ADPCM, FADPCM, Vorbis, etc.).
- The inner FSB5 sample table and data blocks follow the FMOD FSB5 specification; VISION parses it and the FSB5 helper builds replacement banks.
- **Type-6 ids collide with other section types** (same numeric id can appear as type 6, type 5, type 2, type 17, type 7). Always resolve by `(type, id)`.
- The `sub_part`/stream field matters: some type-6 sections are stored with `sub_part = 127` in a way that broke the naive indexer in the FSB5 helper. This is a known bug in that helper (earlier analysis §10.2) — fix before trusting it for all IDs.
- ~1% raw streams in archives are audio payloads that bypass CDRM compression; the wrapper still applies.

### 18.2 Sound wiring (`7:13`, `7:19`, `7:113`) — the chain is NOT established (verified-format notes)

Earlier notes claimed a proven chain `7:19 → 7:113 → 7:13 → type 6 FSB5 → FMOD`. **That chain is not proven.** Treat it as HYPOTHESIS/OPEN.

**Facts:**

- Type 6: Iron Man has 2,152 type-6 resources and Kate 1,984; all sub 0, all with `FSB5` at `+0x14` (300 checked); ids run 10..9997. Type-6 ids overlap other kinds (874 of Iron Man's 2,152 also exist as type 2 (866), type 17 (9), or type 14 sub 103 (1); e.g. 2278 is both a type-6 id and Iron Man's 14:103 object). A slot-5 value equal to a type-6 id proves nothing unless the id exists **only** as type 6. Earlier "7:19 → type 6" matches (ids 44, 47, 2278) were such collisions.
- **No typed reference to type 6 exists:** no type-7 resource in `ironman.drm` has a slot-1 or slot-2 reference to type 6.
- `7:13` (SoundPlex data): 1,695 DTPs in Iron Man; u32 `+0x00` is a **kind** (6 ×1473, 13 ×99, 0 ×59, 8 ×48, 9 ×11, 7 ×5); the slot-5 id at `+0x10` is the record's own id in all 1,695; there are no strings. It is not a "node types 0–16" graph in the way earlier notes described.
- `7:19` type-0 events with flags `0x50/0x54/0x58` (1,437 in Iron Man): `+0x0C` holds a `7:113` id (e.g. 1457816); that `7:113` record (body 2,312) has **57 entries of 0x28 bytes** from `+0x20`, each with a small slot-5 id at entry `+4` (values 1..57). `+0x10` is a small id; `+0x18` is the event list's own id. HYPOTHESIS only: event → 7:113 entry → sound or FX.
- **Sound components (Iron Man core 7:1185092):** `sound 7:250819` (body 636, `+0x00` = 11, 24 pointers, 18 slot-5 ids) reaches `7:13` kinds 6, 0, and 13. `soundskeletal 7:250822` (body 2,960, `+0x00` = 1) reaches `7:13` kind-7 records. `statecontrol 7:250826` has 163 slot-5 ids: 91 are `7:42`, 34 are `7:43`, 13 are `7:113`, 13 are absent, and **12 exist only as type 6** (3363–3366) inside small blocks of u32 opcode-like words at `+0x24` or `+0x84` (48–264 bytes, no strings). Those 12 are the **only unambiguous type-6 references** in `ironman.drm`; HYPOTHESIS: a statecontrol script op naming an FSB5 bank.
- `7:107`: 14 per DRM, 20 bytes each and **not a DTP** (no relocation table): `{u32 0x12/0x16/..., f32 1.0, f32 100.0/1000.0, …}`; referenced as slot-2 externals from `7:109` (11) and `7:114` (5). HYPOTHESIS: small parameter records, not sound references.

**Consequence for builders:** do not emit sound references yet. `EventListCompiler` reports `TimedEventSpec.sound_id` in `unsupported` with a warning and writes nothing. The SDK's the SoundPlex helper / `build_soundplex_case3_dtp`, the FSB5 helper, and the Wwise helper remain experimental; live test 4 loaded a custom type-6 FSB5 but the zap chime was not clearly audible (OPEN). The the FSB5 helper `sub_part=127` indexing bug is still open.

## 19. Shader libraries (`type 9`, DXBC)

**FACT** (executable and shipped-data evidence).

- A `type 9` section is a shader library: a container of **DXBC** programs (VS/PS/CS/GS/HS/DS) with an index table. The name "ShaderLib" is the engine's.
- Each DXBC program is standard Microsoft DXBC: `DXBC` header, checksum, chunks (`RDEF`, `ISGN`, `OSGN`, `SHDR`/`SHEX`, `STAT`, …). VISION parses the container and programs and can dump them through its raw export.
- A material's passes reference shader libs and technique/entry pairs; the library must be in the same DRM and **before** the material.
- **PC shader libs keep their PC identity and location.** In the Spider-Man port, PS4 programs are translated into PC DXBC and packed as new libraries. For new effects/heroes we clone existing PC libs where possible; a new shader must be a valid DXBC program of the same pipeline and signature.
- PS4→PC translation notes (attribute map, stream remap for `NORMAL0`, skin-weight denormal root cause, cb0/cb1 handling, entry tables) are in chapter 48.

## 20. Materials (`type 10`)

**FACT** (executable and shipped-data evidence).

### 20.1 Layout

- The material body is a fixed header whose main magic is `DtaM` at **+0x94** (`VISION` decoded the body on Iron Man classic materials).
- **Pass pointer slots:** `+0x98 + 8k` for `k = 0..7` (null = unused pass; slot 0 is a depth/shadow pass with only a vertex stage). Each pass record is **0x118 bytes**.
- **Pass record:** `+0x08` vertex-stage ShaderLib ref, `+0xC8` pixel-stage ShaderLib ref, `+0xD0` u8 texture count (+ padding), `+0xE0` pointer to the texture table, `+0xE8` u32 count of float4 material constants, `+0xF0` pointer to the constants block ("cb3": tint, UV scale, …), `+0xF8` four further constant-block pointers, `+0x30` shared-block pointer.
- **Texture slots:** **24-byte entries**: `+0x00` texture ref `(5, id)`, `+0x08` u32 class (0/1/2; 1 seen on sRGB albedo), `+0x0C` f32, `+0x10` f32, `+0x14` u8 shader slot, `+0x15` u8 `0xFF`, `+0x16` u8 flags, `+0x17` u8 filter.
- The material has external references to: shader libraries (`type 9`), textures (`type 5`), and sometimes other helpers. All must be declared in the same DRM. The DRM section list must put shader libraries **before** the material.
- Some materials carry a PCD/UI tail used by UI-only material variants.
- **Material slot mapping for copies:** when cloning a suit, the material-index mapping from the template must match one-to-one (`mi == len(body materials)`) or the build asserts (see the Black Widow S01 patch notes: Iron Man MarkIVIconic has 21 slots, Kate's suit has 24). A slot-count mismatch between template and body is a real failure mode.
- A known bug in the classic Spider-Man body port: the material slot limit truncates extra slots on the classic body. Check slot count when reusing a body.

## 21. Object, model, DNADB, and type 13 (`types 11–13`)

### 21.1 Type 11 Object

- An object section describes an entity/prefab: a list of components and/or a reference to a hub-like object data. For world objects (`wp_*`, `pr_*`, `fx_*`), the object carries the components that make it behave as a weapon origin, projectile, FX emitter, etc.
- Hero objects are not type 11: they are hub DTPs (subtype 114, §30). Type 11 objects appear as zone objects and referenced actors.
- Object data is reached in zones via type-14 sub-103 descriptors (§22).

### 21.2 Type 12 Model (render resource)

**FACT** (executable and shipped-data evidence).

Subtypes of type 12:

1. **Subtype 26 — model record (`.mamodel`):** its relocation table's external `Model` ref names the mesh data (subtype 27) and external `Material` refs, ordered by body offset, are the **material slots**.: FUN_14142b0c0 reads `model+0` → mesh, `*(model+0x10)+8+i*8` → material i, `*(model+8)+8+i*8` → optional ref i. the data census's `model_ref: [12, <id>]` column actually lists DNA databases (the next item), not meshes.
2. **Subtype 27 — Nesh mesh data:** the vertex/index buffers and mesh parts. Magic **`Nesh`**; loader FUN_141411c50 (the 0x1E0-byte object is `cdc::CommonRenderModelData`).
3. **Subtype 126 — DNA database (RigLogic facial rig), not a mesh:** begins with text `DNADB 1 2`, then text and protobuf-like records with RigLogic control names (`CTRL_expressions.*`), `FACIAL_*` joints and `head_*` names. RTTI: `persistence::DNADB`, `DNAEntry_{SkinWeights, BlendShapes, DNAGeometry, …}`, `UFCRigLogic::RigLogic`.

Nesh layout (header copied to object `+0x20`, so header offset X = object offset X + 0x20): optional blocks → buffer table → palettes → vertex formats → vertex data → indices → groups.

| Header offset | Size | Meaning |
|---|---|---|
| +0x00 | 0x130 | `Nesh` magic; `+0x04` flags (`0x80` = 32-bit indices (DXGI 0x2A), else 16-bit); `+0x08` u32 index count; `+0x60` u16 group count, buffer count, bone-map count, LOD-band count; offsets at `+0xF8` to group, buffer, bone-id, LOD tables; `+0x118` index data offset; `+0x120` optional block offset |
| buffer | 0x78 | u16 palette count at `+0x20`, u32 palette at `+0x28`, vertex data offset at `+0x30`, vertex format offset at `+0x50` |
| vertex format | 0x10 + 8·nattr | `{u64 hash, u16 nattr, u8 stride, u8 stride2, u32 0}` then elements `{u32 semantic CRC32, u16 offset, u8 format, u8 stream}` |
| group | 0x70 | `+0x0C` first index, `+0x10` triangle count, `+0x14` vertex count, `+0x18` flags, `+0x28` LOD band (1-based), `+0x40` material slot (u64), `+0x48` five optional indices |
| LOD band | 0x48 | distance pairs (HYPOTHESIS: view-distance range) |
| bone map | n_bones × u32 | global bone index map (identity in every hero mesh found) |

- **Vertex semantic hash:** `FUN_141659ea0(name)` is an **MSB-first CRC32** (polynomial `0x04C11DB7`, init/final XOR `~0`). Verified ids: Position `0xD2F7D823` (format 2, 12 B), Normal `0x36F5E414` (17, 4 B), Tangent `0xF1ED11C3` (17), Binormal `0x64A86F01` (17), Texcoord1 `0x8317902A` (20/1), Texcoord2 `0x8E54B6F3` (20/1), Color1 `0x7E7DD623` (4, 4 B), SkinIndices `0x5156D8D3` (26/27), SkinWeights `0x48E691C0` (8/27).
- **Skinning:** format 8 weights sum to 255; formats 26/27 appear in 32-bit-index meshes and are still OPEN (possibly >4 influences). Palette entries are skeleton bone indices. The bone map length equals the skeleton's bone count and is the identity in every hero mesh found.
- **254 hero meshes bind** to the skeleton system (out of the hero mesh census); binding uses the skeleton's permutation/mapping tables (§40).
- **Hero bodies live in `hybrid_*` DRMs** (suit/body packages), not always in the hero's main DRM. A hero DRM holds the hub and gameplay data; the body mesh + materials + textures are in separate outfit/body DRMs referenced by variant/outfit entries.
- Mesh names matter: `charactermesh__<hero>__<slot>__<part>__…__versionNN`. The engine's mod-outfit gate (`archive id ≥ 12`) looks for `charactermesh__` paths when binding active outfits.
- PS4 Nesh differences: some vertex formats and fields differ; the port's `mconv_lib.convert_model` converts Spider-Man suit models (normal encoding, LOD flags). A resource that does not start with `Nesh` is not mesh data — do not "fix" that.

### 21.3 Type 13 Enlighten

- Type 13 is **Enlighten** (lighting/global-illumination data), not a collision mesh. The handler table has no collision-mesh section type. Physics collision for projectiles and world queries uses native runtime queries, and hero gameplay hit volumes are move-event contact volumes (opcode 3, §36).
- Type 13's internal layout is not researched; hero mods do not need it.

## 22. Zones and biomes (`types 14, 16`)

### 22.1 Type 14 Zone

- A zone DRM (`zonelist.ids` maps zone ids to DRM file names) contains a type-14 **ZoneSection** whose id equals the zone id.
- The zone section lists zone objects (`zp_*`, `wp_*`, `pr_*`, `hero_*`, hubs, etc.). In the hero chain: `variant +0x08` is a u16 zone id → `ids\zonelist.ids` → `<zone>.drm` → type-14 ZoneSection → hub (`7:<hub id>`, subtype 114) → components.
- Zone object descriptors are DTP **subtype 103** records inside the zone data. They declare objects such as `wp_spiderman_animated_web_right` or `pr_ironman_rocket`.
- Port lesson: the PS4 port put zone descriptors into archive 20 for two web DRMs (`14:21224`, `14:21225`). Removing them did not fix the `World::AcquireEntity(21224, true)` crash; no payload in the archive referenced those type-14 ids. The crash came from the hero/world data requesting an entity whose registry entry was absent; a DLL null guard (hook 34, `0x13B74C0`) was added (see chapter 48).

### 22.2 Type 16 Biome

- Biome data (environmental/zone biome settings). Named only; not needed for hero work.

## 23. AnimLib (`type 15`)

**FACT** (executable and shipped-data evidence).

AnimLib is the bridge between animation IDs used in graphs and the actual type-2 clips.

### 23.1 Layout (verified-format notes, verified on 1172581 and 250708)

- Header: **0x28 bytes**: `+0x00` owner id (slot 5), `+0x08` and `+0x18` both point to the entry array at `0x28`, `+0x10` u32 count. Body size = `0x28 + 0x20·n` exactly.
- Entries: **0x20 bytes** each:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Clip id (slot 5; a type-2 section id in 1873/1873 and 1060/1060 entries) |
| +0x04 | u32 | `−1` on disk (no exceptions); resolved at bank load to the clip id if the clip is resident, else `0xFFFFFFFF` |
| +0x08 | u64 | Optional slot-2 external to a `7:19` event list (1383 / 855 entries) |
| +0x18 | u32 | Flags: `0x21` in 1677/1873; also `0x33`, `0x34`, `0x52`, `0x74`, `0x72` |

- `AnimLibSection` vtable slot 12 (`FUN_1415B0D30`) runs on bank load: it calls `FUN_1412F7560(rows + 0x18, count + 0x10)` and registers the bank by section id (`FUN_141237F00` into `DAT_14321DF90`). For each 0x20-byte row it sets `+0x04 = +0x00` if `DAT_1433E0B60[clip] != 0` (clip loaded), else `0xFFFFFFFF`; a zero clip id also gets `0xFFFFFFFF`.
- `AnimSetBuilder` matches this layout except that its entry array starts at `0x30` because of 16-byte block alignment.

- The runtime lookup `clip_id → DAT_1432b58f0[clip_id]` is done by `FUN_14122daa0` → `FUN_14122cc80` (bank lookup) and `FUN_1415b0d30` / `FUN_1412f7560` (AnimLib init).
- Example hero banks: Iron Man slot 11 uses graph `7:1449601` and bank `7:250708`; Widow uses graph `7:1445920` and bank `7:1445921`; shared pool graph `7:1934549`. `animated` holds up to 28 layer slots per hero (see §30, §39).

## 24. Localized strings (`type 17`)

**FACT** (executable and shipped-data evidence).

- Type-17 sections hold string tables; each table has 16 language slots with English at index 0. The text bytes use the 6-step cipher in §14.1.
- `globallocalization.drm` contains:
 - DTP `7:91385`, the global string key map: **2,173 entries plus 82 remap pairs**, mapping hashed string keys to `(section id, offset)` in the string tables.
- UI and roster data reference strings by hashed key, not by literal text. To add or change text:
 1. Add a new type-17 string table (or append entries to a mod-local table) with encoded bytes.
 2. Add the key → location entry to a mod-local copy of the key map (new DTP id) or reuse an existing key only if you intend to change that text globally.
 3. Update the referencing UI/roster fields.
- Custom hero localization in the character SDK adds strings with a neutral `0xFFFFFFFF` locale mask (all languages show the same text unless per-language tables are built).
- See the SDK string and skill-tree notes for skill card strings.

## 25. Event lists (`7:19`), FX data (`7:32`), cameras (`7:42`, `7:43`)

### 25.1 `7:19` event lists (DATFXA)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

Two different things carry "events". Do not confuse them:

1. **MeleeMove timeline events** — fixed 0x68-byte records inside the move table, 41 opcodes (§36).
2. **`7:19` animation event lists** — variable-length typed records referenced from AnimLib entries and elsewhere, terminated by a `u16 0xFFFF` sentinel.

Observed layout facts for `7:19` lists:

- A list is a sequence of typed entries ending with `u16 0xFFFF`.
- Entry types observed: `0`, `1`, `2`, `5`, etc. Each begins with a small header (type, flags, size) followed by payload.
- Flags value `0x60` appears on entries.
- **Sound entries** use a **32-byte header** before their sound event reference.
- The list's entries are consumed at runtime by the animation event dispatcher; type-0 events with flags `0x50/0x54/0x58` hold a `7:113` id at `+0x0C` (see §18.2; the route from there to type-6 banks is OPEN).
- The SDK builder for these lists is the SDK event-list builder and the event-list builder tests; the full per-type payload layout is in earlier analysis §9 and the evidence note.

### 25.2 `7:32` FX data

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- DTP subtype 32 is a particle/FX asset: an array of **emitters** with a **160-byte stride**, each with modules/curves, plus a **colour LUT of 31 BGRA entries** at offset **124** of the curve block.
- FX are referenced through the `fxeventhandler` component (key `0xbac5a9aa`) and `fxtarget` (key `0xd405b931`). The handler tables: events **0x30** bytes each, handlers **0x28**, triggers **0x38**, conditions **0x18**.
- `MeleeMove` record `+0x24` is the move's FX key, looked up in the handler map. Opcode-1 timeline entries in FX context use a key to trigger FX; projectiles carry an FX id at `+0x4C`.
- `FUN_141576bf0` is the FX play entry (`FXFXAPlay`).
- FX event names map through `prefixed_id("FxEvent", name)`: 15 named events and 80 unnamed in the current FX namespace census.
- FX colour, curve, and magic helpers exist in the SDK, plus the Wasp `fx_restyle` spec field (hue/saturation remap). Restyled FX keep private object copies so other heroes do not change.
- FX particle objects live in zone data (`fx_*` objects); `ActionGraph` (subtype 40) nodes drive FX behavior (e.g. `AGInstanceSetUniformScale`). 732 ActionGraph node types are catalogued in the Workshop notes (Workshop analysis); the Workshop documents each node's settings and which packages use which effects.

### 25.3 Cameras (`7:42`) and camera shakes (`7:43`)

- `7:42` camera definitions (shot/follow/exploration/aim settings, FOV, offsets, damping) and `7:43` camera-shake definitions (amplitude, duration, frequency curves). Used by heroics, cinematic hits, and champion/heroic camera actions.
- Live evidence: heroics trigger camera events by name, e.g. `Camera_Ironman_Heroic_Support_Start/Stop` (from the `7:19` event list referenced by the EMP bank entry `1060`), proved in live test 3E (§47).
- Hero camera scaling hooks (runtime): `ExplorationCameraController` RVA `0x1A5B9C0`, `AimCameraController` `FUN_141A68BB0`; Giant Form scales camera distance (see §43).

## 26. Roster, damage, loot, and other DTP subtypes

Short entries; full layouts in the linked chapters.

| Subtype | Role | Notes |
|---|---|---|
| 25 | GPCD roster (`7:1133877`) | 13 records × `0x248`; full layout §29 |
| 74 | DialogueSheet | Dialogue lines/cues and subtitles; named only |
| 80 | DamageInfo | Full layout §37 |
| 90 | LootTable | Gear/loot rolls; named only |
| 99 | DynamicPercussionData | Dynamic music/percussion cues; named only |
| 105 | Skeleton | Full layout §40 |
| 106 | StateGraph | Full layout §34 |
| 109 | Generic component | Most hub components are sub-109 DTPs; layout depends on the component (§31) |
| 114 | Hero hub | Component map (§30) |
| 121 | SpeedTreeTextures | Named only |
| 124 | Unknown | OPEN |
| 126 | DNADB / RigLogic | Facial rig data |

Other data families that appear in DTPs:

- **Trait/skill data** `7:1140227`: skill tree costs and trait definitions (see §44 and skill-tree notes).
- **Input bindings** `7:1127155` (subtype 15): 6 binding schemes, 0x48-byte scheme entries, 0xF0 action rows (§32).
- **PowerMeter** per-hero DTP, e.g. Iron Man `7:250811`: 33 meter entries, 20,464 B raw (§43.2).
- **Global localization** `7:91385`: key map (§24).
- **Zone object descriptors**: subtype 103 (§22).

## 27. UI resources (GFx, Flash, HUD)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- Menus and HUD are built on Scaleform/GFx (Flash movies). The game ships GFx movie packs in DTP resources named for UI modules (e.g. `ingame_menus`, `global_menus`). the PCD and PowerMeter tools (JPEXS Free Flash Decompiler) is used to inspect and patch GFx/Flash payloads.
- UI DTPs hold a list of movie/resource entries with PCD tails; texture sets for UI use special `type 5` textures.
- **Power meter HUD** is driven by the hero's PowerMeter DTP (`§43.2`): meter segments and values are read from DTP rows; row 11/12/13/25 carry hero name strings at `+0xB8`/`+0x98` (the `ReadHeroCharName` path).
- **Roster screen/UI:** hero selection, preview, and portraits use the roster row's name SID (`+0x18`), card text (`+0xD8`), inline card art (`+0x40/+0x48`), and UI pointers (`+0x48`, `+0x70`, `+0x90`, `+0xB8`, `+0xE0`, `+0xE8`, `+0xF8`); the list is built from availability-gated rows (§29.3). There is no `+0x218` icon field. Outfit card art uses outfit records, `globaloutfitdata` DTP `1138808`, and catalog nodes. The roster-selection slot 52 (`RVA 0x233E820`) is preview-only; the actual equip path is `RVA 0x22F2070` (see wardrobe notes).
- **Skill UI:** skill cards are identified by slot image ids (e.g. slot 217 → image 3779141/3779052, slot 161 → 3779142; Wasp audit). Packaged card text and icons were built and validated structurally; on-screen confirmation is still OPEN (one text+icons build reached rotating loading tips and exited with code 5).
- `character_studio` and `character_workshop` include preview engines for UI/HUD pieces; the screenshot set lives in `screenshots/`.

# Part IV — Characters

## 28. The character chain from roster to animation

The playable-hero data path, end to end (**FACT** unless noted):

```
Roster table 7:1133877 (sub 25)          one 0x248-byte record per hero
  +0x170 → variant entry (0xB8 bytes)    selected outfit/variant
    +0x08 → u16 zone id
      ids\zonelist.ids → <zone>.drm
        type-14 ZoneSection (id = zone)
          → hero hub DTP (7:<hub>, sub 114)
               component map: key(hash) → sub-109 DTP
                 ├─ meleemove     → 7:109 move table (0x428-byte records)
                 ├─ animated      → layer slots {graph, bank_id}
                 ├─ statecontrol  → definitions/states/selectors
                 ├─ movesetprofile→ combo groups and profiles
                 ├─ character / characterclass / player / controller
                 ├─ powermeter    → meter entries + char name
                 ├─ physical, attachment, drawable, ragdoll, …
                 ├─ fxeventhandler, fxtarget, sound, soundskeletal, …
                 └─ inventory, skills, …

Move selection (one move):
  input binding (generalbank 7:1127155) → logical action
    → statecontrol selector (e.g. 31 ActionRequested)
      → state graph 7:106 transition conditions
        → MoveStarted: MeleeMove record index (0x428)
          → timeline opcode 4/5/0x16 etc. → Fragment node (type hash 0x503A1A1A)
            → animated layer slot → bank 7:<id> entry
              → AnimLib 7:15:60 entry → clip id
                → type-2 clip (7:?? via type 2 section) → sampled pose
```

Parallel paths:

- **Damage:** MeleeMove `+0x3C` → `7:80` DamageInfo; consumed by `FUN_141a95730` and the timeline executor.
- **FX:** MeleeMove `+0x24` FX key → `fxeventhandler` event/handler tables → FX particle `7:32` via ActionGraph `7:40` and zone `fx_*` objects. `7:19` event lists also trigger FX, sound, and camera.
- **Weapons/projectiles:** timeline opcode 1 spawns a projectile; the weapon is chosen by socket selector from the hero's attachment data; the spawned object carries physical/projectile/projectileresponse components (§41).
- **Meter/heroics:** `powermeter` rows, statecontrol definitions, and the runtime host (for mods: the bridge/plugin) drive energy, heroics, and forms (§43).

## 29. The playable-character roster (`7:1133877`, subtype 25)

**FACT** (executable and shipped-data evidence).

- Location: DTP `7:1133877` (subtype 25) in `pcx64-w\globalplayablecharacterdata.drm` (primary section: Object 62, sub 30). The container is about 3.4 MB; the port measured 1,754,608 B for the PC body and 3,435,256 B for PS4 — confirm with the parser.
- Body `+0x00` is a c0 pointer to the main struct: u32 flags, then `{ptr, u64 count}` arrays at `+0x08` (**roster, 13**), `+0x18` (1), `+0x28` (603), `+0x38` (8 skill categories), `+0x48` (31), `+0x58` (3).
- At runtime the executable keeps the main struct in **`DAT_144d96e18`**: `+0x08` record pointer, `+0x10` **u8 count**, stride **0x248**. Getters: `FUN_141ec6410` index→id, `FUN_141ec6450` id→index, `FUN_141ec64a0` id→record, `FUN_141ec6500` key4→record, `FUN_141e78ff0` default traits. 117 functions read it or its getters.
- **Vanilla PC has 13 records of 0x248 bytes each**: 12 heroes plus Hulkbuster at index 6. `AV1_SpiderMan` is already record 10 in vanilla archive 11; the executable's licence table simply has no Spider-Man licence. Row 0's body starts at `+0x18` (the rows are not each 16-byte aligned; the row array's `REC + 8` tail block is 16-aligned — important when appending rows).

### 29.1 Record fields (0x248 bytes, relative to the record start)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Character enum (values in use: 0, 1, 2, 3, 4, 6, 7, 11, 13, 15, 16, 17, 18) |
| +0x04 | u32 | Key4; lookup key (`FUN_141ec6500`) |
| +0x08 | u32 | **Hero id** (opaque 32-bit, not a hash of the name; lookup key of `FUN_141ec64a0/6450`) |
| +0x10 | ptr | Name string (`AV1_Hulk` …) |
| +0x18 | u16 | Hero name string SID (UI: `FUN_141f76580` resolves it for `SetHeroName`) |
| +0x40 / +0x48 | ptr / ptr | Inline card-art string object / its text pointer (`null` = no async card art) |
| +0xD8 | ptr | Card secondary text string (`FUN_141f76520` → `SetHeroCardData`) |
| +0x108 | u8 | Requires licence (`FUN_141dae330`) |
| +0x10C | u32 | Licence id = `prefixed_id("dlc", "DLC_Hero_<Name>")`; gates entitlement |
| +0x11C | u8 | Availability gate; must be nonzero (`FUN_141fb8de0`) |
| +0x120 / +0x124 | — | Story gate pair 1 (`FUN_141ad1e90`) |
| +0x128 / +0x12C | — | Story gate pair 2 |
| +0x130 | u8 | `1` only for vanilla Spider-Man (HYPOTHESIS: restricted/hidden; no reader found yet) |
| +0x131 | u8 | Selectable flag; `0` only for Spider-Man and Hulkbuster; read by `FUN_141d937b0` with `+0x134` |
| +0x134 | u32 | Session value compared by `FUN_141d937b0` |
| +0x170 / +0x178 | ptr / count | Variant entries, **0xB8 bytes** each; entry `+0x08` is a u16 zone id |
| +0x188 / +0x190 | ptr / count | Unlock groups: 0x18-byte entries `{u32, ptr, u32 n}` → n × 0x30 conditions; type 6 carries a licence id at condition `+0x10` (Spider-Man has two) |
| +0x1E0 / +0x1E8 | ptr / count | Default traits (0x30 bytes each, u8 count; `FUN_141e78ff0`) |
| +0x1F0 / +0x1F8 | ptr / count | 0x118-byte entries (`FUN_141e78ff0`) |
| +0x48, +0x70, +0x90, +0xB8, +0xD8, +0xE0, +0xE8, +0xF8 | ptrs | UI texture/string pointers (e.g. `scaleform\sharedtextures\Characters\Iron_Man`, `Character_IronMan`); / |

The **ownership mask** is not a record field: `FUN_141dae330` builds a **u64 bitmask indexed by record index** (owner `+0x340`), so at most 64 heroes can be distinguished by the HERO ROSTER screen. Licence ids use a case-insensitive Murmur3-x64-128-style hash with seed `len^8` over `"dlc"`, `":"`, and the licence name. Licence names come from `.nfo` `license` lines and must appear in the executable table at `PTR_s_bigfile_000_142ae6ff0` for an archive name-prefix match.

### 29.2 Vanilla roster (archive 11) and the Spider-Man port delta (the data census)

| Index | Hero | Enum | Hero id | Requires licence / licence | +0x130 / +0x131 |
|---:|---|---:|---|---|---|
| 0 | AV1_Hulk | 2 | `0x0D262394` | no | 0 / 1 |
| 1 | AV1_Widow | 3 | `0x30704805` | no | 0 / 1 |
| 2 | AV1_Ironman | 0 | `0x9EE0AD90` | no | 0 / 1 |
| 3 | AV1_CaptainAmerica | 1 | `0x0FE58BCE` | no | 0 / 1 |
| 4 | AV1_Thor | 7 | `0x3167DC0E` | no | 0 / 1 |
| 5 | AV1_Kamala_Khan | 4 | `0xC6EC1541` | no | 0 / 1 |
| 6 | AV1_Hulkbuster | 13 | `0xB1BF6ADD` | no | 0 / 0 |
| 7 | AV1_KateBishop | 6 | `0x2DA4FF48` | yes / `DLC_Hero_KateBishop` | 0 / 1 |
| 8 | AV1_Hawkeye | 15 | `0x7A088835` | yes / `DLC_Hero_Hawkeye` | 0 / 1 |
| 9 | AV1_Black_Panther | 11 | `0x6398030A` | yes / `DLC_Hero_BlackPanther` | 0 / 1 |
| 10 | AV1_SpiderMan | 17 | `0xB6525ABD` | yes / `DLC_Hero_SpiderMan` | 1 / 0 |
| 11 | AV1_Jane_Foster | 18 | `0xE043F72F` | yes / `DLC_Hero_JaneFoster` | 0 / 1 |
| 12 | AV1_WinterSoldier | 16 | `0x2242DC4F` | yes / `DLC_Hero_WinterSoldier` | 0 / 1 |

- **Spider-Man port = 14 bytes (byte diff of DTP 1133877, update2 archive 11 vs archive 20):** record 10 `+0x10C` `DLC_Hero_SpiderMan` → `DLC_Hero_KateBishop`; `+0x130/+0x131` `01 00` → `00 01`; and two licence-type unlock conditions under record 10 `+0x188` get the same licence swap. Relocations and everything else in the DRM are identical.
- **Do not edit licences, ownership, or online services during research.** Offline play is where port unlocks were tested.
- **Wasp (custom):** hero id `1599128512` (`0x5F50C3C0`), hero number `0x08`, object 21984, package 44/54; the active installed roster has 14 records (index 13 = `Wasp`, key4 `0x801908e3`, `+0x108 = 0`, `+0x11C = 1`).
- **Hero numbers (`+0x00`):** the SDK guide (SDK guide) notes only five non-vanilla numbers `≤ 0x12`: **0x05, 0x08, 0x09, 0x0A, 0x0C**; **0x0E hung the game**. All five are held by mods today (Wasp 0x08, Scarlet Witch 0x05, …). /format notes list the same values in decimal (5, 8, 9, 10, 12, 14; 14 = 0x0E hangs). `hero_number` is a `uint8_t`. `new-hero` stops and names current holders when no number is free.
- **Identity in saves:** `hero_id` is derived from `hero_id_seed` in the SDK and is what the save stores; changing the seed orphans the save's selected hero.
- **Merged-rosters rule:** in a multi-character build, only the highest-numbered package member publishes the combined hero, gear, perk, outfit, catalog and zone tables. Each member ships its own assets. Build the whole set together; do not mix members from different sets or remove one in isolation. The old `merge-roster` command only plans assignments.

### 29.3 How the HERO ROSTER screen decides who appears

- The main-menu hero roster is `Menu_CharacterSelect` in `global_menus` GFx resource **2639468** (root `menu_characterselect`); C++ state `UiMenuStateCharacterSelect`, state id **0x20** (enter `FUN_1421dcd70`, update `FUN_14220e0e0`, populate `FUN_14221a860`). It is not the Social "Roster" page.
- Populate loops the roster table (`DAT_144d96e18`, u8 count at `+0x10`, records at `+0x08`, stride `0x248`) and includes a row if **availability bit `roster_index` in the profile's u64 mask (`FUN_141d91ed0` → `+0x340`) is set** OR the fallback `FUN_14211ab50` returns true (only when `+0x108 != 0` and the profile's default/selected hero id equals `row+0x08`).
- Availability mask build (`FUN_141dae330` → `FUN_141fb8de0`): `+0x11C != 0`; story gates `+0x120/+0x124` and `+0x128/+0x12C`; special gate fields `+0x130`, `+0x131`, `+0x134` against session state; `row+0x04` key4 must be in the session's allowed-hero list (when that list exists); and if `+0x108 != 0`, the licence must be owned. Fail = the hero is omitted entirely, not shown locked.
- UI reads: name SID at `+0x18`; card text at `+0xD8`; list card art from the inline string at `+0x40/+0x48` (`null` = no async card art and immediate enable). GFx `AddHero` places 3 cards per row and has no fixed hero count: **no GFx edit is needed to add heroes**. The mask allows at most 64 indexed heroes.
- Custom-hero checklist: append a valid 0x248 row (unique hero id, key4, hero number; total indexed ≤ 64); make availability pass (`+0x11C = 1`; no licence or an owned one; copy story gates from a hero that passes in the intended state; key4 allowed by the session list); provide entity bootstrap data (`+0x1E0` default traits, `+0x170` variants, appearance/outfits, stats/skill data); set `+0x18` name SID and Wasp-safe `+0xD8`/UI pointers; give variants the new hero's own names/fallbacks. Refresh happens on session/roster events; the list rebuilds on enter or when empty.

## 30. Variants, zones, hubs, and components

**FACT** (executable and shipped-data evidence).

1. The roster record's variant array starts at `+0x170`. Each variant entry is **0xB8 bytes**; `+0x08` is a **u16 zone id**.
2. Zone id → `ids\zonelist.ids` lists zone DRM names. Open the zone DRM and find the **type-14 ZoneSection** whose section id equals the zone id.
3. The zone contains a reference to the hero hub: a DTP **subtype 114** (`7:<hub>`).
4. The hub's component map starts at `+0x28` (array pointer/count) and `+0x30`: entries `{u64 key, ptr → component DTP}`. The key is `h64(component_name) & 0xffffffff` (32-bit hash). Each component is its own DTP (normally sub 109, some special subtypes).
5. Every stock hero (and Spider-Man, and Hulkbuster) has 51–54 hub components; the 12 core heroes share **51 components**. Hulk 54, Widow 52, Kamala 52, Kate 52 (extra objects/layers); the rest 51. 46 of 52 key hashes were named as of.

### 30.1 Hub and component ids per hero

From the data census (vanilla_update2 plus the Spider-Man port). Columns: hero, DRM stem, zone, hub, meleemove, animated, statecontrol, movesetprofile, powermeter, character, component count.

| Hero | DRM | Zone | Hub | MeleeMove | Animated | Statecontrol | MovesetProfile | PowerMeter | Character | Comps |
|---|---|---|---|---|---|---|---|---|---|---|
| AV1_Hulk | hulk | 2277 | 1184399 | 250398 | 250308 | 250645 | 250622 | 250631 | 250321 | 54 |
| AV1_Widow | black_widow | 2279 | 1161503 | 248579 | 248403 | 248749 | 248694 | 248709 | 248421 | 52 |
| AV1_Ironman | ironman | 2278 | 1185092 | 250749 | 250706 | 250826 | 250804 | 250811 | 250721 | 51 |
| AV1_CaptainAmerica | captain_america | 2281 | 1173567 | 249590 | 249539 | 249675 | 249655 | 249662 | 249552 | 51 |
| AV1_Thor | thor | 2280 | 1172573 | 249333 | 249290 | 249444 | 249420 | 249427 | 249306 | 51 |
| AV1_Kamala_Khan | kamala_khan | 2276 | 1175483 | 249867 | 249828 | 249991 | 249970 | 249977 | 249842 | 52 |
| AV1_Hulkbuster | hulkbuster | 821 | 2643341 | 1957864 | 1957829 | 1957904 | 1957884 | 1957891 | 1957843 | 51 |
| AV1_KateBishop | kate_bishop | 2992 | 2719495 | 2334655 | 2334623 | 2334706 | 2334686 | 2334693 | 2334633 | 52 |
| AV1_Hawkeye | hawkeye | 5781 | 2720140 | 2334999 | 2334971 | 2335043 | 2335023 | 2335030 | 2334979 | 51 |
| AV1_Black_Panther | black_panther | 5782 | 2717720 | 2334025 | 2333994 | 2334063 | 2334043 | 2334050 | 2334003 | 51 |
| AV1_SpiderMan | spiderman | 17204 | 4070160 | 4070106 | 4070079 | 4070126 | 4070107 | 4070113 | 4070086 | 51 |
| AV1_Jane_Foster | jane_foster | 21714 | 3895981 | 3895801 | 3895765 | 3895822 | 3895803 | 3895809 | 3895779 | 51 |
| AV1_WinterSoldier | winter_soldier | 9005 | 2720252 | 2334741 | 2334713 | 2334762 | 2334742 | 2334749 | 2334721 | 51 |

Note: Spider-Man's archive is the port (`bigfile._mod.ps4_spiderman`, package 20); his hub/sections live in `spiderman.drm`. Vanilla has 13 roster records (12 heroes + Hulkbuster at index 6); the active Wasp install has 14 records (index 13 = Wasp).

## 31. Component catalogue and layouts

**FACT (partial)** (executable and shipped-data evidence, with items still open).

The hub is the hero's component registry. Each named key maps to a component DTP. Confirmed named keys and their roles:

| Component key | Data | Role |
|---|---|---|
| `meleemove` | `7:109` | Move table (0x428-byte records, timelines, damage refs) |
| `animated` | sub 109 | Animation layer slots {state graph, bank id}; see §39 |
| `statecontrol` | sub 109 | Definitions, states, selectors, transition rows, runtime cache (§33) |
| `movesetprofile` | sub 109 | Combo profiles/groups (§38) |
| `powermeter` | sub 109 | Meter entries and hero name strings (§43.2) |
| `character` | sub 109 | Character identity/base data |
| `characterclass` | sub 109 | Class/archetype data |
| `characterbase` | sub 109 | Base character data |
| `player` | sub 109 | Player controller binding data |
| `controller` | sub 109 | Controller/input behavior |
| `drawable` | sub 109 | Renderable binding (model refs) |
| `attachment` | sub 109 | Attachment/weapon socket data (§41) |
| `physical` | sub 109 | Physics/mass-like properties (§43.3) |
| `damage` | sub 109 | Damage-related data |
| `fxeventhandler` | sub 109, key `0xbac5a9aa` | FX event table / handlers / triggers / conditions (§42) |
| `fxtarget` | sub 109, key `0xd405b931` | FX target data |
| `inventory` | sub 109 | Inventory data |
| `sound` | sub 109 | Sound component (0x18-byte entries) |
| `soundskeletal` | sub 109 | Bone-attached sound |
| `projectile` | sub 109, key `0x190d65dd` | Projectile component (type 1 normal, 3 beam, `+0x4C` FX id) |
| `projectileresponse` | sub 109 | Projectile hit/response rules (§41) |
| `ragdoll` | sub 109 | Ragdoll binding (lead only) |

**All 46 named component keys in the hero reader (`COMPONENT_NAMES`):** `spatialawareness, soundskeletal, materialswap, squadcontroller, projectileresponse, drawablemodifiers, characterbase, controller, character, interactable, dynamictuning, attachment, markupdetection, animated, concealment, animtarget, sensible, objectnetdata, inventory, ragdoll, powermeter, survivalinstinct, capabilities, interact, bonesprings, statecontrol, health, characterclass, dynamicbones, physical, p2pcommunication, proxy, drawable, scoreattack, radar, meleemove, fxtarget, movesetprofile, sound, forcefield, spawn, player, repulsor, fxeventhandler, targetindicator, damage`. The `repulsor` component is present in all 12 vanilla hero cores (Kate, Hulk, Widow included); `weapon` and `seize` are in none (verified-format notes). The 51 components common to all 12 cores are engine scaffolding (`strip_core` keeps them unless `core.force_strip` names them); Kate's only non-universal component is `dynamicbones`. Old unnamed-key leads (R2): `5d8eab4c`, `dae0765f` (now `buff` per the data census), `85f20169`, `6a8eda39`, `a254906e`, `672feed8`, Hulk-specific `f4b9876c`, `0cab14f1` — resolve any remaining keys with the data census and reader functions.

Layout notes:

- The hub map (subtype 114, §30) has `{u64 key, u64 data_ref}` entries. The data pointer is an external `(7, id)` reference resolved at load.
- Component payloads are DTP sub-109 tables. Their internals differ per component: some are fixed structs, some are arrays of rows with relocation pointers and string pointers, some are keyed sub-tables. Always start from the component's reader in the executable (the earlier analysis component ledgers list first readers and access patterns).
- **String pointers inside components are real data.** Example: `powermeter` rows 11/12/13 `+0xB8` and row 25 `+0x98` hold `"Ironman"`; `ReadHeroCharName` reads that string. Cloning a component without patching those pointers leaves the wrong hero name (see §43.2).
- Component-key hash (`0x038630d1` = `powermeter` for the Wasp core) is used by `CoreEditor` to locate and repoint a component's external `(type, id)` reference without touching other data.
- The 51 stock components are the safe minimum set for a new hero: a new hub can clone all 51 and swap only the gameplay-specific DTPs (moves, graphs, banks, statecontrol, movset, powermeter, unique FX/audio).

## 32. Input, bindings, and action IDs

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- **Binding data:** `generalbank` DTP `7:1127155` (subtype 15) holds **6 binding schemes**. Scheme entries are **0x48 bytes**. Each scheme maps physical sources (keyboard keys, mouse, controller buttons/axes) to **logical action IDs** in **0xF0-byte action rows**.
- At runtime, action rows are copied to `PlayerController + 0x40`. Logical actions have polarity, context, event age, and held/press/release/repeat semantics.
- **Virtual action buffers:** writers at `FUN_1413cfcb0` and `FUN_1413cfe70` write the virtual `+0x18` buffer; consumers read `+0x20`. Synchronisation, suppression, consumption, and reset are evaluated per tick. `FUN_14167610` handles remaps, `FUN_14139bb50` arbitration, `FUN_1413a76a0` provider choice (active provider resolution), `FUN_141e0a870` filtering.
- **Physical→logical table (D1) is still OPEN in full.** Evidence so far: 119 distinct action arguments appear in; Iron Man definition 0 transition 1519 uses inverted action 198; actions **194 = press edge, 195 = held, 196 = threshold**, and **87 = Dodge** (from the AvLine reload test) are confirmed. Action 198 is not yet named as a physical button.
- **Action start flow** (runtime, AvLine): the move-start hook sits on the engine's move-start call; the host observes `Light`, `Dodge`, held thresholds, etc. `PlayerController` also owns the active-selector index (e.g. selector `0x1A99EB0`) and the hit registry (`0x1DD4F90`).
- **Blocking and movement:** a block move roots the hero in place and locks facing, so an external movement push cannot steer while blocking; movement multipliers only work when the game itself supplies movement.
- **Input from mods:** the AvLine bridge can read local-player identity and input edges, then remap move indices for the local hero only (`remap_move_for`); it does not inject raw buttons.

## 33. Statecontrol: definitions, states, selectors, and conditions

**FACT (partial)** (executable and shipped-data evidence, with items still open).

Statecontrol is the hero's high-level state/transition machine. It sits above the animation state graphs: it decides which move/selector/graph the hero should run, then commands the state graph and animation layers.

### 33.1 Layout

- Component size for a stock hero: about **1.27 MB**.
- **5 definitions** (`0x80` each) in the component. Definition 0 is the main/ground definition; other definitions cover air, special modes, etc.
- States: **0x48-byte** records starting at `definition + 0x38`.
- Transition/selection rows: **0x38 bytes**.
- Descriptors: **0x18 bytes**.
- Property rows: **0x28 bytes**.
- Runtime slots: **0x20 bytes**.
- Factory tables dispatch by a `kind` byte (0–5 for definition behavior). The selector tables live per definition.

### 33.2 Selectors and transitions

- **Selector 31 = ActionRequested.** It exists in definition 1 but **not** in definition 0 (a real source of bugs when testing transitions against the wrong definition; supersedes on this point).
- A definition's state rows evaluate condition groups and call action/selection requests. `FUN_142004450`, `FUN_141ffe5c0`, `FUN_141ffe490`, `FUN_141ffe340`, `FUN_142001080`, `FUN_141fff630` form the transition evaluation loop (D2).
- Condition factories: `FUN_1420014b0`, `FUN_142000dd0`, `FUN_1420047f0` (definition-specific overrides exist).
- Cache invalidation and target selection are not yet fully mapped: **584 rows remain unlinked among 4,815 candidate transitions** (D2 OPEN).
- **Condition type 0x1C:** compares a state-graph variable (`DAT_144d97b00`) against `condition + 0x10` (the hash/key): `FUN_14121cec0(ag, DAT_144d97b00) == *(int*)(cond + 0x10)` (FACT; `FUN_141899080` / `FUN_14209b560`). Other documented condition types: `0x02, 0x03, 0x04, 0x1C, 0x26`.
- **Condition 0x26** is a kit/weapon state check used in parent graph transitions (Iron Man parent machine `0xe0c8`: transitions 0→1 light ground, 0→2 heavy gate on 0x26, not 0x1C).

### 33.3 Related data

- The `player`, `controller`, `movesetprofile`, `characterclass`, and hub ActionGraph listeners also take part in state selection (D3).
- Live runtime uses `statecontrol` runtime slots (`0x20` bytes each) and a cached active selector index; AvLine reads these to confirm the active selector after a move starts.

## 34. State graphs (`7:106`)

**FACT** (executable and shipped-data evidence).

A state graph is a DTP subtype 106. It holds **machines** with states, transitions, condition groups, node graphs, and nodes (including animation Fragment nodes). One graph is only a template until a context (root instance) instantiates it.

### 34.1 Structures (verified-format notes)

| Object | Size | Key fields |
|---|---|---|
| Root | — | `+0x00` u32 own AnimLib bank id (slot 5; e.g. 1449601 → 250708, 1934549 → 1934550, 1446451 → 249293); `+0x08` machine pointer (direct in 15/34 Iron Man graphs; otherwise a non-machine block) |
| Machine record | 0x20 | `+0x00` states ptr, `+0x08` transitions ptr, `+0x10` u8 state count, `+0x11` u8 transition count, `+0x18` u32 (meaning unknown — **not** simply initial state; HYPOTHESIS) |
| State | 0x88 | `+0x08` name string, `+0x10` node graph (local ptr or slot-1 external into the pool graph), `+0x18/+0x68/+0x70` condition-group pointers (all present or all absent), `+0x2A` = 0x1D, `+0x60` kind, `+0x80` hash |
| Transition | 0x70 | `+0x00` f32, `+0x04` 20-byte ramp, `+0x18` f32, `+0x1C` u32 (`0x01000001` common), `+0x20` 0 or hash (not a duration), `+0x60` src (u8), `+0x61` dst (u8), `+0x62` group count, `+0x64` u16 (5 common), `+0x66` slot-6 u16 fixup (value 0 common), `+0x6C` u32 (4 common; bit 3 = separate path) |
| Condition group | 0x10 | `+0x00` conditions ptr, `+0x08` count, `+0x09` active byte |
| Condition | 0x30 | `+0x00` argument, `+0x10` hash/key, `+0x28` type, `+0x29` kind |
| Node graph header | 4 u8 + ptrs | node count, edge count, unknown, byte 3 (1); `+0x08` nodes ptr, `+0x10` edges ptr |
| Node | 0x30 | `+0x08` kind, `+0x10` type hash, `+0x20` props ptr, `+0x28` hex-hash name string |
| Edge | 10 bytes | `+0x00` slot-6 u16 fixup; +4..+9 flags/indices |
| Fragment props | 56 bytes | `+0x00` u16 bank slot (`0xFFFF` = none), `+0x10` loop mode, `+0x11` random phase, `+0x12` root alignment, `+0x14` f32 speed, `+0x30` tri-state, `+0x34` sync id |

**Machine:** `FUN_141225000` reads states/transitions/counts and builds the machine. **State kind** is byte `+0x60` applied to state `+0x10`: 0 = node graph (`FUN_141223E20`), 1 = nested machine (`FUN_141225000`), 2 = transient node (`FUN_141225BE0`, `AnimTransientStateNode`), other = empty. Transitions are kept when `+0x1F` is nonzero and source/dest are not `0xFF`. **Graphs (`FUN_141223E20`):** header 4 u8 (node count, connection count, unknown, byte 3); node kind byte `+0x08`: 0/3 = leaf (`FUN_141224DC0`), 1 = nested graph, 2 = nested machine, 4 = slot mark. A leaf's type is the u32 at `+0x10`; the factory registry is keyed by `prefixed_id(prefix, name)` (`FUN_141237F80`; 66 names extracted). **Fragment = `prefixed_id("", "Fragment")` = `0x503A1A1A`** (`FUN_1411ECB30`). Most common leaf types: Fragment 56,111; ScalarCurve 15,115; DampenScalar 12,631; ScalarGenerator 11,907; Blend 10,627.

### 34.2 Context and bank selection (§2)

- `FUN_141216F90(instance, object, variant, kind, …)` fills the root instance from the object's `animated` component. **Kind 0** picks the root: variant ≥2 and `+0xD0` set → root at `+0xD0`; variant 1 and `+0xC8` set → root at `+0xC8`; else data `+0x30[0]`. **Kind 1** (hosted) uses entry `+0x40[variant]`; `FUN_141232550` pre-creates every hosted root whose `+0xC` preload byte is set. **Kind 2** is the model-viewer swap path.
- **Root entry (0x10):** `+0x00` optional c2 pointer to the subtype-106 root, `+0x08` u32 bank override, `+0x0C` preload byte, `+0x0D` byte. **Effective bank = entry `+0x08` if nonzero, else `*(u32*)root`** (root `+0x00`). The instance is passed as **context** into `FUN_141225000(…, ctx = instance, "*ROOT*" / "*HOSTEDROOT*", machine)` and propagates unchanged through nested graphs and machines.
- **The Fragment node does not name a bank.** `FUN_1411ECB30` builds `AnimFragmentNode` with `FUN_1411F0140(node, ctx, props = *(node+0x20))`; `FUN_1412173D0` stores the context at node `+0x10`. The bank is `*(u32*)ctx`. If the slot is `0xFFFF` there is no clip; otherwise `FUN_14122DAA0(bank, slot)` returns clip pointer `DAT_1432B58F0[row+4]` when `slot < count`, `row+0 != 0`, and `row+4 < 150000`; `row+8` and `row+0x18` are kept at node `+0x50/+0x58`.
- **This corrects earlier claims:** a graph DTP has no bank field; the bank comes from the root context (override first). `animated` layer slots therefore carry `{root/graph ref, bank override}`.

### 34.3 Bank lookup, one-shot rule, and failures

- `FUN_14122DAA0(bank, slot)` → `FUN_14122CC80`: look up the bank in `DAT_14321DF90`; `count = *(u32*)(bank+0x10)`; rows at `*(ptr*)(bank+0x18)`, stride **0x20**; return `DAT_1432B58F0[row+4]`.
- **Bank-init one-shot:** AnimLibSection load (`FUN_1415B0D30` → `FUN_1412F7560`) sets each row `+0x04` to the clip id only if `DAT_1433E0B60[clip] != 0` when the bank loads; otherwise `0xFFFFFFFF`. Clips must be in the same manifest and loaded before the bank. (This is what A-posed early Wasp states; see §47.6 Test 2J.)
- **Corpus (the data census):** 13 heroes, 29–33 root contexts each (roots + hosted); 56,111 fragment visits: 8,974 have slot `0xFFFF`; 47,130 resolve to a nonempty bank row; **7 exceptions**: Black Widow / Kate hosted root 29 slots 1873, 1880–1883 (Widow) and 1882, 1890 (Kate) are out of range for override bank 248411 (1,873 rows) though their own banks (248404: 1,884 rows; 2334624: 1,891 rows) would hold them; Spider-Man (port) hosted 17 and 21 have 19 clip ids with no type-2 section in the DRM or include lists. Iron Man and the others have none.
- **Bank-relative shared slots:** graph DTPs 1446405 and 1936593 are byte-identical copies in every hero DRM checked (Iron Man, Widow, Kate, Hulk, Thor, Spider-Man). The same shared fragment slot 52 maps to different clips per hero bank: Hulk 56175, Widow 54617, Iron Man 56752, Cap 56038, Thor 55508, Kamala 54617, Hulkbuster 58597, Kate 54617, Hawkeye 55508, Black Panther 68000, Spider-Man 81355, Jane Foster 54617, Winter Soldier 58911.
- **Example Iron Man trace:** animated 250706, root entry 0 → root DTP 1448038 (sub 106, own bank = override = 250707, 2,357 rows) → machine → state 0 (kind 0) → node graph `root0/s0/n0/s0/s13/n0` → Fragment (props in DTP 1446405) slot 436 → row clip 55673 (type-2 in Iron Man DRM).

### 34.4 Condition types, edges, and symbols

- Condition `+0x28` type: **0x02** f32 (+0x00) + compare code (+0x04); **0x03** symbol fixup (+0x00) + f32 (+0x04) + compare code (+0x08); **0x04** only a symbol fixup at +0x00 (3,548/3,548; kind 3/2); **0x1C** key at +0x10 (+0x00 nonzero in 70 cases); **0x26** slot at +0x00 and hash at +0x10 (452 distinct goal hashes, 8,628 uses; none matches `str_hash32` of preset names or 28,136 searched strings — copy from vanilla data).
- **Edges:** every edge carries a slot-6 u16 fixup at edge+0 (25,319/25,319) resolving to an `ids\symbol.ids` pin name: 579 = `out` (13,332 edges), 1020 = `alwaysoff`, 986 = `alwayson`, then others (782, 927, 112, …). When cloning a graph, keep these fixups.
- **Builder vs vanilla:** the SDK `StateGraphBuilder` now matches the leaf shape (`01 01 00 01`, one edge `0f d0 0f d0 00 00 00 00 00 ff`); older builder gaps (root/machine size, edge fixup, state pointers, transition ramp/fixups) are listed in verified-format notes and WO-03. Working graphs should clone vanilla graphs.
- **Live proof:** tests 2G–2J (see §47.6) proved a new state `st[38]` and bank entry `1060` execute: Test 2J points a transition to state 38 and plays Widow kick `15513` (PASS).

## 35. MeleeMove tables (`7:109`)

**FACT** (executable and shipped-data evidence).

A per-hero DTP (`7:109`) holding 0x428-byte move records, events, and condition/selection arrays. Records are cloned and patched; never authored from scratch.

### 35.1 Table header (verified-format notes; Iron Man `7:250749`, 1,511,820 bytes)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | `0x74` (Kate `0x77`) |
| +0x0C..+0x1B | u32[4] | Four hashes identical in all 9 checked tables: `d927f15b f3e576a6 b67ad568 6f727aa7` |
| +0x20 | u32 | 1 |
| +0x28 | ptr | Into the trailing area |
| +0x30 / +0x34 | u32 | 1 / `0x3C` |
| +0x3C | u32 | `0xbbdd8a43` |
| +0x40 / +0x44 / +0x48 | u32 / f32 / f32 | `0x1E` / −15.0 / 10.0 |
| +0x50 | u32 | `0x01b03154` |
| +0x58 / +0x5C | u32 | Per-hero pair (HYPOTHESIS: ARGB UI colours) |
| +0x60 | ptr | `0x20`-byte selection lists `{u8 flag, ptr members, u32 n}` (`FUN_141a99eb0` → `FUN_142077e00`; empty for Black Widow) |
| **+0x70** | ptr | **Record array** |
| **+0x78** | u32 | **Record count** (Iron Man 635, Kate 599, Hulk 652, …) |
| +0x7C | u32 | 0 in all 9 vanilla tables (`MoveTableBuilder` writes a non-group count here; nothing in vanilla uses it) |
| +0x80 | ptr | Small block before the record array |
| +0x88 | u32 | 1 (Hulk 2) |
| +0x90 / +0x98 | ptr / u32 | `{int switch, int on, int off}` table, count 4 in every hero (`FUN_141e7d3a0` "MeleeMoveSwitchCombo") |

The table has **no slot-1/2/3/4 relocations**; Iron Man's relocations: slot 0 ×31,788, slot 5 ×489, slot 6 ×2,656. `MoveTable.check` requires: no slot 1/3/4 relocs; pointer at +0x70 and count at +0x78; every record has a unique +0x180 name; slot-0 targets inside the body; member lists resolve to record starts. Passing `check` does **not** prove the engine accepts a table (it ignores 34 pointers, slot-6 fixups, and value fields).

### 35.2 Record layout (0x428 bytes,,,, verified-format notes)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | **Event count**; groups have 0 |
| +0x08 | ptr | **Event array pointer** (`0x68`-byte events, §36) |
| +0x10 | ptr | **Parent record** (template `_…_timers_` or another move; never a group; 225/635 Iron Man records) |
| +0x1C, +0x80, +0x12C, +0x12E | u16 (c6) | `0xA2, 0xA3, 0x6F, 0x75` in every record of every hero (HYPOTHESIS: type-table indices) |
| +0x24 | u32 | FX key for the move; looked up in `fxeventhandler` |
| +0x3C | u32 (c5) | **DamageInfo id** (sub 80, same DRM; only slot-5 id in the record; every damaging move has its own) |
| +0x60 | array | Operations, stride **0x50**: `+0x00..0x1F` gate, `+0x20` type, `+0x28` payload, `+0x48` handle |
| +0x148 / +0x150 / +0x158 | list | Member list `{u8 flag, ptr records, u32 n}` (groups/templates; groups nest) |
| +0x168 | u32 | **Condition-0x1C / animation key** (non-zero in 377/635 Iron Man records, 257 distinct; 0 in every group; matches `str_hash32(name)` in 0/635. HYPOTHESIS for its derivation: give a new move a fresh u32 shared with its 0x1C conditions, colliding with no pool-graph value) |
| +0x180 | ptr | **Unique move name**: `@…` = group, `_…` = template, else move; record 0 = `@null` |
| +0x1C0 | array | Conditions, stride **0x38**, 42 in 42 records (41 enabled): `+0` enabled, `+4` meter id, `+8` type 0–4, `+0xC` fraction, `+0x10` count, `+0x14` scale, `+0x19` skip, `+0x1C` key, `+0x20` feedback, `+0x28/+0x30` trait gate. Types: 0 bit flag; 1 external check; 2≥fraction; 3≥count; 4≥value×scale. RULES: 0x1C-type conditions can be shared between moves — clone before editing |
| +0x23C | u8 | Follow-up mode: 0 = requires previous match, 1 = forbids it, other = no effect |
| +0x240 | flag | With a target present and nonempty +0x258 list, move fails |
| +0x248 / +0x250 | u32[] / count | **Previous-move list** (record indices or group records; `FUN_141a9ba50` expands groups) |
| +0x258 | array | Contents unread (14 records set +0x240) |
| +0x318 / +0x320 | u32[] / count | **Excluded states**: move fails if melee component state (+0x16C or +0x120) is in this list |
| +0x324 | u32 | Follow-up window (frames): if nonzero and elapsed time exceeds it, the previous list counts as not matched |
| +0x3DC / +0x3DD / +0x3DE | bytes | `is_group` (1 in 164/165 groups, also 201/635 non-groups), first-match, round-robin/cursor |
| +0x418 | ptr | Group gate record (42/635 Iron Man); +0x420 (4/635) |
| +0xE8 / +0xF0 | arrays | Variants, 0xB0 bytes each (first passing entry chosen at move start; stored at component +0x172); +0x338/+0x340 per-hit ids |
| +0x28C..+0x2AE etc. | — | Target selection, distance lists, trait lists, statecontrol queries, navmesh tests (see §2–§7) |

- **Relocation pattern (same in all 9 checked tables):** 35 slot-0 pointers present in every record: `+0x08, +0x60, +0xA0, +0xB8, +0xC8, +0xE8, +0x108, +0x140, +0x150, +0x180, +0x188, +0x1B0, +0x1C0, +0x1D0, +0x1E0, +0x1F0, +0x200, +0x210, +0x220, +0x230, +0x248, +0x258, +0x268, +0x278, +0x2B0, +0x2C0, +0x2D8, +0x300, +0x318, +0x338, +0x360, +0x370, +0x380, +0x3A0, +0x3B0`. Always also +0x10 (parent, sometimes), +0x418/+0x420 sometimes. A scratch record would dereference null; clone vanilla.
- **`+0x60` operations:** types: 4 damage multiplier ×float (1,033), 1 (940; no reader), 9 (857; no reader), 10 (690; no reader), 8 statecontrol op (602), 6 meter multiplier (64), 11 nested list (8). Decoded: 3 resource add, 4 damage ×float, 5 damage type, 6 × meter, 7 damage tag, 8 statecontrol op (slot table `((move|0x80000)<<5)|op`), 11 nested list (recursion depth 5). **Open: types 1, 9, 10.**
- **`+0x168` distinction (RETIRED claim):** the live `meleemove` **component** `+0x168` is the current **u16** move index (previous at +0x16A); the stored record's `+0x168` is a **u32 condition-0x1C/animation key** (not a name hash, not proven to be a state-graph id). Do not mix them.

### 35.3 Record counts per hero (the data census)

| Hero | Records | Groups | Templates | Moves | With damage | Switches |
|---|---|---|---|---|---|---|
| Hulk | 652 | 191 | 68 | 393 | 208 | 4 |
| Black Widow | 593 | 187 | 67 | 339 | 163 | 4 |
| Iron Man | 635 | 198 | 58 | 379 | 167 | 4 |
| Captain America | 555 | 175 | 55 | 325 | 152 | 4 |
| Thor | 550 | 172 | 61 | 317 | 152 | 4 |
| Kamala Khan | 603 | 191 | 61 | 351 | 185 | 4 |
| Hulkbuster | 527 | 171 | 53 | 303 | 138 | 4 |
| Kate Bishop | 599 | 184 | 57 | 358 | 159 | 4 |
| Hawkeye | 581 | 188 | 59 | 334 | 149 | 4 |
| Black Panther | 715 | — | — | — | — | 4 |
| Spider-Man (port) | 581 | — | — | — | — | — |
| Jane Foster | 553 | — | — | — | — | — |
| Winter Soldier | 601 | — | — | — | — | — |

**13 tables: 7,745 records, 81,333 events, 2,837 records with a parent.** **Every damage reference in every table is subtype 80** (`damage_not_sub80 = 0`). 515 names appear in all 12 non-port tables (170 groups, 292 moves, 53 templates).

### 35.4 Rules, validation, and Wasp table

- Records are cloned and patched. A minimal new move copies a template record and changes `+0x168` (+ matching 0x1C conditions), the damage id at +0x3C, the event array, FX key, and member/group fields. `MoveTableBuilder` writes only the name, members, and damage — all other 34 pointers and the fixups must come from the clone.
- rule set (25 rules) plus the SDK validators (V1–V7) check timeline count/pointer, previous-move indices, manifest sizes, shared condition records, slot-6 fixups, record alignment, channel rules, and more.
- the combat audit reports timeline inversions within a channel, enabled/disabled opcode-3 events, follow-up window zero, and previous-move rules. Event labels there are hypotheses.
- A live MeleeMove table read via `avre.moves.load(fs, drm, component_id)` gives `count` and `name(index)`.
- **Wasp:** private table `13054398` (final `7:13108782`, **642 records**, 635–641 identical to Iron Man's). Key formula: `key = 1308622848 + N − 635` (slot 635 = `0x4E000000`; slot 668 = `1308622881`). Slot map: **635–638, 665, 666** Ground Light (Needle 1–6); **639–641, 667** Ground Heavy (Hornet 1–4); **642** Lift-Off (L,L,H); **643–645** Air Light (Dart 1–3); **646, 647, 668** Air Heavy (Dive 1–3); **648, 649** sprint/evade Rush and Sidestep; **650–655** Miniature Zip, Cross, Spiral, Pierce, Plunge, Lance; **656–657** Throw (damage ids also used by Pym — never repurpose); **658–664** Giant. Early names at 635–641: `wasp_pym_throw`, `stinger_1..3`, `burst`, `air_sting`, `giant_smash` (`0xC4738EAA`). Giant slam pilot uses slot **662** (bank 13052823 row 1087, clip 149850; §47.4).

## 36. Move timeline events (`0x68` records, 41 kinds)

**FACT** (executable and shipped-data evidence).

Every MeleeMove record with events points (+0x08) at an array of **0x68-byte** event records (**81,333** events across 13 tables; White Tiger Aura 0 events, `light_g_combo_1` 7).

### 36.1 Event layout (§1)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u8 | Enabled (0 = present but skipped) |
| +0x01 | u8 | Allowed while melee component `+0x185` is set (16/81,333 set; ignored in mode 0) |
| +0x04 | u32 | Mode: **0** run; **1** run only if `+0x01` is allowed; any other value skips. All mode-0 events also skip while `+0x184` is set. 64 events have mode 2 |
| +0x08 | u32 | **Channel** = melee state index **0–8** (channel ≥ 9 never fires; 2 events) |
| +0x0C | u32 | **Frame** on that channel (30 frames = 1 s) |
| +0x10 | u32 | **Opcode** (0–0x28) |
| +0x14..+0x27 | payload | Opcode arguments |
| +0x24 | u32 | FX key (for FX events) |
| +0x28..+0x57 | payload | More arguments |
| +0x58 | u16 + u32 | Trait gate kind and flag |
| +0x60 | ptr | Trait gate object |
| +0x64 | u16 | Meter gate resource id (609 events set it) |
| +0x65 | u8 | Invert the +0x64 gate |

**Merging and order (§1):** a move runs **its own events plus its parent chain's** (none of 773 parent-descendant timelines contain the parent's event time exactly). Merged lists are **sorted by `+0x0C`**; ties up to 32 keep authored order, larger ties use the engine's introsort order (deterministic, not authored — 741 merged lists exceed 32 entries and every one has ties). A gated or skipped event is still consumed: the executor always returns true.

### 36.2 Channels and clocks (§1, `FUN_141E57E20`)

| Channel | Clock |
|---|---|
| 0 | `trunc(comp+0x154 (move ms) × 0.03)` (0 at frame 0 of the move) |
| 1–6 | `trunc(comp+0x230 (frame clock) − sub+0xE4[ch])` (sub+0xE4..0x110 holds one start frame per channel) |
| 8 | Fires once when the state exits (e.g. window close) |

An event fires when its clock reaches `+0x0C` and the cursor has not passed it. `+0x08` is therefore the **melee state index** and `+0x0C` the tick count on that state's clock.

### 36.3 Opcodes — verified vs open (§2)

| Opcode | Meaning (verified static trace unless marked) |
|---|---|
| 0x00, 0x10 | **Direct hit**: target id or grabbed target (0x10), flags +0x14, optional damage id |
| 0x01 | **Spawn** (type/resource id at +0x18; Wasp Pym spawn) |
| 0x02 | **Set melee state** (new state at +0x27C; args +0x1B4, …) |
| 0x03 | **Contact volume on/off** (+0x14 index, +0x18 enable) |
| 0x04 | **Open window** (0–13; sets sub `+0x135+idx` and an arm bit) |
| 0x05 | **Close window** (same index; does not clear label or arm bit) |
| 0x06 | **Animation variable** (+0x28 id, +0x3C mode; writer only, no public reader) |
| 0x07 | **Message** (slot-5 table id at +0x24, target at +0x14) |
| 0x08, 0x0A, 0x0B, 0x0C | No-ops |
| 0x09 | **Status resource** (record +0x10, amount +0x14) |
| 0x0D | Traced; args +0x14/+0x18, ctx+0xA4C bitfield |
| 0x0E / 0x0F / 0x11 | Grab / release / throw (args +0x14, +0x18, +0x1C, +0x20) |
| 0x12 | Args +0x14/+0x18; flags +0xA0 bit 0x200 |
| 0x13 | **Meter op** (mode +0x14, value +0x18, mode 5 pays type-4 move conditions) |
| 0x14 | Args +0x14/+0x18/+0x1C/+0x20, ctx+0x498 |
| **0x16** | **Conflict (OPEN):** traces a **callback** (+0x18 instance, fn ptr +0x20), 1 use in the corpus; earlier analysis describes a custom host animation layer (see below) |
| 0x1C | **Statecontrol op**: opcode at +0x10, state id +0x18, control input (+0x24, +0x28) |
| 0x22 / 0x23 | **Trait add / remove** (+0x28 trait, +0x3C flags; actor mask +0x18; build notes used 0x22 for IK config — HYPOTHESIS) |
| 0x24 / 0x25 | Setup/teardown of ctx+0x968 |
| 0x27 | Args +0x14, +0x18 (5 events) |
| 0x28 | Flags at +0x14 (op), +0x18, ctx+0x37C (111 events) |

Opcodes with no static trace: some cases above name the function that handles them; any meaning not in this table is OPEN. The enum names in in-game captures and the audit are **hypotheses** unless a reader was traced.

**Hit registry (16 slots at component `+0x490`, stride 0x20):** cleared at move start (`FUN_141D1C9A0`). `FUN_141DD4F90(target, mode = record+0x78, frames = record+0x7C)`: modes 0/1 fail if the target is present; mode 2 allows a re-hit after expiry; a new target gets expiry `now + frames × 1000 / 30`; a full registry fails the hit. Contact volumes use the same registry (`FUN_141DCCF40`, expiry now+1).

**Follow-up windows:** 14 slots at sub `+0x135..+0x142`, read by condition kind 0x18 (`FUN_141A01480`, callers `FUN_1419AE680`, `FUN_1419F0210`); opcode 5 clears `+0x175` and the arm bit. **Control-input selector:** opcode 0x1C with statecontrol op kind 0x1F registers at slot `((slot + 0x10EA) × 0x20)`; selector **36** reads slot **444** and selector **37** reads slot **0x1BD** — this is how landing/combo counter rules pass data between moves.

### 36.4 Opcode 0x16 — conflict between two traces (OPEN)

- ** (static, Iron Man):** `FUN_141E57E20` case 0x16 calls one instance with pointer `+0x18` and a function pointer at `+0x20`; called as `(ctx, instance, arg)` where `arg` is `event+0x28`. There is one case in all 13 tables (Spider-Man). It does not read or write any animation graph object. This is a **callback**.
- **earlier analysis (earlier claim, HYPOTHESIS):** `AGPlayerAnimGraphSetCustomMovesetHost` (`FUN_141f59460`) scans `animated + 0x70` layer-selection records (0x38 stride) for `+0x02 == 0x16` matching a host `object_id`, and a timeline kind-0x16 entry resolves a key in `player_ag + 0x3570` to spawn a host layer (`FUN_141f5bdb0` case 0x3E9 → `FUN_141f778c0`). Both Iron Man and Widow have no kind-0x16 layer records; their kind-0x16 timeline entries were called a no-op.
- **Resolution:** the two traces disagree on what opcode 0x16 does at runtime. Do **not** rely on 0x16 for custom host layers until the earlier analysis path is re-traced against the same build. Treat the host-layer mechanism as HYPOTHESIS and opcode 0x16 as a callback per.

### 36.5 Events vs `7:19` lists (verified-format notes)

- MeleeMove timeline events: fixed 0x68-byte records inside `7:109`, opcodes 0–0x28.
- `7:19` event lists: header 0x18 bytes: `+0x00` u64 (0, or placeholder `0x0000010000000001`); `+0x08` ptr to the list at `0x10` in 1,501/2,399 records (else 0); list ends at u16 `0xFFFF`, then zero padding to 8 bytes; events are **not** sorted by frame (1,274 lists). They carry typed records (sound, camera, FX; §25, §26) referenced from AnimLib entry `+0x08`, not move timelines. Do not mix the two formats in code or notes.

## 37. DamageInfo (`7:80`)

**FACT** (executable and shipped-data evidence).

Every move damage reference (slot-5 at record `+0x3C`) points at a subtype-80 DTP in the same DRM. **DamageInfo is clone-and-patch only**: copy a stock record with the right damage class and patch only the fields listed below.

### 37.1 Corpus facts (§1)

- Records are **shared across heroes**: 30 of 118 distinct damage ids are referenced by more than one hero (THOR_01, HULK_SMASH_GENERIC, …).
- Body size **800–884 bytes**; most common 844, 860, 848, 836. **10 slot-6 fixups at `+0x178 + 0x1C·k`** (value 860 in 5,339/5,360; also 882, 883, 3,616) — keep them (HYPOTHESIS: handler indices).
- Fixed pointers below `+0x2C8`: `+0x28, +0x40, +0x60, +0xF0, +0xF8, +0x108, +0x138, +0x2B8` (zero on disk; the engine fills them). Record 32 of Iron Man (`7:1569824`) is 801 bytes and still runs from user reports. The **name string sits after `+0x2C8`** and addresses are `body + 0x24 + offset`.
- Constants: `+0x04 = 20`; `+0x2C0 = 0x0012D687`; `+0x2B0` is an opaque per-record value (561 values over 520 records).

### 37.2 Fields (verified-format notes, §2)

| Offset | Type | Meaning |
|---|---|---|
| +0x08 | f32/u32 | **Base damage** |
| +0x0C | f32/u32 | **Stagger** |
| +0x1C | f32 | **Reaction force** (knockback impulse) |
| +0x78 / +0x7C | — | Knockback parameters (also hit-registry mode/frames, §36.3) |
| +0x8C | u32 hash | **Damage class**: light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108` |
| +0x110 | — | **Element** — a guess (verified-format notes); not confirmed |
| +0x150 / +0x154 | f32 | Radius / force (derived) |
| +0x190 | f32 | Status time |
| +0x48 | — | Target mode (1 single, 7 area — HYPOTHESIS names) |
| +0x30 | — | Class/category (HYPOTHESIS: same ids as +0x8C) |
| +0x38 | — | Hit level (heights 0–1000) |
| +0x70 | — | Reaction type (HYPOTHESIS: 80 = `CombatReaction`) |
| +0x84 | — | Flat damage override when ≥ 0 (HYPOTHESIS) |
| +0x144 | u32 | Hash (HYPOTHESIS: "class") |
| +0x18, +0x20, +0x104 | — | More floats/optional id (see verified-format notes) |

### 37.3 Clone recipe (verified-format notes)

1. Copy a stock record with the same `+0x8C` damage class (and the same body size if possible).
2. Patch **only**: `+0x08` (damage), `+0x0C` (stagger), `+0x1C` (force), `+0x78` (knockback), and `+0x110` only if the element is truly needed (unproven).
3. Leave all pointers, the 10 slot-6 fixups, `+0x2B0`, and `+0x2C0` untouched. Then add a name string after `+0x2C8`.

Do **not** use `DamageSpec.to_dtp` (0x80 bytes): its layout matches none of the 520 records. The damage-id override in `moveedit` (`damage <slot> <id>`) only substitutes an existing record.

- **Consumer:** `FUN_141A95730` (probe `damage@141a95730.log`) and the timeline executor `FUN_141E57E20`; hit handling applies DamageInfo with multipliers from state and the move's `+0x60` operations.
- **Related systems:** stagger, armor, invulnerability, critical hits, status, repeated-hit suppression, team filters, hit volumes, target acquisition. **F1 is partially OPEN:** the source-to-result trace for every status/armor interaction is not complete.
- **Scaling note:** Iron Man is not a good damage `+0x08` test subject — level, difficulty, and defense scale the result (verified-format notes).

## 38. Moveset profiles, groups, and combo rules

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- The `movesetprofile` component (sub 109) holds profiles that register modifiers/groups over the move table. `characterclass`, `player`, and `statecontrol` cooperate.
- Relevant readers: `FUN_141dc4300` (profile), `FUN_1410422a0` (class), `FUN_14175f2d0` (player). Modifier registration, ordering, activation, and removal to consumers is D3 (partly OPEN).
- **Eligibility vs selection:** `FUN_142077c20` decides eligibility; `FUN_142060390` and `FUN_142077e60` perform selection. Fields `+0x418` (record selection flags) and `+0x3DC–0x3DE` (group bytes) on MeleeMove records feed these checks. Live component fields `+0x120` and `+0x870` also take part (D3).
- **Combo groups:** a MeleeMove record's group field (`+0x3DC`) and previous-move list (`+0x248` indices) define chains. A move can follow only moves listed in its previous-move list. The Live Maker/combo library models chains as groups (6 forms, 42 move slots in the Wasp schema).
- **Sources for profile rules:** in-game captures hold captured move tables (slots/keys for all 11 PC heroes), observed replay data holds observed starts, and the data census holds selection/transition owners. 6,637 move keys matched by slot across 11 captured hero tables; 23 selected packages matched the catalog on section length, graph count and node count (326 graphs, 52,138 nodes). These checks do not prove every field or loader behavior.
- **Special cases:** Kamala form groups, Winter Soldier intrinsic groups, Iron Man flight branches are the named contrast cases for D3.
- **RULES constraint:** condition records can be shared between moves (shared 0x1C condition records); when editing one, do not accidentally change a shared record used by other moves. Validators check this.

## 39. The animation chain: `animated` → bank → AnimLib → clip

**FACT** (executable and shipped-data evidence).

### 39.1 `animated` component layout (sub 109)

| Offset | Type | Meaning |
|---|---|---|
| +0x30 | ptr | Pointer to the default/root layer slot (slot = `{graph ext at +0x00, u32 bank_id at +0x08}`). Used when the mode parameter is 0 or 2 |
| +0x38 | u32 | Hosted layer count (e.g. **28** in Iron Man `250706` and the synthetic `12956133`) |
| +0x40 | ptr | Array of **0x10-byte** layer slots. `+0x60` points at the same array in some heroes |
| +0x70 | ptr | Array of **0x38-byte** layer-selection descriptors; `+0x78` = count (**16** in Iron Man and Widow) |

**0x10-byte layer slot:**

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | c2 ref | Optional pointer to the subtype-106 graph root (root entry `+0x00`) |
| +0x08 | u32 | **Bank override**: effective bank = this value if nonzero, else `*(u32*)root` (root `+0x00`, the graph's own AnimLib id) |
| +0x0C | u8 | Preload/eager byte (`FUN_141232550`: nonzero preloads the root at manager init) |
| +0x0D | u8 | Byte passed to `FUN_141216f90` |

- **Root selection (§2):** kind 0 picks the root: variant ≥2 and `+0xD0` set → root at `+0xD0`; variant 1 and `+0xC8` set → `+0xC8`; else `+0x30[0]`. Kind 1 (hosted) uses `+0x40[variant]`. Kind 2 is the model-viewer swap path. `animated +0x30` is the root array, not a single root pointer.
- **Iron Man slot 11:** `graph = (7, 1449601)`, `bank = 250708`, `flag = 1`. **Widow:** graph `1445920`, bank `1445921`. A synthetic hero (`12956133`) used graph `12956358`, bank `12956359`. Shared pool graph: `1934549`.
- The 16 layer-selection records per hero are 0x38 bytes; their `+0x02` byte is the layer kind (e.g. 0x04, 0x16, 0x1A, 0x1B); `+0x00` u16 is the host object id; `+0x10` u32 is a key (see §36.4, where the 0x16 layer-kind claim conflicts with).

### 39.2 End-to-end resolution

1. `FUN_141216f90` passes the root **context** (the inherited instance) into the machine; the effective bank = root entry override or `*(u32*)root`.
2. A leaf **Fragment** node (`type 0x503A1A1A`) stores the context at `node + 0x10` and reads `slot = *(u16*)props` (`0xFFFF` = none, 8,974/56,111 visits; loop mode `+0x10`, speed `+0x14`, etc.).
3. `FUN_14122daa0(bank, slot, 0)` → `FUN_14122cc80`: look up the bank in `DAT_14321df90`, check `slot < bank_count`, get `row = bank_entries + slot*0x20`, check `row[+0] != 0` and `clip_id = row[+4] < 150000`, then return `DAT_1432b58f0[clip_id]` (loaded clip pointer); `row+8` and `row+0x18` stay at node `+0x50/+0x58`.
4. The clip is a type-2 animation (§16), sampled by the animation system.

### 39.3 The bank-init one-shot rule (critical)

- `FUN_1415b0d30` / `FUN_1412f7560` initialise AnimLib/bank entries at load: `entry[+4] = entry[0]` **only if** `DAT_1433e0b60[clip_id] != 0` (the clip is already loaded). Otherwise `entry[+4] = -1`. `FUN_1412f7440` fills `DAT_1432b58f0[clip_id]` when the clip loads.
- **Consequence:** the type-2 clip and the bank that references it must be in the same DRM and the clip must load before the bank initialises. A bank that refers to a clip in another DRM or a later-loaded package freezes at A-pose. This was the root cause of the "all 4 new states A-pose" failure in early Wasp tests. Keep clips, AnimLib/bank, graph, animated, statecontrol, and move table in the same manifest and check load order.
- Bank-init state is visible offline: validators (the SDK graph validator, the load validator) simulate the one-shot and reject a bank whose referenced clip is not in the same build.

### 39.4 Why early `pkg_kate_ironclips` states A-posed (evidence log)

A static audit compared vanilla working `light_g_combo_1` (state `st[3]`, fragment 49, clip 6888) with the failing `synth_strike_1` (`st[36]`, frag 1060, clip 6888) across `MeleeMove 12957934`, hero graph `12956358`, pool graph `12956357`, AnimLib `12956359`, `animated 12956133`, and the clips. The record was identical except `+0x168`. Graph counts were valid (`ns=39 < 255`, `nt=38 < 255`). Parent transitions did not require 0x1C. The failing states were fixed by the Test 2J changes (new state 38, transition target, and bank entry 1060) which then played Widow kick `15513` live — proving the resolution chain end to end (§47).

### 39.5 Retargeting and runtime bone mapping

- `FUN_1411f9400` reads the clip's global bone-ID array (`+0x60`) and the runtime remap tables (skeleton §40). `FUN_141227a30` skips bones whose mapped local index is `0xFFFF` (`FUN_14121bf00`).
- Clips may contain tracks for bones a hero does not have; they are skipped. A clip from another hero can play on a compatible rig only when IDs map (Widow kick on Wasp's skeleton is a proven example in the live tests).
- The rig inventory lists the 34-bone common core prefix, per-rig counts, and remap caps.

## 40. Skeletons, rigs, bones, and meshes

**FACT** (executable and shipped-data evidence).

### 40.1 Skeleton DTP (`subtype 105`)

- The hub points at the skeleton: hub DTP (sub 114) `+0x78` → the skeleton DTP (sub 105; one per hero). Hub `+0xA8` → type-12 sub-126 **DNA database** (facial rig), not a model. The exe path is `instance+8 → object; object+0xA8 → hub; hub+0x78 → skeleton` (`FUN_1413ac250` for bones, `FUN_1413aa1e0` for `+0x88`, `FUN_1413a6a20` for `+0x90`, `FUN_1413a72c0` for `+0x28/+0x30`, `FUN_1413a70b0` for `+0x38/+0x40`, `FUN_1413aa3d0` for `+0x0E/+0x10`).
- Skeleton header:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | ptr | `{ptr bones, u16 bone count at +8}` (`FUN_1413ac250`) |
| +0x08 | u16 | Size `n` of the index space (`FUN_1413bb740`) |
| +0x0E / +0x10 | u16 / ptr | `r` swap ranges → `r × {u16 a, u16 b, u16 len}`: index in `[a, a+len)` maps to `b + (i−a)` and back (HYPOTHESIS: left/right mirroring) |
| +0x28 / +0x30 | u16 / ptr | `n30`; → `u16[n30]` id per index (c6-written; on disk `0xD00F`) |
| +0x38 / +0x40 | u16 / ptr | `n40`; → `u16[n40]` ids with reverse id→position map |
| +0x68 / +0x78 | count / ptr | 7 optional DTP pointers (Hulk) |
| +0x80 | ptr | u8 per bone (values 2/4) |
| +0x88 | ptr | `u16[n]` index → bone |
| +0x90 | ptr | `u16[n]` bone → index |

- **Bone record, 0x60 bytes:** `+0x00` vec4 offset from the parent in model space (w = 0); `+0x10` 3×4 orientation/bind matrix (orthonormal in 5,665 bones; 192 have scale/shear); `+0x40` vec4 model-space rest position (w = 1); `+0x50` i32 parent (−1 = root); `+0x54` i32, usually 1. There is **no global bone id at bone+0x30**.
- Rest position (+0x40) equals the sum of +0x00 offsets over the parent chain in every bone of all 13 rigs (max error 6e-6): offsets are unrotated model-space deltas. Parents precede children; one root per rig; Z is up (heights 167–354; centimetres is a HYPOTHESIS).
- **Index space:** `+0x88` and `+0x90` are inverse permutations of `0..n−1`; `n30 = n` with unique ids in all 13 rigs. Bones at positions ≥ n (Hulk 87, Kamala 82, Kate 35, Widow 13) lie outside the index space (HYPOTHESIS: not animated through it).
- The +0x30 and +0x40 id arrays are fixed build-time u16 numbers written by the c6 relocator. They are *not proven* to name the same bone across rigs: ids match widely, but the same id can sit under different parents in two rigs (Widow vs Kate at index 8: ids 246 vs 242 under parent 196). Whether they are shared name ids or per-rig numbering is OPEN (C2). `id30_count` = n30; `id40_count` = n40; `swap_ranges` = number of mirror ranges.

### 40.2 The 13 rigs (the data census)

`Bones` = bone record count; `Index / id30` = index space `n` and the +0x30 id array size; `id40` = +0x40 id array size; `Model ref` lists the **type-12 DNA databases** (`sub 126`), not meshes.

| Rig | Skeleton id | Stem | Model ref (type 12) | Bones | n / id30 | id40 | Swap ranges | Height (Z) |
|---|---|---|---|---|---|---|---|---|
| AV1_Hulk | 1184439 | hulk | 1184443 | 667 | 580 | 388 | 67 | 283.46 |
| AV1_Widow | 1161273 | black_widow | 1161277 | 430 | 417 | 209 | 40 | 168.47 |
| AV1_Ironman | 1184982 | ironman | 1184985 | 328 | 328 | 342 | 17 | 180.00 |
| AV1_CaptainAmerica | 1173452 | captain_america | 1173455 | 492 | 492 | 453 | 37 | 182.72 |
| AV1_Thor | 1172576 | thor | 1172579 | 407 | 407 | 187 | 35 | 183.15 |
| AV1_Kamala_Khan | 1175465 | kamala_khan | 1175469 | 647 | 565 | 504 | 23 | 169.21 |
| AV1_Hulkbuster | 2640957 | hulkbuster | 3534801 | 260 | 260 | 0 | 39 | 353.69 |
| AV1_KateBishop | 2719473 | kate_bishop | 2719477 | 446 | 411 | 187 | 38 | 167.86 |
| AV1_Hawkeye | 1937774 | hawkeye | 1937777 | 417 | 417 | 190 | 30 | 181.62 |
| AV1_Black_Panther | 3840359 | black_panther | 3840362 | 428 | 428 | 211 | 29 | 182.00 |
| AV1_SpiderMan (port) | 4070690 | spiderman | 4074726 | 502 | 502 | 0 | 30 | 181.18 |
| AV1_Jane_Foster | 3899422 | jane_foster | 3899425 | 409 | 409 | 0 | 39 | 167.18 |
| AV1_WinterSoldier | 2718943 | winter_soldier | 2718946 | 424 | 424 | 0 | 29 | 181.85 |

Height is the maximum Z of the rest pose (centimetres is a HYPOTHESIS). Hulkbuster's rig is vehicle-style. Skeleton ids are bone records' kind-0x30 hex-hash-form names; in Hulk the armature object is 1184352 and the skeleton 1184439. Animated body meshes bind to the skeleton through the model/Nesh chain (§21.2), not through the skeleton DTP.

### 40.3 Cross-rig compatibility

The skeleton census has a pairwise matrix. Two classes exist:

- **`self`**: same rig.
- **`retarget`**: different rig with overlapping id arrays (e.g. Hulk↔Widow: 385 shared ids = 92.3% of the smaller rig; Hulk↔Iron Man 305/328 = 93.0%; Hulk↔Captain America 269/492 = 54.7%; Hulk↔Thor 331/407 = 81.3%). **HYPOTHESIS:** whether the +0x30/+0x40 u16 ids name the same bone across rigs is OPEN (verified-format notesC2) — the same id can sit under different parents in two rigs (Widow vs Kate index 8). The pairwise match is evidence of overlap, not proof of shared names.
- **Animation inventory** (rig inventory, the rig inventory): `mapping.n` / `cap` / `excluded` / `remapped` / `duplicate_keys` / `inverse_errors`. Example: Hulk 580 ids, cap 230, 571 remapped; Widow 417, cap 157, 405 remapped. The "cap" is the animation remap capacity, smaller than the rig. A clip authored for a donor rig works on a host rig only for bones inside the mapping; the rest are skipped (0xFFFF).
- **Id arrays** (first values) are nearly identical across humanoids: `[2, 148, 3, 193, 194, 24, 195, 196, …]` for Hulk/Widow/Iron Man/Cap/Thor/Kamala/Kate; Hulkbuster differs (`[2, 148, 3, 193, 194, 198, 24, …]`).
- Research scripts cover unresolved animation tracks and root/event timing.
- Retargeting runtime reads the two mapping tables via `FUN_1411f9400` (see §39.5).

### 40.4 Meshes and skinning

- 254 hero meshes bind across the game. Each mesh's vertex streams are matched by semantic name (MSB-first CRC32). Typical streams: position, normal, tangent, texcoords, colour, blend weights/indices (4 influences), optional bones/palette indices.
- Nesh layout and vertex formats: §21.2. Suit bodies are in `hybrid_*` DRMs; the **model header (sub 26) holds pointers to the type-12 DNA databases** (sub 126), not mesh lists; the DNA database (hub `+0xA8`, type 12 sub 126) carries the model's mesh/skeleton/facial data.
- **Blend shapes / facial:** the research scripts, `c2_*` tools and VISION VISION; DNADB/RigLogic subtype 126 carries facial rig data.
- **Attachments and sockets:** weapon sockets use selector rows (§41). Beauty/suit meshes bind through the character outfit path (`charactermesh__…`), which is gated for mod archives.

## 41. Weapons, projectiles, sockets, and projectile responses

**FACT** (executable and shipped-data evidence).

### 41.1 Objects and components

- Weapons and projectiles are zone objects named `wp_*` (weapon origins) and `pr_*` (projectiles), declared in zone data (type 14 / sub-103 descriptors).
- A projectile object carries:
 - **projectile** component, key `0x190d65dd`. Type field: `1` = normal projectile, `3` = beam. Field `+0x4C` = FX id.
 - **physical** component (mass-like `+0x00`, rock-only fields `+0x60/+0x64/+0x6C`, motion parameters).
 - **projectileresponse** component: rules (0xB0 bytes) and entries (0x70 bytes) for what happens on hit (damage, despawn, bounce, stick, return, etc.).
 - **fxtarget** / FX references.
- **Runtime projectile pool:** pool stride **0x3FC0** bytes per live projectile; projectile spawning is requested through the object birth path (see §41.4).
- HYPOTHESIS fields (from /E1, not live-confirmed): projectile `+0x0C/+0x10` speed/velocity-like; `+0x40` gravity/bounce-like; `+0x8C/+0x90/+0x94` damage/stun-like; `+0xC4/+0xC8` lifetime/radius-like; physical `+0x00` mass-like.

### 41.2 Weapon sockets and markers

The hero's weapon socket selector chooses which attachment/marker/weapon a move uses. Record layout: `[type, second, u16 id]` (per / the research scripts):

| Selector type | Meaning |
|---|---|
| 0 | Direct index into the weapon/attachment list |
| 1 | Direct index (alternate list/second field) |
| 2 | Bone id: use position of the bone in the `+0x30` list |
| 3 | Marker row |
| 4 | Marker id: first match |

Observed examples (Workshop capture):

| Weapon zone | Origin for the selected group | Projectile |
|---|---|---|
| 3664 arc reactor | owner marker 113 | 9070 Megashot |
| 3666 and 3667 repulsors | weapon marker 47 | 9083 hand beams |
| 3669 wrist laser | owner marker 517 | 9063 laser |
| 3670 alternate wrist laser | weapon marker 47 | 9063 laser |

- Marker IDs belong to the specified source and are **distinct from bone indices** (Workshop note). The wrist-laser variants (five) and chest/hand beam libraries (four) each contain a beam collision receiver and two instance FX nodes.
- Face/eye beam: no eye-beam projectile was identified in the distribution; the Workshop "Ability Forge" describes projectile edits and visual relinking but only adds a package dependency — loading a package alone creates no instance. No face marker is verified (OPEN).

### 41.3 Projectile spawn and response behavior

- **Spawn path:** timeline opcode 1 triggers a spawn request (e.g. Wasp Pym spawns, `wasp_pym_throw`). The spawn call goes through `BirthObjectInstanceImmediately` (RVA `0x1694830`), helper `FUN_1416948a0`, cleanup `FUN_141ef4750`.
- **Runtime pool:** instances live in a runtime pool, stride **0x3FC0**, capacity **0x180**; tick `FUN_141ee6830` / `FUN_141ee63c0`, collision sweep `FUN_141eeafc0`. Animation-driven fields: record direction/velocity/acceleration/position at `+0x3e10/+0x3e20/+0x3e30/+0x3e40`; flags at `+0x3f00/+0x3f04`. Projectile component key `0x190d65dd`, projectileresponse key `0x0da3c4f4`; launch node ctor `FUN_1417e31d0` (`ProjectileLaunchNode`), `SetParamsNode` `FUN_1417e33e0` (field tables in).
- **Required request setup** (matching `FUN_141e05520`):
 1. `initFn(req, zone_obj_id, flag, sourceTag)` (`0x168B4A0`)
 2. `*(u64*)(req + 0x30) = ownerHandle`
 3. `refreshFn(req + 0x10, req)` (`0x16CC070`)
 4. `setPos(req, pos4)` (`0x16CF8D0`), `setRot(req, rot4)` (`0x16CF8E0`)
 5. **Always set `req + 0x118 = 1.0f`.** `FUN_1416948a0` clamps it to ≤ 1.0 and dereferences `*(obj + 0xC8) + 0x24`; with a NULL `+0xC8` it crashes at RVA `0x169516E` (fault 0x24).
- **Thread affinity:** 9,455 / 9,455 native births ran on the main thread (`DAT_144d970d4`).
- **Post-birth scaling:** `SetUniformScaleFn` (`RVA 0x1B109C0`) safely scales finalized objects (0.25×–5.0× observed; Giant form uses this).
- **Instance identity:** `DAT_1438E6850` table, stride `0x140`, capacity 40,000; the full 64-bit generation handle is checked against it (`+0x68 == +0x138`).
- **Teardown:** pool-return `FUN_14169f570` (RVA `0x169F570`) frees an instance back to the pool; allocator `FUN_14169ccc0` (RVA `0x169CCC0`); the manager sweep `FUN_1416c0fd0` (RVA `0x16C0FD0`) calls the slot teardown `FUN_1416c3b60` (RVA `0x16C3B60`) for each live slot (`&DAT_1438e6850 + idx*0x140`), then the handle sweep `FUN_141699200` (RVA `0x1699200`). Static call sites match the live command buffer, but a **native destructor call from the mod bridge is still OPEN** (live probing needed).
- **Safe despawn fallback:** the bridge's `flight_math.h` moves Active → Landed (at t ≥ 1.0 it fires a one-shot impact volume) → Retired (+2500 ms, shrinks with `SetUniformScaleFn(obj, 0.001f)` and sinks z − 2000).
- **Free vs attached props:** `11100` (`pr_unguided_quantumdeathball`, flags `0x8036c`) and `9084` (`pr_ironman_rocket`, flags `0x8436c`) fly freely when `req+0x30 = ownerHandle`. `15067` (`hellhound_fueltank01`, flags `0x88016c`) attaches to the owner and is excluded from Pym pools.
- **Pym size-controller data pack** (offline verified): 20 cloned resources for 4 roles × shrink/grow states built from stock objects:

| Role | Stock object | Components (stock) | Shrink / grow scale | Shrink clone ids (physical, projectile, response) | Grow clone ids |
|---|---|---|---|---|---|
| shield | 3611 `pr_shield` | physical 2335899, projectile 2335900 | 0.45 / 2.0 | 13111520, 13111521, — | 13111522, 13111523, — |
| rock | 8017 `pr_hulk_rock` | physical 2336505, projectile 2336506, response 2336507 | 0.35 / 2.4 | 13111524, 13111525, 13111526 | 13111527, 13111528, 13111529 |
| hammer | 9029 `pr_hammer` | physical 2336164, projectile 2336165 | 0.5 / 2.0 | 13111530, 13111531, — | 13111532, 13111533, — |
| large rock | 9058 `pr_hulk_rock_large_pinning` | physical 2336592, projectile 2336593, response 2336594 | 0.3 / 3.0 | 13111534, 13111535, 13111536 | 13111537, 13111538, 13111539 |

 Mass-like `+0x00` ranges (shrink/grow): shield −1.1/−8.5, rock −3.2/−28.0, hammer −180/−1450, large rock −22/−140. These clones are staged and unreferenced until a plugin selects them (OPEN for live).
- **Full Assault replacement trace:** ground moves 512, 526, 528 share a key, as do air moves 513, 527, 529. About 1.81 s after move start, the engine submitted projectiles 9070 twice, 9083 four times, 11089 six times, 11073 twelve times (time-correlated requests, not unique shots; the trace dropped 715 events).
- **Throwing/returning weapons:** `pr_orbiting_guard_rock` graph 1 node 15 is an `AGInstanceSetUniformScale` node (RVA `0x3EC0`); `pr_guided_boulder` loads separately. Scaling follows an object transition and does not prove continuous growth. `pr_hulk_rock_large_pinning` has two damage volumes with different trait inputs; do not assume they implement sweep and impact.

## 42. FX dispatch: `fxeventhandler`, `fxtarget`, FX keys, FX play

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- **`fxeventhandler` component** (hub key `0xbac5a9aa`):
 - event table entries **0x30** bytes
 - handler entries **0x28** bytes
 - triggers **0x38** bytes
 - conditions **0x18** bytes
- **`fxtarget` component** (hub key `0xd405b931`): target/binding data for FX.
- **Move FX key:** `MeleeMove +0x24` selects a handler/event. FX-related timeline events and projectiles also carry FX keys/ids (`projectile +0x4C`).
- **FX play:** `FUN_141576bf0` = `FXFXAPlay`. FX assets are DTP subtype 32 (`7:32`), particle systems with emitters and curves (§25.2).
- **FX event namespace:** `prefixed_id("FxEvent", name)`; 15 named events and 80 unnamed events were found in the current census. FX events fire from `7:19` event lists, from ActionGraph nodes, and from timeline events.
- **ActionGraph (subtype 40):** behavior graphs on FX objects and world objects. 732 node types are catalogued in the Workshop distribution, with per-package effect usage (useful for finding which FX can be borrowed). Node behavior example: `AGInstanceSetUniformScale`.
- **FX assets in zones:** `fx_*` zone objects; FX dependencies must be in the manifest closure (or a declared dependency) to load. The Wasp FX demo archive was not portable because its manifest still referenced Wasp development packages 55, 57–61, 64, 67 — rebuild the closure from stock or owned resources before shipping (Wasp release audit).
- **Restyled FX:** Wasp `fx_restyle` uses hue 0.14 and saturation 0.96 over private copies of `pr_unguided_blast_repulsor`, `pr_unguided_blast_repulsor_charged`, and `pr_ironman_repulsor_beam_shot`. Private copies avoid changing Iron Man's effects; earlier shared-object edits changed Iron Man and Hulk too (Workshop analysis: shots and rock were not yet private at that time; later Wasp work made them private).
- **Example effects:** Iron Man EMP `heroic_g_emp` (move 530, FX key `0x3f18a6df`, 33-entry timeline); the burst-ring visual is not controlled by MeleeMove timeline timing (retiming all 24 non-zero timeline entries by frame//4 kept the blast and electricity, and removed no outer burst ring — it was not from those entries).

## 43. Intrinsics, heroics, power meter, traversal, forms, flight

### 43.1 Overview

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- The **`powermeter`** component drives hero energy meters: heroic charge, intrinsic resource, revive, etc. Heroic activations are moves plus statecontrol gates plus meter spend; the Wasp plugin's `OnAssaultStart` spends the heroic assault meter. Heroics are generally **exclusive** (one active at a time), gated by statecontrol.
- Hulkbuster is a separate object (zone 821, own hub/skeleton), not a form of Iron Man in data terms. Kamala uses form groups in her moveset profile/statecontrol. Iron Man has flight branches (the flyer shell).
- Historically the game's "powder meter" (the intrinsic resource) was traced with hit/damage events (opcodes and meter events opcode 0x13) and `powermeter` DTP rows. Iron Man `7:250811`: 20,464 B raw = 16,928 B body + 3,536 B relocations; **33 meter entries**.
- **Hero name string:** `ReadHeroCharName` reads the `powermeter` DTP row 11 `+0xB8` character string (rows 12/13 `+0xB8`, row 25 `+0x98` also carry it). In stock Iron Man this string is `"Ironman"`; enemies read as `"Default"` and are rejected. The runtime bridge's `AutoArmOwner` and local-hero identity depend on this string.

### 43.2 PowerMeter clone (Wasp) — FACT (offline)

- Clone `7:13111504` (package 44, row 11) is the stock `7:250811` payload with only body offsets 299..305 changed from `Ironman\0` to `Wasp\0\0\0`. Size, layout, and relocation table are identical.
- Raw SHA-256: `2170de96bcf51f752e50d2a2f38b341337466c84e543342582e9e1cbe06634eb`.
- All four owner-string pointer sites resolve to `Wasp`: body `+0xDF8` (row 11 `+0xB8`, pointer body offset 3576), `+0xEF0` (row 12, 3824), `+0xFE8` (row 13, 4072), `+0x1B68` (row 25 `+0x98`, 7016). Skill strings (`Skills_IronMan_ArcExplosion`, `Skills_IronMan_ArcLaserBlast`, `Skills_Ironman_Hulkbuster`) stay unchanged.
- The Wasp core `7:13106982` component key hash `0x038630d1` (`powermeter`) was repointed from `(7, 250811)` to `(7, 13111504)`; core length 2,701,296 B; `CoreEditor.check` returns no errors.
- No local Wasp reference still points at stock `7:250811`; the old external manifest entry remains as-is (harmless).
- **Open:** live verification of the auto-arm gate (offline reconstruction passes 29 checks).

### 43.3 Forms, flight, and scaling

- **Wasp / Janet (flyer shell on Iron Man):** uses the Iron Man shell, Widow clips (`bank_transplants`: source hero `black_widow`, target shell `ironman`, family `melee`), private bank `13052823` (1,094 rows in Widow02, rows 1060–1093 for slots 635–668), move table `13054398`, and key formula `key = 1308622848 + N − 635` (slot 635 = `0x4E000000`). Live Maker schema: 42 move slots, 6 forms.
- **Giant form:** scales the body from 3× to 50× by `SetUniformScaleFn` (`0x1B109C0`). Duration in the AvLine simulation runs from about 120 s at 3× to 15 s at 50×. Overhead static geometry limits growth (ceiling clamp). Outgoing damage scales with body size. The presentation callback must validate ownership and apply body, camera, and collision together; the host refuses a module swap until the body returns to human size.
- **Camera scaling hooks:** `ExplorationCameraController` RVA `0x1A5B9C0`; `AimCameraController` `FUN_141A68BB0`.
- **Scale system (G1):** `FUN_14103e2b0`, `FUN_141757bb0`, `FUN_14179f550`, `FUN_141b109c0` (the setter), `FUN_1419420b0`. Uniform transform scaling is proven only for rendered transforms unless each subsystem (capsule, hurt volumes, reach, targeting, projectiles, camera, navigation, replication) is traced separately (G1 partially OPEN).
- **Miniature/shrink entry and return:** interpolated over 150 ms and 200 ms of gameplay time in the AvLine staged module.
- **Flight:** free-flight/wings experiments use `flight_math.h`; object scaling and flight live under the AvLine bridge. For Wasp, the current staged runtime (rev 003) routes four default selectors into human chains; sprint/evade/miniature/giant actions need explicit runtime selection.
- **Support / Swarm Signal (Wasp):** tracks modifier handles separately for Janet and each nearby ally. A 0.8 incoming-damage multiplier lasts up to ten seconds within twelve meters; exiting the area, changing allegiance, expiry, and cleanup remove only the modifier returned by the provider.
- **Staged abilities:** Full Assault (Unibeam-suppressed path cancels the previous Pym cast; birth only when writes enabled), Pym throw, Stingers, Burst, Air Sting, Giant Smash (`§47`).

## 44. Abilities, capabilities, skills, and the skill tree

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- **Abilities and capabilities:** hero abilities (heroic moves, intrinsic abilities, traversal abilities) are moves plus statecontrol gates plus capability entries. The `capabilities` data shares an ID space with statecontrol (claude finding analysis notes). the SDK compiler compiles ability definitions for custom heroes.
- **Skill tree data:**
 - The roster record holds skill tree references at `+0x1F0` and `+0x1F8`.
 - **`globaltraitdata` DTP `7:1140227`** holds trait/skill definitions and costs. skill-tree notes documents the row layout, node/slot structure, cost fields, and icon/string references.
 - Skill cards show a title string and an image. Image ids are UI texture ids; strings are `type 17` keys.
- **Wasp skill-tree experiment (FACT offline / OPEN live):** two builds contain 129 skills and four new card strings stored in archive 54 with neutral locale `0xFFFFFFFF`. Slot 217 changed from baseline image 3779141 to Widow's Sting image 3779052; slot 161 resolves to Thruster Uppercut image 3779142 in both builds. Both builds passed structural checks and archive validation (151 warnings; unresolved warnings need comparison against a clean control). The text-only build reached rotating loading tips; the text-plus-icons build previously reached tips and exited with code 5. **On-screen card verification is OPEN** (the original infinite-load cause was not resolved).
- **Workshop conflict:** the runtime host's local skill sidecar has no game binding yet; it only exercises local choices.
- **Custom-hero skill planning:** the skill tree, gear, perks, outfit, catalog, and zone tables are published by the highest package member of a roster set (see §29). Build sets as a unit; changing hero IDs makes existing progress unverified.

## 45. Outfits, appearance, materials, UI, audio, localization

**FACT (partial)** (executable and shipped-data evidence, with items still open).

### 45.1 Appearance and outfits

- Hero variants live in the roster record variant array (`+0x170`, entries **0xB8**, `+0x08` u16 zone id). Each variant points into a zone/outfit setup.
- **AppearanceOutfitEntry:** stride **0x1C bytes** (outfit slot records: outfit id, mesh/material/icon refs, flags). See wardrobe notes for the full slot catalogue and the SDK wardrobe pipeline for the builder.
- **Equip vs preview:** the virtual equip function is at RVA **0x22F2070**. Roster-selection slot 52 (`RVA 0x233E820`) is **preview-only** and does not equip the outfit. Use the equip path for real outfit changes.
- **Mod outfit gate:** archive id ≥ 12 content is gated in the outfit/mesh path. It requires a `charactermesh__…` path and an active outfit entry. A new mesh must follow the `charactermesh__<hero>__<slot>__<part>__<part>__versionNN` naming pattern (example Wasp body: `charactermesh__kate_bishop__bodysuit__body__body__version02`), be listed in the outfit entry, and be equipped. This gate is why a plain mesh swap sometimes shows nothing.
- **Outfit card art:** referenced through UI resource paths and texture ids. Hero list cards use the roster inline string at `+0x40/+0x48` and the card text at `+0xD8`; outfit cards use `globaloutfitdata` (DTP `1138808`), outfit records, and `catalog` nodes. There is **no `+0x218` icon field** in the roster record.
- **UI puppet identity:** the armor-display/UI preview puppet for an object uses the character base zone at `character +0x08`. On the current Wasp install, objects **21985, 21986, 21987** still name base zone **2278 (Iron Man)** instead of **21984 (Wasp)** — components `13054828`, `13054904`, `13054908`. Roster row 13 identity and variants, outfit records 256/257, and catalog nodes 2832/2847 still use Iron Man Prototype strings/icons. The fix path is VISION `newoutfits` / `new_string` / `_set_icons` / `icon_overrides`; new type-17 ids must be **> 32541** and avoid 64600/64601. Package 55 adds zero type-17 strings.
- **Material slot limit bug:** the classic Spider-Man body port truncates material slots beyond a fixed count. Check the body material count when reusing a body (Iron Man MarkIVIconic has 21 material slots, Kate's suit has 24; a one-to-one material mapping is asserted by the compiler).
- **Wardrobe build flow:** the SDK asset pipeline (mesh/material/texture closure), the SDK asset pipeline (outfit entries), the SDK asset pipeline (skeleton/mesh binding); the body source may differ from the skeleton source (`skeleton_source` config).
- **Suit content location:** hero bodies live in `hybrid_*` DRMs, not the gameplay DRM. Keep outfit package data (body, materials, textures) separate from gameplay data when designing a hero.

### 45.2 Presentation: names, strings, icons, UI, audio

- **Localization:** see §24. Roster name/real-name strings are hashed keys into type-17 tables. the spec file fields: `ui.name`, `ui.real_name`, `ui.color` (`#F2E816` for Wasp), `ui.string_base` (62500), and custom string tables for new text.
- **UI:** GFx/Flash menus and HUD (§27); roster selection/preview, skill cards, power meter HUD (reads PowerMeter DTP), icons. The Workshop and Character Studio provide preview assets; staged feature builds cover HUD, Prism, Pym, and nest variants.
- **Audio:** the `7:19 → 7:113 → 7:13 → type 6 FSB5` chain is **not proven** (§18.2). No typed reference to type 6 exists; only 12 statecontrol slot-5 ids are unambiguous type-6 references. Builders must not emit sound references yet (`EventListCompiler` warns and drops `sound_id`). the SoundPlex helper and the FSB5 helper remain experimental; live test 4 loaded a custom FSB5 but the sound was not clearly heard.
- **FX:** §42; private FX object copies keep changes hero-local.
- **Voices/barks:** `bark` data ledger findings exist (analysis notes), dialogue subtype 74; voice assets live in type 6; the `7:19` trigger route is not established (§18.2); not yet wired for custom heroes (OPEN).

## 46. Saves and profiles

**FACT** (executable and shipped-data evidence).

- **Two files per profile:** `profile` (`.pro`) and slot files `savegame%02d` (`.sav`). Max save size `0x1000000` bytes (16 MB).
- **The `.pro`/`.sav` payload is not plain JSON.** The readable profile JSON is the in-memory schema; on disk the payload is encrypted.
- **Framing:**

```
[header: includes 8-byte seed + metadata]
[encrypted payload: AES-128]
[8-byte CRC-64 trailer]
```

 - Key derivation: `SHA-1(salt 25 E2 E3 53 51 54 76 9D + 8-byte seed)` → key material → `CryptDeriveKey(0x6801)` = AES-128.
 - The 8-byte seed is per-save; use the same seed to decrypt. The CRC-64 covers the payload and is checked before acceptance.
 - `0xDEADBEEF` is a profile check value in the header/payload validation.
- **Profile contents:** JSON keys cover progression, unlocks, currencies, gear inventory, skill trees, outfits, campaign progress, challenge tracking, companion choice, and settings. The save tools (SDK) decrypt, edit, re-encrypt, and fix the CRC.
- **Offline unlocks:** roster licences/ownership flags, hero rows, and outfit entries decide what is available offline. The Spider-Man port was unlocked in an offline save (nameplates, emotes, outfits, some XP).
- **Custom-hero persistence:** do not use a modded character in a campaign save until persistence is validated. The runtime host's deploy snapshot keeps nine Proton save files, and rollback leaves current saves alone.
- **Backups:** the port save backups holds offline save backups; never edit saves without a backup. Module-swap and hero-removal flows must keep save identity stable (changing hero ids or roster rows makes existing progress unverified).

## 47. Custom characters: what works, recipes, and rules

This chapter collects what the SDK, Wasp project, AvLine runtime, and Workshop have proven about adding a hero.

### 47.1 Design rules

- Prefer native systems. Clone stock resources and patch fields rather than inventing formats. Original combat, movement, abilities, and presentation are goals; preservation of all original heroes and compatibility with installed mods are hard constraints.
- Give the hero its own copies of everything it changes, under its own ids (DTPs, FX objects, strings, projects, banks). Shared edits change stock heroes (the early Wasp restyle changed Iron Man's and Hulk's projectiles; later private copies fixed that).
- Never ship other people's game assets or personal data. The AvLine baseline snapshots (including save files) are private and must never ship.
- Blank-slate movesets (start with no attacks, add one move at a time) are the safer route for full custom heroes; swapping moves on a full Iron Man shell caused cascading issues (the Stock Wasp still starts from Iron Man's full moveset unless `prune_base_attacks` is set).
- Test one change per launch. Record every launch (date, archive set, DLL build, result).

### 47.2 The avchar SDK pipeline

**FACT (offline)** (offline parser, validator, and trace evidence):

1. **Character input:** `avchar-character/3` JSON (spec) and `avchar-moveset/3` JSON (moves). The spec selects a shell archetype:
 - `walker_agile` (Kate Bishop),
 - `acrobat` (Black Widow),
 - `flyer` (Iron Man),
 - `heavy` (Hulk).
2. **Build command:** `python -m sdk.universal build-roster <specs...> --out <dir>` (run from the SDK with `PYTHONPATH` pointing at the SDK and the game data / VISION environment set up). Other commands: `audit-moves`, `timing-variant` (one changed follow-up window), `merge-roster` (planning only).
3. **Compiler modules:** animation sets, abilities, core editing, and hashes; game-logic compilers for combat, state graphs, timelines, movesets, new moves, projectiles, private assets, movement, flight/aura, inventory, FX (curves, magic, recolour), audio/SoundPlex, body, catalog, character manager, character spec, native audit, and archive validation. Asset pipeline: mesh, rig, and wardrobe.
4. **Backends:** `insert` (insert new timeline/record data in place) vs `stategraph` (new state graph states/transitions and bank entries). The Wasp tests used both.
5. **Validators:** V1–V7 in the SDK, plus graph, load, move, moveset, and DTP-order checks and dump/survey helpers. They simulate the bank-init rules, relocation structure, move rules, and manifest consistency.
6. **ID allocation:** object numbers in package order; each character defaults to its namespace for hero identity. Set `hero_id_seed` explicitly on **one** spec to preserve an older build's identity (older builds shared the same seed and cannot both keep it). Build a set as a unit; only the highest package member publishes the shared tables; the data census in the top-level output lists the package directories to install together.
7. **Combat reference:** `CombatReference` is an **offline model** of expected controls and combo progression (caller-supplied impact frames, tunable resume window). It does not run in the game; test packages retain their source movesets and do not implement the model's form switching.

### 47.3 The 25 SDK rules

rule set holds 25 hard-won rules. The most important:

- Timeline count is at record `+0`; keep the timeline pointer/count consistent.
- Previous-move lists (`+0x248`) use valid record indices; a move can only follow moves listed there.
- Manifest `body_size`, `ref_size`, and `decomp_offset` must match the payload layout; the stream requires 16-byte padding and its blob order.
- Shared condition records (0x1C type) can be shared by several moves; editing one must not silently change another move's condition. Clone before editing.
- Keep slot-6 symbol fixups on records, graphs, transitions, and clips.
- Clips must be in the same DRM/manifest as the bank, before the bank initializes (the one-shot rule, §39.3).
- New/edited FX need private objects under the hero's own ids, and the manifest closure must contain every referenced resource.
- Do not duplicate stock DTP ids for local overrides (first-loaded wins).
- New hero rows use valid hero numbers, licences, hero IDs, and row alignment; only a set's highest package publishes shared tables.

Read all 25 before authoring; the validators encode them.

### 47.4 Wasp / Janet case study

**Status:** offline verified builds; some features live-tested; several OPEN.

- **Identity:** native hero row `AV1_Wasp`, hero number `0x08` in the spec, hero ID `1599128512` (`0x5F50C3C0`), object 21984, DRM `janet_flight`; package 54. **Roster position:** vanilla archive 11 has 13 records (0–12) and record 10 is `AV1_SpiderMan`; the current installed table has **14 records** with Wasp at **index 13** (key4 `0x801908e3`, `+0x108 = 0`, `+0x11C = 1`). `ui`: name `Wasp`, real name `Janet van Dyne`, colour `#F2E816`, `string_base 62500`; body mesh `charactermesh__kate_bishop__bodysuit__body__body__version02`; `size_10x: true`.
- **Shell:** Iron Man flyer shell with transplanted Black Widow animation banks (`bank_transplants`: source `black_widow` → shell `ironman`, family `melee`). Private bank `13052823` has **1,094 rows in Widow02**; rows **1060–1093** serve move slots **635–668**. Move table `13054398` / final `13108782` with **642 records**; key formula `key = 1308622848 + N − 635` (slot 635 = `0x4E000000`, slot 668 = `1308622881`); slot map in §35.4.
- **Current installed layers:** 54 core, 55 classic costume, 56 HUD, 57 nest, 58 amber, 59 arc, 60/61 widow (`Widow03` costume), 64 Prism (4-colour banks), 69 `janet_encounter`, 70 `janet_nest_skill`, 71 `janet_heroic_skills`, 72 `janet_giant_impact` (active `janet_flight` comes from 72; the roster table comes from 71). Plugin: `mods/plugins/janet_widowhover.dll`; observer `janet_widowhover 669 1308622848 13054913`.
- **Moves:** `wasp_pym_throw` (heavy, index 2; cloned from Captain America clip 2638; timeline specs reference `heroic_g_emp` entries); slots 635–668 per §35.4 (Needle, Hornet, Lift-Off, Dart, Dive, Rush, Sidestep, Miniature, Throw, Giant). `_installed` characters must not be baked into a build; exclude other mods' labels.
- **Nest card:** slot **274** is player-confirmed. Pym Throw/Giant cards at slots **272/273** are installed and offline-validated; the original skill pack with a loading hang is quarantined.
- **Meter clone:** PowerMeter `7:13111504` (§43.2). Core `7:13106982`, length 2,701,296 B, key hash `0x038630d1` repointed to the clone. 29 offline checks pass.
- **Pym size-controller pack:** 20 clones across 4 roles (shield, rock, hammer, large rock) × shrink/grow (§41.3). Staged; not referenced by Wasp cores/moves/plugin yet (OPEN).
- **FX:** Prism FX package 64 (offline-verified bank/action link; not portable because of dev-package dependencies). Existing private repulsor-beam projectile derived from the Iron Man shell used for a stinger effect; `fx_restyle` hue 0.14 / saturation 0.96.
- **Skills:** §44 (129 skills, four strings, icons; on-screen OPEN).
- **Giant form:** 3×–50× scaling, 120 s at 3× down to 15 s at 50× in simulation; ceiling clamp; body/camera/collision must be applied together; host refuses swap until human size.
- **Real animation path (build notes):** `animated` 13052597, c2 reference at `+0x1C90` → character graph 13052822; bank id at `+0x1C98` = 13052823; the graph has c1 references into pool 13052821. Editing fragments 49/1060 alone did nothing (the player saw Iron Man's animation on Widow02). **Giant slam pilot:** Hulk `power_attack_ground_generic` → bank 250310 fragment 196 clip 9062, adapted as clip 149850 in bank 13052823 row **1087**, Wasp slot **662** (table 13054398); timeline FX refs 250478/250479 plus camera shake. Visible result: **unverified**. An earlier raw-clip pilot was rolled back after an access violation.
- **Giant body:** 3×–50× scaling, 120 s at 3× down to 15 s at 50× in simulation; ceiling clamp; body/camera/collision must be applied together; host refuses swap until human size.
- **Audio state:** 1,716 SoundPlex ids, only 136 private; all 2,226 type-6 entries are stock. The player hears Iron Man clanks/jets; custom audio is **unverified**.
- **Pym role/state wiring (offline):** 8 local cores `13111540–13111547`, 8 objects `22022–22029`; DRM names `pr_wasp_pym_<role>_<state>`, chosen by the Wasp plugin role table plus `OnAssaultStart`; environment switches `AVLINE_PYM_ROLE` / `AVLINE_PYM_STATE` and replay `AVLINE_REPLAY_BIRTH`; 454/454 verifier checks pass; the check script PASS. **Live game: OPEN.**
- **Live Maker v2 JSON schema:** routes, forms, frames, events, cues, skills, rules; **42 move slots, 6 forms**. Live Maker routes/dynamic FX cues require the host DLL, gameplay plugin, and move table; treat Live Maker as optional development tooling if the portable hero runs without it.
- **Release shape:** one ZIP with the `.nfo` + `.tiger` pair, `mod.ini`, `thumb.png`, readme (install, play, uninstall, saves, Workshop compatibility); reserve package 255 for Workshop (the FX allocator bug `max(occupied)+1` yields 256 on the current install — supply a checked free index); Workshop import must accept the merged set and read back all rows; stinger action must be re-verified after restarting without Live Maker.

### 47.5 AvLine runtime (host + plugin)

**FACT (offline)** (offline parser, validator, and trace evidence):

- **`winmm.dll` proxy host** (built with MinGW; exports all 28 functions the game imports from `winmm`; forwards to system winmm) loads at game start and hosts plugins. Proton launch override: `WINEDLLOVERRIDES="winmm=n,b" %command%`. Switch off by removing `avtest_bridge.enable`.
- **Hooks and observation:** the bridge installs hooks on the local-player provider, move start, state requests, hit registry, damage, meter, scale setter, and camera paths. Signature/prologue verification (the hook prologue check: 15 hooks) runs at load. Observation hooks pass all calls through unchanged.
- **Plugin ABI:** ABI 1 observer → ABI 2 (`avline_version`, `avline_dispatch`, optional `avline_simulate`, `avline_aura`). Plugin swap: the host polls `mods/plugins/avline.observe` once a second for a new module basename; a failed load preserves the existing module; a successful swap detaches the old owner, records cleanup intents, drops queued observer rows, and requires a fresh binding. Use distinct DLL filenames for revisions. JSONL telemetry is written to `avline_observe.jsonl` in the game working directory; inspect with the runtime trace guide.
- **Local-player identity (`AvHeroIdentity` v2):** fields `owner`, `handle`, `hero_id`, `hero_number`, `is_local`, `_pad[2]`, `char_name[32]`. Returned only for the local player's generation-checked identity; remote/AI actors return 0. `AutoArmOwner` also requires `ReadHeroCharName(owner)` from PowerMeter row 11 `+0xB8` and rejects `"Default"` so enemies cannot take `g_playerComp`. `remap_move_for(hero_name, from, to)` scopes remaps to the local hero; remap bounds are checked against the move count; the original move index/key is passed to `OnMoveStart` callbacks before the trampoline runs the remapped index.
- **Local player path:** `AGInstance1stLocalPlayerNode` vtable at RVA `0x2A9EC68`, slot 1 → `0x1797890` → calls `0x1D8F960`; data at RVA `0x4DE1E70`, pointers at `+0x620` and `+0x3490`; component index RVA `0x321D98C`; active provider via `0x13A76A0`. The observer checks the full instance generation before and after the read, the active controller vtable and owner backpointer, then repeats at dispatch.
- **Staged simulation interfaces:** synchronous, borrowed world callbacks; projectiles require validated gameplay phase, resident private assets, sweep queries, hit acceptance, and safe retirement. Birth status Commit/Refund; failed retirement retains the handle and blocks detach; sweep and impact tracked independently by full handle. **No unsafe spawn calls are enabled by default.**
- **Deployment and rollback:** the deploy tool installs or rolls back from a verified snapshot (nine Proton save files, SHA-256 manifests); it refuses to overwrite unexpected changes, and rollback leaves current saves alone. Build, audit, check, and offline/trace test tools exercise builds, hooks, replay, reload, aura, and world fixtures. Wine prefix tests (`hooks.exe`, `replay.exe`, `reload.exe`, `world.exe`, `aura.exe`) require an isolated prefix with `wineboot.exe` disabled — never apply that to Steam/Proton.
- **Live trace evidence:** preserved trace the build shows six verified Light press edges on the 665-record character and one on the 635-record control; the custom table received five requests for 635 and one for 636; the control received 48; mode 2 on both controllers; different full handles; one plugin proposal; no reported drops. Slot 454 = back evade; 505 = vault start. Requests only — no proof of contact, animation completion, hit count, or health change.
- **Open runtime work:** appearance, wings, audio, HUD, skill UI, charge handling, movement, native form/camera/collision changes, confirmed hits, Support protection, reload, save isolation, and release validation.

### 47.6 Live experiment record (in-game tests)

**LIVE TRACE** (static analysis followed by in-game tests):

| Test | Change | Result |
|---|---|---|
| 2G–2I | alignment, transition order, OR-gate swaps | A-pose (ruled out those causes) |
| **2J** | `tr[4].dst: 6 → 38` plus `0x26890+0x10` → `0x4E000000` | **PASS** — plays Widow kick `15513`; proves new T0/S0/st[38]/entry 1060 all execute |
| 3 | MM[635] → MM[530] heroic_g_emp timeline, level 9 in place | crash on Chimera load |
| 3B | same with level 7 | crash on Chimera load |
| **3C** | appended cleanly at EOF + manifest record 5 + tiger dir record 5 (no trailing zeros) | **PASS** — loads cleanly, plays Widow kick + EMP radial blast & body electricity |
| 3D | 24 non-zero `heroic_g_emp` timeline entries retimed by `frame // 4` | loads, blast/electricity still work; no outer burst ring (burst ring is NOT from MeleeMove timeline timing) |
| **3E** | 3D + 4-byte patch on bank `12956359` entry `1060` `+0x08`: `7:19 2439793 → 7:19 12957874` | **PASS** — camera shake (`Camera_Ironman_Heroic_Support_Start/Stop`) + `explo_hit` fire live during Widow kick `15513` |
| 4 | custom type-6 FSB5 (the FSB5 helper, 0.75 s 720 Hz zap chime) on `6:971/2051/2078` | loads without crash; chime not clearly audible (vanilla `6:971` header uninspected) |

### 47.7 Elsewhere in the character ecosystem

- **Scarlet Witch** (the Scarlet Witch build): backups before bolt/rockfix/private_objects/vfx/anim_shots; magic VFX; blank-slate build (`build_blank_slate`, the blank-slate spec); private shot/rock copies planned; block-runs experiment (block roots her in place).
- **Jane Foster, Speed, Vespa Prime:** other character experiments. Vespa Prime has a standalone C++ prototype (combat, rules, runtime, tests) separate from the game. A small self-contained prototype environment for hero/gameplay logic exists for experiments and is not part of the shipped game.
- **Character Workshop / Studio:** Workshop-compatible import/export, merged hero tables, Live Maker/deploy, combo library, FX lab, skill book, seams, preview engine; Character Studio is the web UI/CLI front end. Workshop catalogue/usage data: 6,637 move keys matched across 11 captured hero tables; 326 graphs, 52,138 nodes checked across 23 packages.
- **Conflict rule:** installed characters must not be baked into a new build; exclude other mods' labels (and `_mod.` prefixes) from hero-table merges.

## 48. The Spider-Man PC port and PS4→PC conversion

Sources for this part: the port notes (handoff, PS4 reference data, bank and web-shader work), the modding pipeline and wardrobe notes, the story-mode lab, the port save backups, and the Windows-side port and shader tools.

### 48.1 Goal and status

- Goal: Spider-Man in the PC game as his own playable hero in his own roster slot (not replacing anyone), with offline unlocks (nameplates, emotes, outfits, some XP) and working offline/P2P play. Spider-Man shipped only on PlayStation (PS4 final build 1.000.055).
- **Status:** the port archive mounts, Spider-Man appears in the roster and can be selected; models, textures, materials, and many effects are converted; binding on Kate Bishop (`spidey_on_kate`, archive 21) provides a self-contained playable route. Web-swing ribbons and some shader paths are still being translated (no packaged build for the skinned web variants at the time of run 142). Some runtime crashes are guarded by the DLL rather than fixed in data (see §48.5).

### 48.2 Archive and data

- Archive: `bigfile._mod.ps4_spiderman.000.000.tiger` with `.nfo`:
 `_mod.ps4_spiderman bap 1737051083 package 20 chunk 0 version 8 required 1 bigfile 1 dlcindex 20 mount 0 unmount 1`, `custom steamID:997070`, `custom mod:ps4_spiderman`.
- Size about 1,179,445,632 bytes; 494/494 manifests parse; 6,257 unique sections; plaintext mod archive (no TIGER cipher).
- Sections live in `pcx64-w\spiderman.drm`; hub `7:4070160`, zone 17204, melee moves `4070106`, animated `4070079`, statecontrol `4070126`, movesetprofile `4070107`, powermeter `4070113`, character `4070086`, 51 components (one of the hero rows in §30.1).
- **Roster row:** vanilla PC archive 11 already has `AV1_SpiderMan` at record **10** (with `DLC_Hero_SpiderMan`, flags `01 00`, but no Spider-Man licence in the executable). The port changes record 10: `+0x10C` → `DLC_Hero_KateBishop`, `+0x130/+0x131` `01 00 → 00 01`, and two licence-type unlock conditions get the same licence. Total diff vs update2 archive 11: **14 bytes**. Never add `license` to the `.nfo`.
- **Binding on Kate:** `spidey_on_kate` (archive 21) uses self-contained blobs so the port's resources resolve without relying on cross-archive locations. Outfit binding follows the mod-outfit gate (`charactermesh__` path + active outfit, archive id ≥ 12; §45.1).
- **Web research IDs:** web mesh 4074802; materials 4074331 and 4073912; **8 assembled shader libs 323633–323640** (Pass 1–4 VS/PS pairs, translated from PS4 shader templates); VS templates 292230–292239; PS templates 290270–290273 and 296891–296898. Web textures: swirl displacement **101993** (bound to VS `t0` via sampler `s11`), silk **191276** (bound `t0`/`s0`). VS template **292236 Entry 9** (Entry 10 = dual-quaternion) is translated from PS4 **179769**. Cutout entries in 323639/323640 are set to the authentic cutout shader entries. Details: the web-shader notes.
- **Earlier refs:** PS4-specific DTP refs and bank notes are in the port notes; bank-ID rewriting shows a PC-side DTP id space must replace PS4 references (PC locations come from the PC location map).

### 48.3 Format conversion (PS4 → PC)

- **Models:** PS4 and PC both use `Nesh`, but some vertex formats and fields differ. the port tools `convert_model` converts Spider-Man suit models (normal encoding, LOD flags). A resource that does not start with `Nesh` is not model data. PS4 splice/extra data (`extra_ref_size` includes 64-bit pointer fields, e.g. the 32-bit PS4 pointer views behind `0x2d10/0x2d18`, which hold 0xCC padding) — do not read PS4 banks as PC banks.
- **Textures:** PS4 uses GNF-tiled textures; convert by detiling per format, then write PC `type 5` layout (header at 0, `0xC1CD` magic, DXGI = engine format + 3).
- **Materials:** clone a PC material and repoint textures/shaders; shader libs must be PC-identity and PC-location, listed in the same manifest before the material. An earlier shader set had manifests whose `body_size/ref_size` did not match the payload (five libs) and was rejected by the loader; the current port ships its 8 assembled shader libs 323633–323640 and its own ShaderLib **293101** in archive **20**, and references update1 DTP **3106442** (824 B) where vanilla points at the update2 852 B copy.
- **Manifest rules:** every vanilla reference uses the PC location; same-manifest shader-before-material ordering; stream blobs written back to back with 16-byte padding and `NEXT` tag, ascending `decomp_offset` (rebuild with the archive rebuilder).

### 48.4 PS4 shader translation for the web ribbons

**Status:** partial gate passed; skinned variants OPEN. From the run-142 swing-web lab log plus the web-shader notes.

- Native Windows fitter `tools\ps4shader\build\ps4shader2.exe` translates PS4 shader binaries into PC DXBC; PC twin shaders (e.g. 292238) serve as the interface reference.
- Earlier conclusion "292238 is not the interface 163107 was compiled against" was **RETRACTED (RETIRED)**: the two are the same program; the fitter's maps were wrong. After deriving the attribute map from 292238's disassembly and re-applying the StreamDecl stream remap to `NORMAL0`, **163107 entries 0 and 8 match PC 292238 exactly** (`bad 0` on every output, 3/3 bench trials).
- The bench gate is a WARP stream-out harness (`bench/vsbench.exe`, random streams/cbuffers/bones, multiple trials) that compares translated shader outputs against the PC twin.
- Findings along the way:
 - Attribute map derived from code and proven by the bench: `NORMAL0` is stream-remapped on PC.
 - Skinning root cause: `PLENDWEIGHT`/weights were flushed to zero as denormals (attr1 never carries 255); integer transport was fixed and weights/bone indices are now bit-exact.
 - Palette mapping: cb1 header + t74 records (position/normals exact); CB indexing is in dwords; the loop block was fetching the wrong palette record per lane; mask rule `>> 8u` / `>> 16u`.
 - Entry facts for e1/e9/e10 measured; the palette path is not live in e1's final expression; `attr2` is inert; the weights are eliminated, not zeroed.
- **Still open:** skinned variants for the web draw, the final packaged web shader library, and full end-to-end in-game web ribbon verification. Web cutout entry 1 uses Bayer dither discard; swirl displacement Entry 9 uses texture 101993 via `t0`/`s11`; silk texture 191276 via `t0`/`s0`.
- **No build was packaged** at the end of run 142. The web-shader notes are the curated overview; the run-142 lab log has the detail.

### 48.5 Runtime DLL (ARIF / `version.dll`)

- The Windows port uses a proxy `version.dll` built with MinHook (Visual Studio build; it keeps `version.dll.old`). It logs to `mods\` (`crash_trace.log`, `error_trace.log`, `pso_failures.log`, `arif_framework.log`, `drm_requests.log`, `stall_trace.log`, `archive_lookups.log`, `mod_reads.log`, `zone_probe.log`, `entity_miss.log`, `collection_guard.log`, …).
- **Hook catalogue (35 hooks; notable ones):**

| Hook | Target | Output / action |
|---|---|---|
| 23 | `ArchiveFS::FindRecord` | name lookups → `mods\archive_lookups.log` |
| 24 | `ArchiveFS::Open` (RVA `0x12CE7C0`) | mod reads → `mods\mod_reads.log`; caveat: size column reads `loc+0x10` but the engine uses `loc+4` at `0x12D1378` (offset/archive/sub columns correct; `pkg=` is hex, so `pkg=15` means package 21) |
| 25, 26 | `MessageBox` / `ShowReadDataErrorDialog` | → `mods\error_trace.log` (big dump) |
| 28 | null object id tracer | → `error_trace.log` |
| 29 | resource finalize ring | flushed into `crash_trace.log` |
| 30 | D3D12 `CreateGraphicsPipelineState` failures | → `pso_failures.log` |
| 31 | C++ throw ring | → `error_trace.log` |
| 32 | zone iteration probe | → `zone_probe.log` |
| 33 | zone descriptor guard | treats `D00FD00FD00FD00F` zone tables as null |
| 34 | entity completion RVA `0x13B74C0` | null-entity guard → `entity_miss.log` |
| 35 | collection walker RVA `0x1586F00` | points `this+8` at zeroed scratch → `collection_guard.log` |

- **Diagnostic plan:** hook `0x15B354A` and log `[r14], [r14+4], [r14+8], [r14+0x10], [rbx+8], [rbx+0x18], [rbx+0x20]` to `mods\read_status.log` to get the status code plus the request object (archive/offset/size). Correlate with the last `mod_reads.log` entry.
- **Candidate causes of read failure:** the blob's CDRM stream rejected (compare header/chunk table with a vanilla resource of the same type: 256 KB zlib chunks, flags 2, padded to 16); or the record's declared `body_size`/`ref_size`/streaming address disagree with the payload.
- **Ground rules:** never delete files (move them to a dated disabled folder); extract only needed files, never the whole 45 GB PS4 package; launch the game yourself and read the logs; one change per test launch, recorded in a test log.

### 48.6 The `World::AcquireEntity(21224, true)` crash

- After selecting Spider-Man, the game crashed at `avengers.exe+0x13B7412` (`mov rdx, [rbx+0x10]`, `rbx == 0`) inside `World::AcquireEntity` (entry `0x13B7200`, map object `[0x347D7B0]`, nodes `{next, id, value}`). Failing id `0x52E8` = **21224**.
- The two type-14 records 21224 and 21225 (`wp_spiderman_animated_web_right`/`_left` DRMs) were **not** the fix: the PC set owns no type-14 21224 at all (the id exists as type 2, type 5, type 17, type 7 sub-109, never type 14); the fault happens **after** `0x15B1650` already produced a handle for the id, so the resource was found — the registry lookup is what fails. Removing the declarations cannot make that lookup succeed, and no payload in the archive references `(14, 21224)` or `(14, 21225)`. The archive was restored byte-for-byte from `.before_retire_decls`.
- **Fix in place:** hook 34 guards the completion call at RVA `0x13B74C0` when the entity is null (`entity_miss.log`).

### 48.7 Story lab and offline unlocks

- **Story movies:** the story-mode movie pack folder under `game/bin` uses a ROT13-obfuscated name (`Cnpx_Fcvqrezna` = `Pack_SpiderMan`); movie files inside follow the same pattern (`Fcvqrl_…` = `Spidey_…`). The lab tests four states with `select-test.sh baseline|movies|alias|mod-off`: baseline archive, story-movies symlinked in, `story-alias.tiger` alias layer, and the mod disabled. Archives ship with `archives.sha256` verification; switching requires the game closed.
- **Offline save unlocks:** offline save edits unlocked Spider-Man's nameplates, emotes, outfits and some XP; keep backup copies of the saves used for these tests.
- **Current port limitations:** story-mode integration is still experimental (alias/movie lab), web ribbons are incomplete, and some failures are handled by DLL guards rather than data fixes. The port's long-term intent is Spider-Man in his own slot with a clean roster-row implementation, not a replace-hero mod.

# Part V — Tools and how to use them

## 49. The research readers (the research reader)

**FACT (offline).** The research toolkit (`avre`) is a read-only Python toolkit that reads the PC game directly. Its only evidence sources are the game bytes and the raw Ghidra decompilation. It has no dependency on the SDK or VISION. It is a companion research tool; this chapter describes what it does so the byte checks in this document can be repeated with any reader.

| Component | What it does |
|---|---|
| Mount discovery | Finds `.nfo`/`.tiger` mounts and opens a DRM or any section |
| DRM reader | Parses the v22 manifest: sections, identities, locations, ref/body sizes, decompressed offsets, subtype accessor |
| Relocation reader/writer | Reads and writes all 7 fixup kinds (c0, c1, c5, c6, c3, c4, c2); round-trips 37,001 blobs |
| `.nfo` reader | Archive descriptors (steamID gate, order, de-duplicate, mount index) |
| TIGER reader | Header, record table, name hash, part/stream/offset/size |
| TIGER cipher reader | Sector cipher and key list (`dlcindex` key lookup) |
| CDRM reader | Header, block descriptors, `NEXT` chain |
| Typed view | Relocated typed view over a DTP body: internal pointers, external refs, optional refs, value fixups, hex dump |
| Hashes | FNV, component name hashes, prefixed ids |
| Roster reader | GPCD roster parser: records, fields, variants, strings |
| Hero chain reader | Roster → variant → zone → hub → named components |
| Move reader | MeleeMove table and record parser: names, arrays, timeline records |
| Behavior helpers | State selection, transitions, events, timeline helpers |
| Statecontrol reader | Definitions (0x80), transitions (0x38), descriptors (0x18) |
| PE/VA helpers | Maps file offsets, RVAs, and virtual addresses in `avengers.exe` |

Rules for use: evidence first; never overwrite a historical census; no edits to game installs or saves; read the raw decompilation and the executable directly (a call-graph index misses indirect calls). The reader has 24 unit tests (archive, behavior, hero, moves, `.nfo`, relocation, roster) that last ran in about 17 seconds.

## 50. The character SDK (the character SDK)

**FACT (offline).** The character SDK is the builder side of the research. It takes a JSON hero spec and a moveset JSON, clones stock data for every referenced resource, and emits an installable set of `.nfo`/`.tiger` packages.

### 50.1 What it builds

- **Hero identity and roster:** appends or edits a 0x248-byte roster row, allocates hero numbers and ids, and publishes merged tables from the top package of a set.
- **Moves:** move table builder (record clones, timelines, condition records, damage clones), timeline events, combo chains, moveset profiles.
- **State graphs and animation:** state graph builder (machines, states, transitions, edges, leaf nodes), AnimLib/bank entries, animated layer slots, statecontrol definitions and selectors.
- **Combat assets:** projectile and projectile-response clones, private FX objects and FX recolours, PowerMeter clones, skill/trait data.
- **Assets:** mesh, rig and wardrobe pipeline (outfit entries, meshes, materials, textures), body building.
- **Audio:** experimental FSB5 and SoundPlex builders (see §18.2 — no verified sound reference path yet).
- **Validators:** V1–V7 checks plus specialized checks for graphs, load order, moves, movesets, DTP order, and archive/manifest consistency.

### 50.2 Rule set and usage

The SDK enforces 25 rules. The most important are listed in §47.3. Typical commands:

```bash
# build one or more heroes into an output directory
python -m sdk.universal build-roster <spec.json>... --out <out-dir>

# audit compiled moves
python -m sdk.universal audit-moves <out-dir>/<hero>

# make one timing variant (one follow-up window changed)
python -m sdk.universal timing-variant <out-dir>/<hero> <move-name> 15 --out <dir>
```

How to use a build:

- Build a set as a unit. Only the highest-numbered package member publishes the shared hero, gear, perk, outfit, catalog, and zone tables; each member ships its own assets.
- Install every package directory listed in the set's roster file together. Do not mix members from different sets.
- Set `hero_id_seed` explicitly on one spec if you need to keep an older build's identity (older builds shared the same seed and cannot both keep it).
- The compiler assigns object numbers in package order. Changing ids invalidates assumptions about existing progress.
- Archive checks cannot prove live behavior or save compatibility. Compare in-game with a controller and video: hit/miss, trigger order, dodge timing, hero switching, and restarts.
- `CombatReference` is an **offline model** of expected controls and combo timing. It does not run in the game.

## 51. VISION

VISION (`avtool`) is the public asset toolkit for the PC game: **https://github.com/HiBlakkes/VISION**.

It is a Python library, CLI, and GUI that reads encrypted `.tiger` archives directly, browses asset sets (`base`, `update1`, `update2`, `mods`), previews textures, models, and materials, and imports or exports assets (DDS/PNG/TGA, glTF/OBJ/FBX, JSON). It is the quickest way to open the files described in this document.

- **Archive layer:** TIGER archives, the TIGER sector cipher, CDRM streams, DRM manifests, DTP tables, VFS and mount handling, mod stack.
- **Format layer:** models/Nesh, textures, animation clips, skeletons, materials, FSB5 audio, DXBC shaders, relocation, blend shapes, localized strings, names.
- **Export and modding:** raw dumps, format export, mod packaging, and workshop/outfit tooling.
- **Front ends:** command line (`avtool`) and GUI (`avtool-gui`).

Running from source:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[gui]"

avtool --help
avtool-gui
```

The VISION code is published for viewing and contributions (see its LICENSE: source-available, all rights reserved). VISION is a reader/writer toolkit and does not claim executable-level proof. Use this document and the function addresses in §57 when you need to know *why* a byte has a given meaning.

## 52. The runtime host (the runtime host)

**FACT (offline / trace).** The runtime architecture is described in §47.5. This chapter lists the parts and the verified state of the Wasp build. The host is a companion toolkit and is not required to read this document.

| Part | Role |
|---|---|
| `winmm.dll` proxy host | Loads with the game, exports all 28 `winmm` functions, forwards to system winmm, hosts plugins (`WINEDLLOVERRIDES="winmm=n,b"` under Proton) |
| Hook framework | Hooks the local-player provider, move start, state requests, hit registry, damage, meter, scale setter, and camera paths; 15 hook prologues are checked at load |
| Plugin ABI (v1/v2) | Observer and simulation plugins: `avline_version`, `avline_dispatch`, optional `avline_simulate`, `avline_aura`; hot swap by changing the module name in `mods/plugins/avline.observe`; distinct DLL names per revision |
| Telemetry | JSONL rows to `avline_observe.jsonl` in the working directory |
| Bridge (C++) | Plugin API, hero identity v2, flight/despawn logic, MinGW build |
| Deploy and rollback | Install/rollback from a verified save/archive snapshot; refuses to overwrite unexpected changes; rollback leaves current saves alone |
| Offline checks | Build, cross-compile, native Linux logic tests, Wine fixtures, replay, reload, aura, world fixtures, 15 hook checks |
| PCD codec | PCD UI texture format: header `0x0003C1CD` (40 bytes), BC1 fmt `0x45`, BC3 fmt `0x4A`; UI override archive example: dlcindex 12, 92,976 B, sections 2639911/2639890 |
| Combo-chain simulation | Models the Workshop pick/string rules; 11 captured tables match the kit data, 6,637 keys, 137 observed starts |

Wasp state in the host build:

- Installed layers: 54 core, 55 classic costume, 56 HUD, 57 nest, 58 amber, 59 arc, 60/61 widow (`Widow03` costume), 64 Prism (4-colour banks), 69 `janet_encounter`, 70 `janet_nest_skill`, 71 `janet_heroic_skills`, 72 `janet_giant_impact`. Active `janet_flight` comes from package 72; the roster table comes from 71.
- Plugin `mods/plugins/janet_widowhover.dll`; observer `janet_widowhover 669 1308622848 13054913`.
- Pym role/state wiring (offline): 8 local cores 13111540–13111547, 8 objects 22022–22029, DRM names `pr_wasp_pym_<role>_<state>`, chosen by the plugin's role table and `OnAssaultStart`; environment switches `AVLINE_PYM_ROLE` / `AVLINE_PYM_STATE`; replay `AVLINE_REPLAY_BIRTH`; 454/454 verifier checks pass; the check script PASS. Live game: OPEN.
- Skills: Wasp skill tree through GPCD row + `globaltraitdata` costs (1140227); camera scaling hooks `0x1A5B9C0` and `FUN_141A68BB0`; Giant 3×–50× (≈120 s at 3× to 15 s at 50×); scale setter RVA `0x1B109C0`; Prism FX package 64; Live Maker v2 schema (42 move slots, 6 forms).

## 53. Character Workshop and Character Studio

**FACT (offline).**

- **Character Workshop** is the authoring application and creator toolkit: hero packages, merged rosters, FX packs, Live Maker data deployment, combo library, FX lab, skill book, seams, encounter tools, preview engine.
- **Character Studio** is the web UI and CLI front end for the same workflow: build, monitor, and play-test a hero.
- **Workshop distribution analysis:** a third-party Workshop catalog documents **732 behavior-graph node types** and which effects each package uses — useful for custom moves. It has **no custom moveset builder**; it mostly recolours effects, changes numbers, and borrows existing abilities. Its File/DTP work aligns with the formats here: 23 selected packages matched catalog section length, graph count, and node count (326 graphs, 52,138 nodes), and 6,637 move keys matched by slot across 11 captured hero tables.
- **In-game captures:** per-hero move tables and keys, roster captures, object lists, observed move starts, and workshop findings. They resolve variants by hero and slot (e.g. ground moves 512/526/528 share a key; air 513/527/529 share a key; only 528 was observed in the Full Assault trace).

## 54. Independent notes: weapons, FX, heroics, and progression

**FACT (offline).** Earlier independent research produced its own format notes and tests. The sections it covers in most depth are:

- Weapons, projectiles, and `projectileresponse`; FX (`fxeventhandler`, `fxtarget`, attachment, `soundskeletal`, `materialswap`).
- Powder meter, heroics, and traversal.
- Progression and save framing (AES-128 + CRC-64, profile JSON schema).
- Variants/appearance; localization (type-17 cipher); sound/audio/dialogue; components; HUD meter UI.
- Cross-topic open questions.

It includes **6 test suites with 86 tests** (last recorded pass) covering the archive readers, moves, and related logic. Where these older notes disagree with this document, this document wins: its claims are checked against the executable and the shipped bytes, and older field names or packing readings may be superseded. The corrected positions are listed in §60.2.

## 55. Decompilation corpus and side experiments

### 55.1 Decompilation

- The raw Ghidra decompilation of `avengers.exe` covers about **100,021 functions** (659 MB of C). Raw C is the evidence source; an index is only a locator.
- A function and call-edge index exists for lookup, but it misses indirect calls. Follow virtual calls by vtable: constructor, vtable address, slot, target.
- Decompilation sets exist for specific topics (condition evaluation, clip decode, component users) alongside helper scripts for dumping components, handler tables, globals, layout, and constants.
- For a new format question, read the function named in §57 first, then follow xrefs in the raw C.

### 55.2 Side experiments

- **Spider-Man story-mode lab:** the story movie pack folder under `game/bin` uses a ROT13-obfuscated name (`Cnpx_Fcvqrezna` = `Pack_SpiderMan`); movie files inside follow the same pattern (`Fcvqrl_…` = `Spidey_…`). The lab tests four states: baseline archive, story-movies present, `story-alias.tiger` alias layer, and mod disabled. Switching requires the game closed.
- **Offline save backups:** copies of the saves used by the port's offline unlock tests.
- **Prototype game environment:** a standalone C prototype for hero/gameplay logic experiments. It is not part of the shipped game.

## 56. Tests and validation inventory

Results recorded while the work was done. Re-run any check before relying on it for a release.

| Suite | What it checks | Last recorded result |
|---|---|---|
| Research reader unit tests | Archive, behavior, hero, moves, `.nfo`, relocation, roster | 24 tests pass (~17 s) |
| Independent notes tests | Archive readers, moves, related logic | 86 tests in six suites pass |
| Character SDK tests | Roster, rules, state graphs, moveset, timelines, universal rounds 5–8, v3/v4, VFX, audio, native roster | Pass |
| Runtime host checks | Build, cross-compile, logic and fixture tests, 15 hook prologue checks | Pass |
| Build audits | Static checks of compiled archives, moves, timing variants; the combat audit | Static only; does not prove live behavior |
| Offline receipts | Pack and verify reports for skills, FX packs, hero builds | Offline pass records |
| Spider-Man port checks | Archive hash checks and the Windows-side test log | One change per launch |

Limits that all tests share: archive checks and parsers cannot prove controller feel, animation fit, contact quality, hit counts, save compatibility, stability, or multiplayer behavior. Those need live tests with synchronized controller and gameplay video, repeated after hero switches and restarts.

## 57. Executable address index

Addresses are for the Steam PC build 2.8.2 (`avengers.exe`, image base `0x140000000`). "FUN_…" names are Ghidra's; "RVA" values are relative offsets from the image base. Addresses can shift on other game builds; re-verify with the PE reader and the raw decompilation before reuse. Most entries are verified against the executable and shipped data; addresses come from the raw decompilation.

### 57.1 Archive, loader, and mods

| Address / RVA | Role |
|---|---|
| RVA `0x15ABEC0` | **`FUN_1415abec0`: relocation applier at load** (the port brief's `0x15A9240` is a different number; confirm before reuse) |
| RVA `0x12CE7C0` | `ArchiveFS::Open` |
| RVA `0x12D1378` | Engine location size read (`loc+4`) |
| `0x15B354A` | Read status callback (log `[r14], [r14+4], [r14+8], [r14+0x10], [rbx+8], [rbx+0x18], [rbx+0x20]`) |
| `0x15B1650` | Resource request → handle |
| `0x15AD610` | Request callback/arg used by the request path |
| `0x13B7200` | `World::AcquireEntity` entry |
| `0x13B74C0` | Entity completion call (port hook 34 null guard) |
| `0x13B7412` | Crash site in `AcquireEntity` when registry result is null |
| RVA `0x1586F00` | Collection walker (port hook 35) |
| `0x347D7B0` | World entity map object (buckets, count, bucket count) |
| `0x142A58040` | Wrapped key material (default0/default1) |
| `0x142A58150` | Key set for archive id 10 |
| `0x142A58BB0` | Master key state |
| `DAT_142A58410` | Permutation table for cipher variant 1 swaps |

### 57.2 Input and statecontrol

| Address | Role |
|---|---|
| `FUN_141f99bf0` | Logical-action provider entry (D1) |
| `FUN_14167610` | Action remaps |
| `FUN_14139bb50` | Action arbitration |
| `FUN_1413cfcb0`, `FUN_1413cfe70` | Virtual action buffer writes (`+0x18` write, `+0x20` read) |
| `FUN_1413a76a0` | Active input provider choice/resolution |
| `FUN_141e0a870` | Action filter |
| `FUN_142004450`, `FUN_141ffe5c0`, `FUN_141ffe490`, `FUN_141ffe340`, `FUN_142001080`, `FUN_141fff630` | Statecontrol transition evaluation loop (D2) |
| `FUN_1420014b0`, `FUN_142000dd0`, `FUN_1420047f0` | Condition factories |
| `FUN_141899080`, `FUN_14209b560` | Condition type `0x1C` evaluation |
| `FUN_14121cec0` | Read a graph variable (`DAT_144d97b00` for 0x1C) |
| `FUN_141dc4300` | Moveset profile reader (D3) |
| `FUN_1410422a0` | Character class reader |
| `FUN_14175f2d0` | Player data reader |
| `FUN_142077c20` | Move eligibility check |
| `FUN_142060390`, `FUN_142077e60` | Move selection |

### 57.3 Animation, state graph, and banks

| Address | Role |
|---|---|
| `FUN_141216f90` | Animation layer initialisation from `animated` slot |
| `FUN_141232550` | Layer eager-load check |
| `FUN_14122f210` → `FUN_14122f270` | Layer-selection scan (hosted kind `0x16`) |
| `FUN_14122d500` → `FUN_14122d700` | Layer spawn/selection |
| `FUN_141225000` → `FUN_141223e20` → `FUN_141224dc0` | State graph node-type dispatch |
| `FUN_141021ea0` → `FUN_141237f80` | Registers node type hash `0x503A1A1A` = `"Fragment"` |
| `FUN_1411ecb30` → `FUN_1411f0140` | Fragment node factory (`cdc::AnimFragmentNode`, gets context; bank = `*(u32*)ctx`) |
| `FUN_1412173d0` | Store context at Fragment node `+0x10` |
| `FUN_141216f90`, `FUN_141232550` | Root-context fill from `animated` (kind 0/1/2; eager hosted roots) |
| `FUN_14122daa0` → `FUN_14122cc80` | Bank entry lookup → clip pointer |
| `FUN_1412f7440` | Fill `DAT_1432b58f0[clip_id]` on clip load |
| `FUN_1412f7560`, `FUN_1415b0d30`, `FUN_1415b7180` | AnimLib/bank init (one-shot resident check) |
| `FUN_141205ff0`, `FUN_141206270`, `FUN_1411f88c0` | Clip decode dispatch by `+0xB3` (single-frame path) |
| `FUN_141209030` → `FUN_1412266a0`, `FUN_1412095c0` | Keyframe clip decoder / single-frame |
| `FUN_1411ff1f0` → `FUN_1411fe950` + `FUN_1412285a0` → `FUN_141227a30`, `FUN_1411ff740` | Batch clip decoder / single-frame |
| `FUN_141232f10` | State-dependent animation time scale |
| `FUN_1411f38c0` | Clip duration computation |
| `FUN_1411f9400` | Runtime bone mapping for clip sampling |
| `FUN_14121bf00` | Skip unmapped bone (`0xFFFF`) |
| `FUN_1411f4d30` | Root-motion/delta handling (`+0x42`) |
| `FUN_141f59460` | `AGPlayerAnimGraphSetCustomMovesetHost` |
| `FUN_141f5bdb0`, `FUN_141f778c0`, `FUN_141f77170`, `FUN_141f77a40` | Timeline opcode `0x16`/case `0x3E9` custom host resolution |

### 57.4 Moves, damage, scale, spawn, FX, camera, local player

| Address | Role |
|---|---|
| `FUN_141e57e20` | MeleeMove timeline executor |
| `FUN_141de0cc0`, `FUN_141e83170`, `FUN_141e54040`, `FUN_141e52f40`, `FUN_141e7d3a0` | Timeline/event and combo-state readers (M2) |
| `FUN_141a95730` | DamageInfo consumer |
| `FUN_14103e2b0`, `FUN_141757bb0`, `FUN_14179f550`, `FUN_141b109c0`, `FUN_1419420b0` | Uniform scale system (G1) |
| RVA `0x1694830` | `BirthObjectInstanceImmediately` |
| `FUN_1416948a0` | Birth helper (clamps `req+0x118`; dereferences `obj+0xC8`) |
| `FUN_141ef4750` | Birth cleanup helper |
| RVA `0x16C3B60` | Slot teardown `FUN_1416c3b60` (slot ptr `&DAT_1438e6850 + idx*0x140`) |
| RVA `0x169F570` | Pool-return `FUN_14169f570` |
| RVA `0x16C0FD0` | Manager sweep `FUN_1416c0fd0` (calls teardown per live slot) |
| RVA `0x1699200` | Handle sweep `FUN_141699200` |
| RVA `0x169CCC0` | Allocator `FUN_14169ccc0` |
| `FUN_1417e31d0` | `ProjectileLaunchNode` constructor |
| `FUN_1417e33e0` | `SetParamsNode` |
| `FUN_141ee6830`, `FUN_141ee63c0` | Projectile runtime tick (pool stride 0x3FC0, capacity 0x180) |
| `FUN_141eeafc0` | Projectile collision sweep |
| `FUN_141e05520` | Spawn request setup reference |
| RVA `0x168B4A0` | Spawn `initFn` |
| RVA `0x16CC070` | Spawn `refreshFn` |
| RVA `0x16CF8D0`, `0x16CF8E0` | Spawn `setPos`, `setRot` |
| RVA `0x169516E` | Crash when `req+0x118` setup is wrong (`+0xC8` null) |
| RVA `0x1B109C0` | `SetUniformScaleFn` (also called with `0x1B109C0` from logic) |
| `FUN_141576bf0` | `FXFXAPlay` |
| RVA `0x1A5B9C0` | `ExplorationCameraController` |
| `FUN_141A68BB0` | `AimCameraController` |
| RVA `0x22F2070` | Virtual outfit equip |
| RVA `0x233E820` | Roster selection slot 52 (preview only) |
| RVA `0x2A9EC68` | `AGInstance1stLocalPlayerNode` vtable |
| `0x1797890` → `0x1D8F960` | Local-player node slot 1 path |
| RVA `0x4DE1E70`, `+0x620`, `+0x3490` | Local-player data path pointers |
| RVA `0x321D98C` | Local-player component index |
| `0x1A99EB0` | Active selector index (AvLine read) |
| `0x1E7C720` | Move-start hook (AvLine; build notes) |
| `0x1DD4F90` | Hit registry (AvLine read) |

### 57.5 Important data globals

| Global | Meaning |
|---|---|
| `DAT_14321df90` | Loaded animation bank registry |
| `DAT_1432b58f0` | Loaded clip pointer array indexed by clip id |
| `DAT_1433e0b60` | Clip residency indicators (bank-init one-shot check) |
| `DAT_144d97b00` | State-graph variable compared by condition 0x1C |
| `DAT_144d96e18` | Runtime roster table (`+0x08` records, stride 0x248, `+0x10` u8 count) |
| `DAT_144d970d4` | Main thread id (birth affinity check) |
| `DAT_1438e6850` | Object instance identity table (stride 0x140, capacity 40,000) |

## 58. Hash, key, and constant reference

| Constant | Value | Use |
|---|---|---|
| TIGER magic | `TAFS` at file `0x3C` | TIGER header |
| TIGER version | 8 | PC TIGER |
| TIGER header size | `0x3C`; locale entry `0x18`; record `0x18` | TIGER layout |
| TIGER record hash | FNV-1a-64 of lowercased path | Name lookup |
| TIGER record sub/stream | `(part << 6) OR stream`, main stream = `-1` | Part/stream select |
| Platform tag | `pcx64-w` | PC TIGER |
| TIGER sector size | `0x800` bytes | Sector cipher |
| Sector seed | `(part << 32) OR offset` | Sector cipher |
| Cipher variant 1 table | `DAT_142A58410` | Two byte swaps |
| CDRM descriptor | `u32 a` with `type = a & 0xF`, `sub = (a >> 4) & 0xF`, `usize = a >> 8`; `u32 csize` (16-byte header `CDRM`, 8-byte descriptors; `NEXT` chain) | Block table |
| CDRM block types | 0/1 stored, 2 zlib, 3 zstd | Decompression |
| Blob trailer | pad to 16 + `NEXT` + `10 00 00 00` + `01..08` | Stream chain |
| DRM version | `0x16` (22) | Manifest header |
| DRM header | 7 × u32 | Manifest header |
| DRM identity entry | `0x20` bytes; type at `+4` | Section table |
| DRM location entry | `0x18` bytes | Section location |
| Reloc entry order | c0, c1, c5, c6, c3, c4, c2 | Relocation blob |
| Reloc padding | 16 bytes, `0xCC` in vanilla | Table padding |
| DTP subtype | `(packed >> 1) & 127` | DTP type |
| LocalString cipher | `^0xC9, -0x21, rotr 3, -0x7D, ^0x1F, -0x7B` (mod 256) | Type-17 strings |
| FX event id | `prefixed_id("FxEvent", name)` | FX names |
| DLC licence id | `prefixed_id("dlc", "DLC_Hero_<Name>")` | Roster licence |
| Locale bits | English 0 … Czech 15; ultra `0x20000000`; neutral `0xFFFFFFFF` | Locale masks |
| Move timeline event | `0x68` bytes; frame = 1/30 s | MeleeMove timelines |
| Clip ms/frame | `100` in vanilla; engine clock 3000 ticks/s | Type-2 clip timing |
| Damage classes | light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108` | 7:80 `+0x8C` |
| Fragment node type | `0x503A1A1A` = `"Fragment"` | 7:106 node |
| Condition types seen | `0x02, 0x03, 0x04, 0x1C, 0x26` | Graph conditions |
| Component keys (hashes) | `fxeventhandler 0xbac5a9aa`, `fxtarget 0xd405b931`, `projectile 0x190d65dd`, `powermeter 0x038630d1` | Hub components |
| Roster record | `0x248` bytes; 13 vanilla rows, 14 with Wasp | GPCD `7:1133877` |
| Variant entry | `0xB8` bytes; zone id u16 at `+0x08` | Roster variants |
| AppearanceOutfitEntry | `0x1C` bytes | Wardrobe |
| Skeleton bone | `0x60` bytes: offset `+0x00`, matrix `+0x10`, rest pos `+0x40`, parent `+0x50`; header maps `+0x88/+0x90`, id arrays `+0x30/+0x40` | Subtype 105 |
| State graph machine | `0x20`; state `0x88`; transition `0x70`; cond group `0x10`; cond `0x30`; edge `0x0A` | 7:106 |
| AnimLib | header `0x28`; entry `0x20` | Type 15 |
| Animated layer slot | `0x10`; bank id at `+0x08`; eager flag `+0x0C` | Animated comp |
| Layer selection record | `0x38`; host id u16 `+0x00`; kind `+0x02`; key `+0x10` | Animated comp `+0x70` |
| Bank entry | stride `0x20`: clip id `+0x00`, runtime id `+0x04` (`−1` on disk; resolved or `0xFFFFFFFF`), event list `+0x08`, flags `+0x18` | AnimLib/bank |
| MeleeMove record | `0x428` bytes; event ptr `+0x08`; parent `+0x10`; FX key `+0x24`; damage ref `+0x3C`; condition-0x1C key `+0x168`; name `+0x180`; previous list `+0x248`; group `+0x3DC` | 7:109 |
| DamageInfo | body 800–884 B; fields `+0x08, +0x0C, +0x1C, +0x78, +0x8C` (`+0x110` element is a guess); 10 slot-6 fixups at `+0x178+0x1C·k` | Subtype 80 |
| FSB5 offset | `+0x14` in type 6 | FSB5 wrapper |
| Nesh | magic `Nesh`; see §21.2 for header/chunk layout (corrected: header `0x130`; mesh header `0x78`; part `0x70`) | Subtype 27 |
| Texture header | magic `0xC1CD`; header `0x28`; DXGI = engine format + 3 | Type 5 |
| Material | `DtaM` at `+0x94`; passes `+0x118`; texture entry `0x18` (24 B) | Type 10 |
| Save | AES-128; salt `25 E2 E3 53 51 54 76 9D` + 8-byte seed; `CryptDeriveKey 0x6801`; CRC-64 trailer (8 B); `0xDEADBEEF`; max `0x1000000` | Saves |
| Hero numbers free | `0x05, 0x08, 0x09, 0x0A, 0x0C`; `0x0E` hangs | Roster |
| Game IDs | Arch 1 base, 10 update1, 11 update2, 20 Spider-Man port, 21 `spidey_on_kate`, 120 Cyclops workshop, 255 Workshop merged | Archives |
| Key DTP IDs | Roster `7:1133877`; globaltraitdata `7:1140227`; input `7:1127155`; localization `7:91385`; Iron Man PowerMeter `7:250811` | Global tables |

## 59. Per-hero data reference

All numbers come from the hero, skeleton, move, and roster censuses and the Wasp spec. Component-level ids (meleemove, animated, statecontrol, movesetprofile, powermeter, character) are in §30.1.

| Hero | Hero id | Roster index | Zone | Hub | Skeleton | Bones | n / id40 / swaps | Model ref (DNADB) | Move records |
|---|---|---:|---:|---:|---:|---:|---|---|---:|
| AV1_Hulk | `0x0D262394` | 0 | 2277 | 1184399 | 1184439 | 667 | 580 / 388 / 67 | 1184443 | 652 |
| AV1_Widow | `0x30704805` | 1 | 2279 | 1161503 | 1161273 | 430 | 417 / 209 / 40 | 1161277 | 593 |
| AV1_Ironman | `0x9EE0AD90` | 2 | 2278 | 1185092 | 1184982 | 328 | 328 / 342 / 17 | 1184985 | 635 |
| AV1_CaptainAmerica | `0x0FE58BCE` | 3 | 2281 | 1173567 | 1173452 | 492 | 492 / 453 / 37 | 1173455 | 555 |
| AV1_Thor | `0x3167DC0E` | 4 | 2280 | 1172573 | 1172576 | 407 | 407 / 187 / 35 | 1172579 | 550 |
| AV1_Kamala_Khan | `0xC6EC1541` | 5 | 2276 | 1175483 | 1175465 | 647 | 565 / 504 / 23 | 1175469 | 603 |
| AV1_Hulkbuster | `0xB1BF6ADD` | 6 | 821 | 2643341 | 2640957 | 260 | 260 / 0 / 39 | 3534801 | 527 |
| AV1_KateBishop | `0x2DA4FF48` | 7 | 2992 | 2719495 | 2719473 | 446 | 411 / 187 / 38 | 2719477 | 599 |
| AV1_Hawkeye | `0x7A088835` | 8 | 5781 | 2720140 | 1937774 | 417 | 417 / 190 / 30 | 1937777 | 581 |
| AV1_Black_Panther | `0x6398030A` | 9 | 5782 | 2717720 | 3840359 | 428 | 428 / 211 / 29 | 3840362 | 715 |
| AV1_SpiderMan (port) | `0xB6525ABD` | 10 | 17204 | 4070160 | 4070690 | 502 | 502 / 0 / 30 | 4074726 | 581 |
| AV1_Jane_Foster | `0xE043F72F` | 11 | 21714 | 3895981 | 3899422 | 409 | 409 / 0 / 39 | 3899425 | 553 |
| AV1_WinterSoldier | `0x2242DC4F` | 12 | 9005 | 2720252 | 2718943 | 424 | 424 / 0 / 29 | 2718946 | 601 |

Rest-pose heights (max Z): Hulk 283.46, Widow 168.47, Iron Man 180.00, Captain America 182.72, Thor 183.15, Kamala 169.21, Hulkbuster 353.69, Kate 167.86, Hawkeye 181.62, Black Panther 182.00, Spider-Man 181.18, Jane Foster 167.18, Winter Soldier 181.85. `Model ref` lists the **type-12 DNA database ids**, not meshes. For Wasp, the port, and the newer heroes, the roster index is the PC record index; Spider-Man's record already exists in vanilla PC (index 10) and only becomes playable through the port's 14-byte patch.

- **Wasp (custom):** installed layers 54, 55, 56, 57, 58, 59, 60, 61, 64, 69, 70, 71, 72; hero ID `1599128512` (`0x5F50C3C0`), hero number `0x08`, **roster index 13** in the active 14-row table, object 21984, DRM `janet_flight`; Iron Man shell hub; private bank 13052823 (1,094 rows in Widow02), move table 13054398 / final 13108782 (642 records), slot 635 key 1308622848, PowerMeter clone `7:13111504`, core `7:13106982`, body mesh `charactermesh__kate_bishop__bodysuit__body__body__version02`. Pym role/state wiring: local cores 13111540–13111547, objects 22022–22029 (offline verified; live OPEN). UI puppet identity issues: objects 21985–21987 base zone 2278 instead of 21984; components 13054828, 13054904, 13054908.
- **Move counts by type:** every hero table has 4 switches; category breakdown (records, groups, templates, moves, with damage) is in §35.3 and the data census.
- **Spider-Man** hub and components are in §30.1; his archive is package 20 (`spiderman.drm`).

## 60. Open questions and retired claims

### 60.1 Open questions

**Input and state (D1–D3, M1–M2)**

- D1: full physical source → logical action table (119 distinct action arguments; action 198 unnamed as a button). Held/press/release/repeat and same-tick semantics; user remapping.
- D2: 584 unlinked rows of 4,815 candidate transitions; cache invalidation; target selection; complete routes for ground/air/dodge/counter/ranged/heroic per hero.
- D3: moveset-profile modifier ordering, activation, removal; role of live fields `+0x120` and `+0x870`; contrast cases Kamala forms, Winter Soldier intrinsic, Iron Man flight.
- M1: `+0x60` operation types 1, 9, and 10 still have no traced reader; `+0x258` array contents; per-hero empty/populated counts for the resolved `+0x1C0`/`+0x248`/`+0x318` consumers.
- M2: full runtime meaning of timeline opcodes 0x16 (callback vs host-layer conflict, §36.4), 0x22/0x23 trait/IK use, 0x24/0x25, 0x27, 0x28; hit detection, miss, multi-hit, cancel, dodge, recovery, buffering, hit stop, target retention; exact live confirmation of merged-list tie order beyond 32.

**Animation and rigs (C1–C2, D4)**

- C2: remaining channel/compression cases (additive layers, masks, blends, nested/indirect tracks, root motion, event sync, missing tracks, interruption); retargeting details beyond the 34-bone core.
- D4: fragment properties beyond slot/loop/speed (root alignment, sync id, tri-state); why 7 hosted-root slots in Widow/Kate/Spider-Man resolve out of range, and why 19 Spider-Man clip ids have no type-2 section; live effect of the 8,974 empty (`0xFFFF`) corpus fragments.
- the research scripts unresolved animation tracks; the research scripts root/event timing.
- Facial RigLogic (subtype 126) and blend-shape authoring details; Enlighten (type 13) layout.

**Systems (E1–E2, F1–F4, G1)**

- E1: complete aimed shot, returning thrown weapon, sustained beam traces (Black Widow, Thor, Iron Man); outgoing creation vs projectileresponse; projectile component field meanings (speed/gravity/damage/lifetime are HYPOTHESIS; added launch/params nodes and runtime pool fields); a live native destructor call via `FUN_1416c3b60` / `FUN_14169f570` (RVAs known, not yet called from the bridge).
- E2: melee/ranged event → FX/sound/camera/vibration/hit reaction chain; which effects are presentation-only; cancellation on interruption.
- F1: full DamageInfo → result trace (overrides, hit volumes, team filters, target acquisition, damage scaling, status, stagger, armor, invulnerability, crits, repeated-hit suppression).
- F2: intrinsic/heroic/traversal lifecycle: gain, cost, depletion, cooldown, activation, form entry/exit, flight, landing, interruption; all slots; Hulkbuster separate object; Kamala form changes.
- F3: progression/persistence: skill tree, upgrades, gear, perks, stats, inventory, challenge tracking, unlocks, save serialization; ID widths, defaults, collisions, companion selection, mission loading.
- F4: variants → outfits, meshes, textures, materials, UI puppets/portraits/icons, names, strings, voice/audio; fallback behavior.
- G1: uniform scale effects on render, skeleton, physics capsule, hurt volumes, melee reach, targeting, projectiles, camera, navigation, replication; restoration on interruption/despawn.

**Archive, data, and identity**

- R1: launch ID `57f1e349`; subtype-40 lists 1965052, 1965113, 1964760; `FUN_141ac8a30` and `DAT_144d970b4` zonelist loading; reference-build differences.
- R2: any component key still unnamed after the component key census (`5d8eab4c`, `85f20169`, `6a8eda39`, `a254906e`, `672feed8`, Hulk-specific `f4b9876c`, `0cab14f1`); `dae0765f` is `buff`.
- Event list `7:19` per-type payloads (beyond types 0, 1, 2, 5; 32-byte sound header); DTP subtype 113 layout; subtype 124; subtype 121; type 3/4/8/16 details.
- UI: skill cards on screen (Wasp text+icons build exited code 5 after loading tips); loading-tips infinite-load cause; PCD UI texture format tail; HUD preview validation.
- Sound: the `7:19 → 7:113 → 7:13 → type 6` chain is not established (verified-format notes); what the 12 statecontrol-only type-6 ids do; what 7:13 kinds 0/6/7/8/9/13 mean; the FSB5 helper `sub_part=127` bug; audible confirmation for custom FSB5 banks.

**Custom heroes and runtime**

- Live PowerMeter/auto-arm gate for Wasp (offline passes 29 checks); live co-op local-vs-remote identity path; hook remap bounds live.
- **Wasp HERO ROSTER:** does the roster screen include the Wasp row (index 13) with availability passing, the name SID, and the card art; what the u64 mask cap of 64 means for sets; live behavior of the special gates (`+0x130/+0x131/+0x134`) and the session key4 list for mod rows.
- **Wasp UI puppet identity:** objects 21985/21986/21987 still name base zone 2278 (Iron Man) instead of 21984; roster row 13 identity/variants, outfit records 256/257, catalog nodes 2832/2847 use Iron Man Prototype strings/icons; package 55 adds zero type-17 strings; fix via VISION `newoutfits`/`new_string`/`_set_icons`/`icon_overrides`, new type-17 ids > 32541 avoiding 64600/64601.
- Pym physics clones and role/state wiring: offline verified (: 8 local cores 13111540–13111547, 8 objects 22022–22029, 454/454 checks, the check script PASS); **live game OPEN** (field semantics, spawn, collision, teardown).
- FX demo portability: rebuild closure from stock or owned resources (current manifest references dev packages 55, 57–61, 64, 67); Workshop import/merge verification of Wasp (readback rows after rebuild and after uninstall); FX allocator package-255 bug; skill warnings vs clean control.
- Save persistence for modded heroes; native form/camera/collision changes; Giant presentation callback has only run against a simulated body; wings, audio, HUD, skill UI, charge handling, movement, confirmed hits, Support protection, reload, release validation.
- Release: stinger action live check after restarting without Live Maker.

**Spider-Man port**

- Web ribbons: skinned variants; packaged web shader library; full end-to-end in-game web verification; Entry 10 dual-quaternion path.
- `World::AcquireEntity(21224)` root cause in hero/world data (currently handled by hook 34); read-status diagnostic (hook `0x15B354A`); manifest size/ref mismatches beyond the 8 assembled shader libs 323633–323640.
- Story-mode lab (alias layer/movies); clean roster-slot implementation vs Kate-bound route; offline save unlock validation; material slot limit on the classic body.

### 60.2 Retired claims (do not use)

| Retired claim | Correct position |
|---|---|
| "PC shader 292238 is not the interface PS4 163107 was compiled against" | Same program; the fitter's attribute maps were wrong. After deriving the map from 292238 and remapping `NORMAL0` streams, entries 0 and 8 match exactly (run 142) |
| "MeleeMove `+0x168` is a name hash / event key" | A stored 0x428-byte record has a **u32 default state-graph id** at `+0x168`; the live `meleemove` component's `+0x168` is a **u16 index**. The old handoff claim is retired |
| "e1 near-miss is caused by blend association" | Refuted: two real decode defects. "Waterfall theory" for e2 outputs refuted; "palette path is inert" too broad |
| "Shader skinning mismatch is a layout/permutation problem" | Root cause: skin weights flushed to zero as denormals (`attr1` never 255); integer transport fixed; palette mapping solved (cb1 header + t74) |
| "Removing the two type-14 21224/21225 records fixes the Spider-Man crash" | Wrong: crash happens after the resource handle exists; registry lookup fails. Archive restored byte-for-byte; hook 34 guards the null |
| "Each roster row must be 16-byte aligned" | Only the `REC + 8` tail block is 16-aligned; row 0 starts at body `+0x18`, and a 14-row table places the next row 8-off. The assert was wrong and removed |
| "`table_ok` `ref_size` must equal the exact sum of tables" | Two dead 8-byte entries of `0xCC` inside the ref region are harmless; shrinking `ref_size` is a no-op at best, a body-offset change at worst. Treat it as a strict check, not a format requirement |
| "New states A-pose because of `DTP.clone(align=8)` alignment" / "because of T0 transition ordering" / "because of OR-gate position" | Ruled out by tests 2G, 2H, 2I (all still A-posed). The fix was the Test 2J state/transition/entry change |
| "The outer burst ring is driven by MeleeMove timeline timing" | Retiming all 24 non-zero `heroic_g_emp` entries kept blast/electricity and the ring; it is not from those entries |
| "Add a `license` line to the `.nfo`" | Never: the game waits forever on a DLC entitlement |
| "`merge-roster` builds a working merged roster" | The old command only plans assignments; build a set with `build-roster` and install all packages together |
| "A resource blob can be appended to the archive end" | The stream requires 16-byte padding + `NEXT` tag and ascending `decomp_offset`; appending raw bytes gives "Error while reading game data." |
| "Shared effects are fine to edit for one hero" | Shared edits change stock heroes (Iron Man shots, Hulk rock). Use private copies under the hero's own ids |
| Hero ids from the early PS4 port brief (Spider-Man `0x51E2E44D`, Kate `0x75935F92`, Kamala `0x651BE799`, Hawkeye `0xDF4B43CE`, Black Panther `0xA0061A2A`, Jane `0x3BF2F5AC`, Winter Soldier `0x656E63F2`, Widow `0x642DC381`, Thor `0x2320EFE9`, Hulk `0xE626572D`) | Wrong for PC. Correct PC ids are in §29.2; only Iron Man, Captain America, and Hulkbuster matched |
| Roster record has an ownership mask at `+0x210?` and icon refs at `+0x218`, `+0x220..` | No such record fields. The ownership mask is a separate **u64 indexed by roster index** (owner `+0x340`, build `FUN_141dae330`, max 64 heroes). UI uses `+0x18` name SID, `+0xD8` card text, `+0x40/+0x48` card art |
| Vanilla PC roster has no Hulkbuster row; Wasp is at "native roster number 10" | Vanilla PC has **13 records**: indices 0–12 with Hulkbuster at 6 and Spider-Man at 10. The active Wasp install has **14 records** with Wasp at index 13 |
| `MeleeMove +0x168` is a name hash / default state-graph id | The stored record's `+0x168` is a u32 **condition-0x1C / animation key** (no `str_hash32` match; 227/257 used by a 0x1C condition); the live component's `+0x168` is a u16 index |
| The skeleton has a global bone id at bone `+0x30`; `id40` is a secondary id space | No such bone field. Bone record `+0x30` is not a global id; `+0x30`/`+0x40` in the skeleton **header** are pointers to u16 id arrays (`n30`, `n40`). Whether ids name the same bone across rigs is OPEN (verified-format notesC2) |
| Type 13 is a collision mesh | Type 13 is **Enlighten**; there is no collision-mesh section type |
| Sound chain `7:19 → 7:113 → 7:13 → type 6 FSB5` is proven | Not proven: no type-7 resource has a typed reference to type 6; earlier matches were id collisions; only 12 statecontrol slot-5 ids are unambiguous type-6 references (verified-format notes) |
| Opcodes 4 and 5 are both time windows; opcode 0x16 is a settled custom host layer | 4 opens a window, 5 closes it; 0x16 is traced as a callback in, conflicting with the earlier host-layer claim (OPEN) |
| Fragment node reads `bank_id` at node `+0x10` and `frag_idx` at props `+0`; machine `+0x18` is the initial state; root `+0x08` is always the machine | Node `+0x10` stores the **context**; bank = root entry override or `*(u32*)root`; slot is `u16` at props `+0`. Machine `+0x18` is unknown; root `+0x08` is a machine in only 15/34 Iron Man graphs (verified-format notes) |
| State graph fragment edit alone changes the animation; 7:19 lists are sorted by frame | Editing fragments 49/1060 alone did nothing on Wasp (real path runs through `animated` → character graph 13052822 → bank 13052823). `7:19` events are not sorted by frame in 1,274 lists |
| Relocation applier is RVA `0x15A9240` | The applier is `FUN_1415abec0`, RVA `0x15ABEC0`; the port brief's `0x15A9240` is a different number |
| The research reader has a separate DTP module | It does not; relocation form and typed views live in its relocation and view components |

## 61. How to verify and reproduce

Every byte layout in this document can be checked against a PC install of the game (Steam build 2.8.2). A reader and the addresses in §57 are enough for most checks.

1. **Look at the files.** Use VISION (https://github.com/HiBlakkes/VISION) to open `.tiger` archives, list assets, and preview or export textures, models, materials, and strings. Use its archive layer to walk `.nfo` → TIGER → CDRM → DRM → DTP as described in Part II.
2. **Check the code.** Decompile `avengers.exe` with Ghidra. The image base is `0x140000000`; §57 lists the functions and RVAs named in this document. Addresses can change on other builds — re-check before reuse. Verify a claim by finding the reader and the writer of the field, then following one real example to its consumer.
3. **Patch and build.** Follow §47.3–§47.4. Keep relocation fixups, same-manifest references, 16-byte stream padding and `NEXT` order, and the bank-init rule (§39.3). Use fresh ids for everything you change; never reuse a stock id for a private copy.
4. **Validate offline.** Run the checks in §56: parsers, relocation round-trip, manifest sizes, bank-init simulation, move rules. Passing does not prove the engine accepts the data, and it does not prove gameplay.
5. **Test in the game.** One change per launch. Record the launch (date, archive set, DLL build, result). Confirm with a controller and gameplay video. Re-test after hero switches and restarts, and with other mods installed.
6. **Mark the result.** Use the labels at the top of this document: FACT, FACT (offline), LIVE TRACE, PLAYER CONFIRMED, HYPOTHESIS, OPEN, RETIRED. If a claim turns out wrong, add it to §60.2 with the correction.

### 61.1 Contributing and publishing

1. Mark every claim. Retract mistakes with **RETIRED**.
2. Publish tools with sample commands and a test that passes on a clean game install. Do not include game data, saves, or personal data in public repositories.
3. Put new hero content under new ids and private copies; list every cross-reference in the same manifest; check the stream (`padding`, `NEXT`, `decomp_offset` order) and the bank-init one-shot rule.
4. Validate offline first, then test one change per game launch, then verify live with controller and gameplay video.
5. Report negative results and retired leads; they save other modders the same dead ends.
6. Share ids, hashes, and schemas as data (this document's tables) rather than redistributing proprietary files.

## 62. Glossary

| Term | Meaning |
|---|---|
| **TIGER / TAFS** | Archive container format (`.tiger`), version 8, magic at offset `0x3C` |
| **.nfo** | Text mount descriptor pairing with each `.tiger` file |
| **Package / archive id** | 16-bit archive number stored in `.nfo`, TIGER records, and DRM locations (1 base, 10/11 updates, 20 port, ≥12 mods) |
| **CDRM** | Compressed block container (stored/zlib/zstd blocks, 16-byte padding, `NEXT` chain) |
| **NEXT tag** | 16-byte blob trailer (`NEXT`, `10 00 00 00`, `01..08`) required by the stream loader |
| **DRM** | Manifest (`.drm`) listing a file's sections (type, id, hashes, size, ref size, locale) and locations (archive, offset, size, decompressed offset) |
| **Section** | One resource inside a manifest, addressed by `(type, id)` |
| **Relocation blob** | Table of load-time fixups (7 kinds c0–c6) at the start of a section or DTP |
| **External reference** | Zero-on-disk field resolved to another section `(type, id)` at load |
| **DTP** | Type-7 data table; subtype selects the layout (`(packed >> 1) & 127`) |
| **GPCD** | Global playable character data: roster DTP `7:1133877` (records `0x248`) |
| **Hub** | Hero object DTP subtype 114 with the component map (`key → sub-109 DTP`) |
| **Component** | Named sub-109 DTP attached to a hub (meleemove, animated, statecontrol, …) |
| **Variant / outfit** | Roster entry (`0xB8`) pointing at a zone; outfit entries `0x1C` in the wardrobe data |
| **Zone** | Type-14 section describing a world/hero area and its objects |
| **Nesh** | Mesh data resource (magic `Nesh`, DTP sub 27, header `0x130`, mesh header `0x78`, part `0x70`) |
| **AnimLib** | Type-15 table mapping bank entries to clip ids, event lists, flags |
| **Anim bank** | Loaded collection of `{clip id, runtime id, event list, flags}` entries referenced by id via `animated` slots and Fragment nodes |
| **Clip** | Type-2 animation resource (keyframe or batch format, `+0xB3` switch) |
| **Fragment node** | State-graph node with type hash `0x503A1A1A`; plays a bank entry (clip) |
| **StateGraph** | DTP subtype 106: machines, states, transitions, condition groups, conditions, edges, nodes |
| **Statecontrol** | Component holding 5 definitions, states, selectors, transition rows, runtime cache |
| **MeleeMove** | Hero move table `7:109`, records `0x428` bytes |
| **Timeline** | Per-move array of `0x68`-byte events (opcodes 0–0x28, frame = 1/30 s) |
| **DamageInfo** | DTP subtype 80 damage record (`+0x08` damage, `+0x0C` stagger, `+0x8C` damage class, …) |
| **MovesetProfile** | Component describing combo profiles/groups |
| **PowerMeter** | Component with meter rows and hero name strings |
| **FX event handler** | Component (`0xbac5a9aa`) mapping FX keys to event/handler/trigger/condition tables |
| **ActionGraph** | DTP subtype 40 behavior graph (732 node types catalogued) |
| **FX particle** | DTP subtype 32 particle asset (emitters 160-byte stride, 31-entry BGRA LUT) |
| **SoundPlex** | DTP subtype 13 sound data; u32 `+0x00` is a kind (6, 13, 0, 8, 9, 7 seen), slot-5 own id at `+0x10` |
| **FSB5** | FMOD sample bank inside type-6 sound sections (magic at `+0x14`) |
| **DXBC** | DirectX bytecode container inside type-9 shader libraries |
| **Material** | Type-10 resource (`DtaM` at `+0x94`, passes at `+0x118`, 24-byte texture entries) |
| **LocalString** | Type-17 localized string table (6-step byte cipher) |
| **GFx / PCD** | Flash-based UI movies and their PC-only tails/sets |
| **Locale mask** | 32-bit language mask on records/sections; `0xFFFFFFFF` neutral, `0x20000000` ultra |
| **Hero number** | Small enum at roster record `+0x00`; free values include 0x05, 0x08, 0x09, 0x0A, 0x0C |
| **Hero id** | 32-bit character identity in roster `+0x08` (e.g. Iron Man `0x9EE0AD90`) |
| **Licence id** | `prefixed_id("dlc", "DLC_Hero_<Name>")` in roster `+0x10C` |
| **Slot-6 fixup** | 16-bit relocation that replaces a symbol id with a runtime index (bones, edges, transitions) |
| **ARIF** | Windows proxy `version.dll` framework for the Spider-Man port (MinHook hooks 1–35) |
| **AvLine** | Runtime host (`winmm.dll` proxy) plus plugin API for custom-hero gameplay experiments |
| **Avre** | Independent read-only PC research toolkit (the research reader) |
| **Analysis passes** | Numbered static-analysis finding sets; only the corrected claims here matter |
| **Live Maker** | AvLine JSON-driven move/route/event authoring layer (v2 schema: routes, forms, frames, events, cues, skills, rules) |
| **Sweep / impact** | Two independent hit ledgers used by the AvLine projectile interface |
| **Wardrobe gate** | Mod archive rule: id ≥ 12 content needs a `charactermesh__` path and an equipped outfit entry |

---

*End of compendium. This document combines research notes written by several people and AI-assisted analysis passes, including the VISION project. Status labels are part of the content: do not read an OPEN or HYPOTHESIS item as a fact. When this summary and the raw evidence disagree, the raw evidence wins.*
