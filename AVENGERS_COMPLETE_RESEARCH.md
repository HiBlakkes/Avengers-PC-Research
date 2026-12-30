# Marvel's Avengers — Complete Research Compendium

**Encryption, archive stack, file types, byte layouts, character structure, and open questions**

Compiled: 2026-12-30

This is a standalone technical reference for how the PC version of *Marvel's Avengers* (Steam build 2.8.2, AppID 997070) stores its data and how a playable hero is constructed. It collects verified facts, byte layouts, function addresses, engine rules, live-test findings, and open questions directly in this document — no external tools, repositories, or private notes are required to read or use it.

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
| **TOOL RULE** | A conservative authoring/validation constraint that may be stricter than the engine itself. |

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

Everything needed to understand and verify these formats against a copy of `avengers.exe` and the game's `.tiger` archives is included in this document.

## 2. Game builds and conventions

### 2.1 PC build

- `avengers.exe` used for this research: Steam build, version 2.8.2, AppID 997070, 64-bit Windows executable (also run through Proton on Linux).
- Game data live in the game root as `.tiger` files with sibling `.nfo` descriptors.
- **Vanilla PC hero DRM census:** each of the 12 shipped hero DRMs holds `18.8k–25.1k` sections. Roughly **17,030 sections appear in every hero** (shared player base); hero-specific sections range from `973` (Kate Bishop) to `5,418` (Hulk), mostly animations (`type 2`) and DTPs (`type 7`).
- Known archive/package ids:

| Package / archive id | Status | Content |
|---|---|---|
| `1` | Stock PC | Base game (`bigfile`) |
| `10` | Stock PC | Update 1 (`bigfile.update1`) |
| `11` | Stock PC | Update 2 (final PC update, `bigfile.update2`) |
| `≥12` | Mod range | Custom/mod archives; engine applies outfit/mesh gating to these IDs (see §12) |
| `20` | Unofficial mod | Spider-Man PS4→PC port mod archive (`bigfile._mod.ps4_spiderman.000.000`; **not** shipped in vanilla PC) |

### 2.2 PS4 build (source for the port)

- PS4 final build `1.000.055`, app `CUSA14030`. Archive package ids differ. The vanilla PC roster (archive 11) already has 13 records including `AV1_SpiderMan` at record 10; the PC executable's licence table has no Spider-Man licence, so the port edits that row (see §28, §47).
- PS4 uses the same container ideas (TIGER/DRM/DTP) but different payload encodings: GNF-tiled textures, PS4 shader binaries, PS4 vertex formats, and 64-bit pointer assumptions in places.
- PS4 content comes from the game's own PS4 package and its v1.79 update. Do not read PS4 payloads as PC payloads.

### 2.3 Coordinate and unit conventions

- Skeleton and world space: Z up, centimetres. `pos = sum of parent offsets`, and parents always precede children in a skeleton.
- Animation and move timing: move events use 30 frames per second (`+0xC` is a frame). Clip headers store a frame count and a millisecond-per-frame scale (`100` in vanilla clips), scaled by a game state factor. Engine nominal clock: 3000 ticks per second.
- Locale masks are 32-bit bitfields: bit 0 English … bit 15 Czech, plus special bits such as `0x20000000` (ultra/streamed variant) and `0xFFFFFFFF` (neutral, all locales — useful for mod strings).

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
- **Provenance:** every **FACT** in this compendium is backed by the Steam 2.8.2 executable (`avengers.exe`, image base `0x140000000`) and shipped game bytes. Where a claim comes only from offline parsing, live logs, or deduction, its label states that explicitly. No external scripts or private repositories are needed to use any chapter.

---

# Part II — The archive and encryption stack

## 4. Stack overview: from `.nfo` to loaded bytes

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
- **The loader streams resource blobs back to back.** Every blob is followed by padding to 16 bytes and a 16-byte `NEXT` tag (`NEXT`, `10 00 00 00`, `01..08`). Blobs must be written in ascending `decomp_offset` order. Violations cause the modal "Error while reading game data." (FACT, observed in live mod tests).
- **DTP ids are global at runtime.** A clone that reuses a stock DTP id can lose to whichever copy loads first. Isolation requires fresh ids (see §11, §46).

## 5. `.nfo` mount descriptors

**FACT** (executable and shipped-data evidence): - The game finds mounts by scanning the game root with `FindFirstFileExA("*.nfo")`. Any file with an `.nfo` extension in the root is considered.
- An `.nfo` is plain text. The first line is **positional** fields, in this order:

 `name bap <id> package <n> chunk <n> version <n> required <0|1> bigfile <0|1> dlcindex <n> mount <0|1> unmount <0|1>`

 Example (from the unofficial Spider-Man PS4→PC port mod):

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
- `.nfo` records are cached by the engine at startup and checked in ascending `version` order.

## 6. TIGER (`TAFS` v8) archives

**FACT** (executable and shipped-data evidence).

### 6.1 Header

The TIGER header starts at file offset **0x3C** and is **0x3C bytes**:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | char[4] | Magic `TAFS` |
| +0x04 | u32 | Version = **8** (PC) |
| +0x08 | u32 | Part count |
| +0x0C | u32 | Record count |
| +0x10 | u32 | Archive id (equals `.nfo` `dlcindex`; compared with the requested archive id) |
| +0x14 | char[8] | Platform tag, e.g. `pcx64-w` (PS4 tag differs) |
| +0x1C..+0x33 | — | Reserved / header padding |
| +0x34 | u32 | `0xFFFF` observed in mod archives (unread so far; OPEN) |
| +0x38 | u32 | Locale table count |

Before the header (0x00–0x3B) sits a small pre-header: a leading marker and the 4-byte offset `0x3C` to the magic. Readers can seek straight to `0x3C` for `TAFS` (note: `'TEMP'` = `0x504D4554` marks a partially written archive in `FUN_1412cf9e0`).

### 6.2 Locale table

At `0x3C + 0x3C` there are `locale count` entries of **0x18 bytes**:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Locale mask bit this entry describes |
| +0x04 | u32 | Flag |
| +0x08 | char[16] | Locale name (e.g. `english`) |

- Bits 0..15 map to the 16 shipping languages; English is bit 0, Czech is bit 15 (FACT).
- Special mask bit `0x20000000` marks "ultra"/streamed variants. `0xFFFFFFFF` is a neutral "all locales" mask used by mod strings.

### 6.3 Record table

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
- A record can be a DRM manifest (e.g. `pcx64-w\ironman.drm`) or a raw stream. Which one it is comes from context/name, not from the directory entry.
- The engine reads the record table, builds a name-hash lookup, and mounts manifests lazily or by request.

### 6.4 Sizes, parts, and streams

- Big archives are split into parts (`bigfile.000.tiger`, `bigfile.001.tiger`, …). `part` in the record selects the archive file part. The `.nfo` `chunk` and the `part` field work together.
- Locale streams open `<archive>_<name>.%03u.tiger` for locale-table entries whose flag is nonzero (e.g. `bigfile.update2.000_english.000.tiger`; headerless, encrypted with the set key at part 0). Ultra streams use the `0x20000000` mask and files such as `<archive>_ultra.%03u.tiger`; no ultra files are installed in the base game.
- Stream values above the main stream are used for things like streamed texture mips and alternate locale payloads. The low 6 bits hold the stream id; `-1` (i.e. 63) is main.
- Splitting large archives across numbered part files is why stock updates consist of multiple `bigfile.*.tiger` files.

## 7. The TIGER sector cipher

**FACT** (executable and shipped-data evidence).

Stock archive data is encrypted in **0x800-byte sectors** (2048 bytes). The encryption is a custom stream cipher derived from Pearson hashing. Mod archives (id ≥ 12 in practice) are not encrypted.

### 7.1 Key material

- The key list is at `DAT_1430cccc0`: `{default0, default1, entries, count}`. Both defaults point at `0x142a58040`. Entries are 0x10 bytes `{u32 dlcindex, u32 pad, ptr wrapped_key}` with two entries: dlcindex 1 → `0x142a58040`, dlcindex 10 → `0x142a58150`.
- Each wrapped key is 0x101 bytes: a 0x100-byte key state plus one variant byte. `FUN_1412d1f70` decrypts the state with the master key `DAT_142a58bb0` (also 0x101 bytes) using the sector cipher at part 0, offset 0, and copies the variant byte. Variant bytes: key 1 → 0, key 10 → 1.
- Lookup (`FUN_1412ceec0`): the entry with the matching dlcindex, otherwise default1. Update 2 (dlcindex 11) therefore uses default1 (the base key).

### 7.2 Sector setup and cipher

- Per 0x800-byte sector of a part file:
 1. `S` = copy of the 0x100-byte key state.
 2. `h` = Pearson hash of the 8-byte little-endian `(part_index << 32) | sector_file_offset` (computed byte by byte with initial `dl = len`).
 3. **Variant 1 only:** two byte swaps run **once per sector setup**, using permutation table `T = DAT_142a58410`, with `a = h ^ 0x59` and `b = a + 2 + key[0x1D]`: `x = T[a+1]; i = T[a]; y = T[S[i]]; S[i] = T[S[x]]; S[x] = T[y]`.
 4. `counter = h`, `prev = 0`. Per byte `c`: `out = S[counter] ^ S[prev] ^ c; S[(counter + prev) & 0xFF] = c; counter++; prev = c`.
- Because the state `S` mutates inside a sector, partial-sector decryption requires running from the sector start. Sectors are independent, so random access works. **Moving encrypted data to a different offset breaks it** — always decrypt before rewriting.
- Pearson hash (`FUN_1412d0500`): a 256-byte permutation `P` of 0..255 is built on the stack; `dl = len`, then for each byte `dl = P[dl ^ b]`; returns `dl`.
- Byte check: base (1) with default0, update1 (10) with key 10, and update2 (11) via default1 all decrypt to `TAFS`, version 8, `pcx64-w`.

### 7.3 Sector-alignment rules

- Encrypted archives (stock) require every record/payload to start and end on 0x800-byte sector boundaries, with padding inside the archive. Offsets in the TIGER table reflect the real file offsets.
- Because sector decryption depends on absolute offset, an archive rewriter that inserts bytes must re-encrypt all shifted sectors (or only edit within fixed-size slots).
- For mod archives (plaintext), no sector cipher applies. That is the main reason mods are shipped as separate archives rather than patched stock ones.
- Mod archives (e.g. the unofficial Spider-Man PS4→PC port mod, archive `20`) are plaintext and use `_mod.` naming plus `custom steamID:997070` gating instead of encryption.

### 7.4 Raw vs encrypted identification

- If decrypted bytes produce sane CDRM/`TAFS`/section data, the variant and key set are correct. In practice, readers can auto-detect the key/variant by trying the two key sets (default/base vs archive 10) until valid `TAFS`/`CDRM` bytes appear.
- Roughly 1% of records are stored raw even in stock archives: raw audio streams and some `.ids` lists. Their records are not run through CDRM decompression.

## 8. CDRM: the compressed block container

**FACT** (executable and shipped-data evidence).

Most section payloads and many streams are wrapped in a CDRM block container (named after its magic header `CDRM`; chained magic `CDRMNEXT` at `DAT_142a7f108`). Parsed by `FUN_1415b3470` / `FUN_1415ad1b0`, it supports random access through a block descriptor table.

### 8.1 Header and descriptor table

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

### 8.2 Decompression

- `type 0/1`: copy `csize` bytes.
- `type 2`: zlib (`JobZlibDecompress`, `FUN_1415adaf0`).
- `type 3`: zstd (`JobZstdDecompress`, `FUN_1415adb70`).
- Any other type triggers "Unsupported ResolveDecompressor blocktype".
- Concatenate block outputs in order until the expected uncompressed size is reached.
- Audio streams are frequently stored or compressed inside CDRM; after decompressing the outer CDRM wrapper, the FMOD FSB5 payload begins at `+0x14` (see §17).

### 8.3 Why "NEXT" and order matter

- The stream loader reads **all resource blobs back to back**: `[blob bytes][padding to 16][16-byte NEXT tag]` for each resource, in ascending `decomp_offset`.
- If you append data at the end, or reorder blobs, the reader loses sync. The game shows "Error while reading game data." and returns to the menu.
- A safe writer lays out blobs in ascending decompressed-offset order, pads each blob to 16 bytes, appends the 16-byte `NEXT` tag (`NEXT`, `10 00 00 00`, `01..08`), and updates both the DRM location table and TIGER directory record to match the new offset and size.

## 9. DRM v22 manifests

**FACT** (executable and shipped-data evidence).

A `.drm` record (e.g. `pcx64-w\ironman.drm`) is a manifest of sections and their locations. Hero DRM files contain only the header/name/section/location tables and no section payloads; their file length equals the computed header size exactly.

### 9.1 Header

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

### 9.2 Section identity entries (0x20 bytes each)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Section size (raw resource payload size, body + refs); also used in reload validation |
| +0x04 | u8 | Section **type** (2 animation, 5 texture, 7 DTP, …; see §14) |
| +0x05 | u8 | Flags: bit 0 = skip (locale mismatch), bit 3 = set for mode 1 |
| +0x08 | u32 | Hash pair part 1 (name/hash of the section) |
| +0x0C | u32 | Hash pair part 2 |
| +0x10 | u32 | Packed: bits 8..11 handler argument (texture stream level 0..3); relocation size = `(v >> 10) & 0x3FFFFC` |
| +0x14 | u32 | Section **id** |
| +0x18 | u32 | Locale mask |

From `FUN_1415b3cb0` (DRM v22 loader): bits 8..11 of `+0x10` carry the handler argument (texture stream level 0..3), and `(v >> 10) & 0x3FFFFC` gives the relocation-table byte size. Total resource blob size after CDRM decompression equals `relocation_size + body_size`.

### 9.3 Location entries (0x18 bytes each)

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
2. **Every reference to a vanilla resource must use the PC location** (PC archive id, PC offset, PC size), not a PS4 location. When porting console assets, build a map of `(type, id) -> PC location` from the PC archives.
3. **Header `size` must agree with the payload.** A record that declares `size`/`ref_size`/`streaming address` that does not match the payload fails the read (`0x15B354A` status path). The port's 5 shader libraries showed this mismatch class.
4. **Manifests can reference locations in other archives** (e.g. package 44 references archives 1, 10, 11 and 44). A self-contained hero ships its own copies of everything it needs so it does not depend on another mod's archive.
5. The relocation table (`ref_size` bytes) precedes the section body inside the resource bytes. See §10.

### 9.4 Manifest location versus loaded pointer

- On disk, location = `(archive id, offset, size, part, decomp_offset)`.
- At runtime, the engine maps the section into memory; relocation entries of kind `c0` and `c2` hold **offsets** inside the section (or inside the DTP body), not pointers.
- Never store a runtime pointer back to disk. Always convert through the section's relocation blob.

## 10. Relocation tables and cross-references

**FACT** (executable and shipped-data evidence).

Every resource starts with a relocation table of `ref_size` bytes (the DRM's relocation size). The loader reads it once (`FUN_1415abec0`, RVA `0x15ABEC0`) and patches the section. The base is the section data start.

### 10.1 Layout

```
u32 counts[7]          // counts for fixup kinds c0..c6 in fixed order
entries...             // stored in order c0, c1, c5, c6, c3, c4, c2
padding to 16 bytes    // vanilla fills with 0xCC
```

- The entry order on disk is **c0, c1, c5, c6, c3, c4, c2**, not numeric order.
- Entry sizes differ: c0/c3/c4/c5/c6 are 8 bytes; **c1 is 16 bytes**. Counts are for all 7 kinds; trailing padding aligns the table to 16 bytes.

### 10.2 Fixup kinds

| Kind | Size | Entry | Effect at load | Use in hero data |
|---|---|---|---|---|
| **c0** | 8 | `{u32 at, u32 target}` | `u64[base+at] = base + target` (internal pointer) | Yes: 2.38M in type 7; normal internal pointers |
| **c1** | 16 | `{u32 at, u32 type, u32 id, u32 add}` | `u64[base+at] = handler[type].data(index(id)) + add`; always DTP→DTP (`type 7`), target in the same DRM | Yes: 1.16M in type 7; components pointing at other DTPs |
| **c2** | 8 | packed u64: `at=(v&0x1FFFFFF)*4`, `type=(v>>25)&0x7F`, `id=v>>32` | Optional typed index: `u64[base+at] = index==-1 ? 0: data(index)` | Yes: optional refs (7→{4,5,7,10,12}, 10→{5,9}, 12→{10,12}, 14→7, 15→7) |
| **c3** | 8 | packed u64: `at=(v&0x1FFFFFF)*4`, `type=(v>>25)&0x7F`, `id=v>>32` | `u32[base+at] = handler[type].index(id)` | Never occurs in hero data |
| **c4** | 8 | packed u64: `at=v&0xFFFFFFFF`, `type=(v>>32)&0x7F`, `id=(v>>39)&0xFFFF` | zero `u16[base+at]`, then `u32[base+at]` = old value OR `index(id)` | Never occurs in hero data |
| **c5** | 8 | `{u32 at, u32 value}` | `u32[base+at] = value` (value fixup) | Yes: own clip id at +0x30 (type 2), AnimLib flags, move damage ids |
| **c6** | 8 | `{u32 at, u16 value, u16 0}` | zero `u16[base+at]`, then `u32[base+at]` = old value OR `value` (u16 value fixup) | Yes: 2.55M in type 2 (bone ids), state-graph symbols, the 10 DamageInfo fixups |

All 7 fixup kinds were verified against `FUN_1415abec0` and round-trip across 37,001 distinct relocation blobs from the 12 core hero DRMs byte-identically.

### 10.3 External references and placeholders

- Fields patched by c0 and c1 hold **0 on disk**. Fields patched by c5, c6, and c2 hold the filler **`0f d0`** (u16 `0xD00F`) on disk; the relocation blob is the only source of their values. A raw `0xD00F` in data is a placeholder waiting for a relocation.
- A `(type, id)` reference must be listed in the same manifest (or dependency) and, for materials/shaders, before the referencing section.
- Example: `animated` layer slot `+0x00` is a c2 optional pointer to a StateGraph (`7:<id>`), resolved through the manifest.
- c2 targets listed by type: 7→{4,5,7,10,12}, 10→{5,9}, 12→{10,12}, 14→7, 15→7. 372 c2 refs name sections outside the hero DRM (they resolve to null or to a section another DRM loaded); 453 c2 entries have bit 63 set, which the applier masks off (meaning unknown).
- Walking the c1 and c2 groups in the relocation blob yields every external `(type, id)` reference made by a section.

### 10.4 Padding and round-trip

- Vanilla relocation tables are padded to 16 bytes with `0xCC`. The loader ignores the padding value; zero is fine for new blobs.
- **37,001 distinct relocation blobs** across the 12 core hero DRMs round-trip byte-identically with no fixup writing outside its section's data bounds.
- DTPs use the same relocation blob form: 7 counts + entries + body. A section's `ref_size` covers the whole relocation table; the DTP body follows it.
- c3 and c4 never occur in hero data. c1 targets are always type 7 in the same hero DRM.

## 11. DTP data tables and the global ID space

A **DTP** is a type-7 section. It is the workhorse container for all structured data (components, state graphs, move tables, FX, etc.). The subtype selects the layout. The subtype is extracted from the DRM section entry `+0x10` word: `subtype = (entry_u32_10 >> 1) & 0x7F` (verified in `FUN_1415acd90`).

### 11.1 DTP relocation form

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

- To inspect a DTP offline, split the decompressed section bytes at `ref_size` into `(reloc_table, body)`, then resolve `c0`/`c1`/`c2`/`c5`/`c6` entries against `body` before reading fields.
- **First loaded wins:** DTP ids are looked up in a global registry keyed by id. If a mod ships a clone with the same id as a stock DTP, the stock one is often loaded first and the clone is ignored. New content must use **new ids** and repoint every reference.
- DTP ids are 32-bit. They overlap with other section types' ids. A `(type, id)` pair is the true key; type-7 DTPs in mods need unique ids within type 7.

### 11.2 DTP header and subtype

After the relocation blob, the first bytes of the DTP body follow the subtype's layout (`subtype = (entry_u32_10 >> 1) & 0x7F`; see §14.2). Cross-DTP links are carried by `c1` relocation entries.

### 11.3 Example: the hero hub DTP (subtype 114)

- The hub is a DTP subtype 114. Header fields at `+0x28` and `+0x30` form an array of components:

```
struct ComponentEntry {
    u64 key;       // hash of the component name (low 32 bits used)
    u64 data_ref;  // pointer/offset to the sub-109 DTP body (with type/id)
}
```

- Each entry's key is the low 32 bits of the component-name hash (e.g. `meleemove`, `animated`, `statecontrol`, `movesetprofile`, `powermeter`, `character`, …; 46 named keys are listed in §30).
- 51 components are common to all 12 original core heroes; Hulk (54), Black Widow (52), Kamala Khan (52), and Kate Bishop (52) have extra components. 46 of 52 observed hub keys are named.
- Each component's data is its own sub-109 DTP. The hub only stores the mapping and name hash.

### 11.4 Other important DTP relationships

- **Roster** `7:1133877` (subtype 25) is a global table in `globalplayablecharacterdata`; it is not per-hero.
- **Global trait/skill data** `7:1140227` holds skill costs and trait data.
- **Localization table** `7:91385` inside `globallocalization.drm` holds the string key map (2,173 entries + 82 remap pairs).
- **Input bindings** live in the general bank DTP `7:1127155` (6 binding schemes, subtype 15; see §31).
- **Components** reference each other by `(7, id)` external refs declared in the hero DRM.

## 12. Load order, identity, and validation rules

These constraints determine whether a modified archive loads cleanly, crashes on load, or is silently ignored.

### 12.1 Archive and file rules

1. `.nfo` must sit in the game root, with a matching `.tiger`. File base name must follow the archive's expected naming convention.
2. `package` and `dlcindex` in the `.nfo` must match the archive id inside the TIGER header and records. Keep package ids unique across installed mods.
3. Never add a `license` line. Use `custom steamID:997070`.
4. `required 1` first, ascending versions, highest version at mount index 0.
5. Mod archives are plaintext; stock archives are sector-encrypted. Do not write stock-format encrypted sectors into a mod archive (or vice versa).
6. Manifest (`.drm`) record paths are inside the TIGER record table: hash the lowercase path with FNV-1a-64. Keep the same DRM path (e.g. `pcx64-w\ironman.drm`, or a new path such as `pcx64-w\myhero.drm` for a custom mod) when replacing, or update references.
7. Every multi-block CDRM resource blob obeys: data, pad to 16 bytes, 16-byte `NEXT` tag, ascending `decomp_offset`. Never append raw bytes without updating the manifest location and TIGER directory row.
8. DRM identity `size` must match payload; DRM location + `ref_size` must match reloc size. Validate after edits.
9. Manifest dependency/order: shader libs before materials; any referenced resource listed in the same manifest or a declared dependency; external reference locations point at the correct archive (PC location for PC resources).
10. The engine gates mod archives (id ≥12) with two conditions in the outfit/mesh path: archive id ≥12 and path containing `charactermesh__` or active-outfit ownership. Custom meshes must carry the `charactermesh__<hero>__<slot>...` name pattern and be equipped as an outfit; a mesh alone is invisible.
11. Because `globalplayablecharacterdata` (`7:1133877`), gear, perk, outfit, catalog, and zone tables are single global overrides, only the highest-priority mounted package supplying those tables takes effect. The roster table's rows are **not** individually 16-byte aligned: row 0 starts at body `+0x18` and `REC = 0x248` (8 mod 16), so only odd row counts land on 16-byte boundaries; the `REC + 8` tail block stays 16-aligned.

### 12.2 Relocation and ID rules

1. DTP global ids: first-loaded wins. Use fresh ids for clones.
2. Internal offsets and pointers must be expressed through the correct fixup kind: c0 for internal pointers, c1 for cross-DTP, c2 for optional, c5 for u32 values, c6 for 16-bit symbols. A hard-coded loaded pointer crashes.
3. Never move a DTP body's referenced strings/arrays without updating their relocation entries. String pointers are common (e.g. PowerMeter row names).
4. String constants that are `"Ironman"` or other owner names are real data, not labels. Clone and patch them (see PowerMeter clone, §42.2).
5. Always verify field offsets and behaviors directly against `avengers.exe` disassembly and shipped archive bytes before relying on them.

### 12.3 The modal error and its causes

"Error while reading game data." on load usually means one of:

- blob order or `NEXT` tag wrong;
- declared size/ref size mismatch;
- missing external reference in the manifest;
- material listed before its shader libs;
- archive id/location mismatch;
- bad locale/stream entry.

On first load failure, check these causes in that order. If using a debugger or trace hook on the running game, `ArchiveFS::Open` (RVA `0x12CE7C0`) and the read-status callback (`0x15B354A`) identify which record failed.

## 13. Other ciphers and hashes: LocalString, saves, string IDs

### 13.1 LocalString (`type 17`) cipher

**FACT** (executable and shipped-data evidence).

Localized strings are decoded byte-by-byte by `FUN_14173c880` through six sequential functions (all arithmetic mod 256):

```
// Decode: stored byte -> UTF-8 plaintext byte (verified on 99/99 distinct bytes)
b = b ^ 0xC9              // FUN_141732960
b = (b + 0x21) & 0xFF     // FUN_14172dba0
b = rotate_right(b, 3)    // FUN_14172dbb0  (equivalently rotate_left 5)
b = (b - 0x7D) & 0xFF     // FUN_14172db90
b = b ^ 0x1F              // FUN_141732950
b = (b - 0x7B) & 0xFF     // FUN_14172db80
```

- **Encode** (plaintext → stored) applies the exact inverse in reverse order: `+0x7B`, `^0x1F`, `+0x7D`, `rotate_left(b, 3)`, `-0x21`, `^0xC9` (mod 256). Include the encoded NUL terminator (`0x00` → `0x27`).
- **Note:** earlier summaries mistakenly wrote `- 0x21` at step 2; `FUN_14172dba0` adds `0x21`. Verified against shipped English strings (`521` = `Iron Man`, `522` = `Hulk`, `526` = `Black Widow`).
- A `type 17` section holds **16 language slots** (English = index 0 and copy at 10; see §23). `globallocalization.drm` also carries the **key map** in DTP `7:91385`: 2,173 entries plus 82 remap pairs.
- Custom-hero mods add new string sections with unused IDs (stock stays below `60,000`; for example, the Wasp custom mod uses base `62500`) and `0xFFFFFFFF` neutral locale mask (or per-locale entries).

### 13.2 Save/profile encryption

**FACT** (executable and shipped-data evidence).

Details in §45. Summary:

- Local `.pro` and `.sav` payloads are **not** plain JSON. The readable profile JSON keys are the in-game schema names, but the file payload is encrypted.
- Save file = encrypted payload + **8-byte CRC-64 trailer**.
- Encryption: **AES-128**, key derived from SHA-1 over salt `25 E2 E3 53 51 54 76 9D` plus an 8-byte seed; key via `CryptDeriveKey(0x6801)` (CALG_AES_128).
- `0xDEADBEEF` is used as a profile check value.
- Slots: `savegame%02d` (max `0x1000000` bytes) and `profile`/`.pro`. The 8-byte seed is part of the save header; the same seed is needed to decrypt.
- Always back up saves before experimenting with offline save editing (see §45).

### 13.3 Name and string hashing

- **TIGER record names:** FNV-1a-64 over the **lowercased** UTF-8 path (e.g. `pcx64-w\ironman.drm`).
- **Component keys:** the hub stores each component name as the low 32 bits of its 64-bit hash (`h64(name) & 0xFFFFFFFF`). Known named keys are listed in §30.
- **Prefixed IDs:** `prefixed_id(namespace, name)` is used for typed names such as `prefixed_id("dlc", "DLC_Hero_<Name>")` in the roster license field and `prefixed_id("FxEvent", name)` for FX events. FX events: 15 named plus 80 unnamed in the current FX namespace census.
- **Other hashes in data:** damage classes are 32-bit hashes (light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108`); move keys (`+0x168`) are 32-bit keys, not name hashes; event opcodes are bytes.

# Part III — Resource types and byte layouts

## 14. Section types and DTP subtypes: master tables

### 14.1 Section types

A section's type is the byte at DRM identity `+0x04`. Types registered by `FUN_1415ac8a0` in `DAT_1436771a0[type]`:

| Type | Name | Layout chapter | Status |
|---|---|---|---|
| 1 | Empty | — | Named only |
| 2 | Animation (`type 2` clip) | §15 | Well studied |
| 3 | SpeedTree (`FUN_1416672d0`) | — | Named only |
| 4 | PoseSpaceDeformer | — | Named only |
| 5 | RenderResource, kind 5 (Texture) | §16 | Well studied |
| 6 | Wave / sound (FSB5) | §17 | Partly studied |
| 7 | DTPData (data table) | §11, §14.2 | Well studied |
| 9 | ShaderLib (DXBC) | §18 | Well studied |
| 10 | RenderResource, kind 10 (Material) | §19 | Well studied |
| 11 | Object | §20 | Mostly studied |
| 12 | RenderResource, kind 12 (Model/Nesh/DNADB) | §20 | Well studied |
| 13 | Enlighten | — | Named only; not a collision mesh |
| 14 | Zone | §21 | Studied for hero zones |
| 15 | AnimLib | §22 | Well studied |
| 16 | Biome | — | Named only |
| 17 | LocalString | §23 | Well studied |

There is no section type 8 in the handler table. Section type ids 1–17 map to `DAT_1436771a0[type]`.

Sections are identified by `(type, id)` through a manifest. A section also has a locale mask and flags; mods mostly use neutral masks.

### 14.2 DTP (type 7) subtypes

The subtype is `(packed >> 1) & 127` from the DRM section identity. Registered DTP subtypes with a finalize handler (`FUN_1415acd90`): **13, 19, 32, 42, 43, 74, 75, 80, 90, 99, 121**. Others (105, 106, 109, 114, 124, …) have no finalize handler. Model (subtype 26), Nesh mesh (27) and DNADB (126) are **type 12** subtypes, not DTP subtypes.

| Subtype | Name / role | Layout chapter |
|---|---|---|
| 13 | SoundPlex data (kind tags; reaches type-6 banks only as HYPOTHESIS) | §17 |
| 19 | DATFXA: animation event list (`7:19`) | §24 |
| 25 | GPCD: playable character roster record table (`7:1133877`, sub 25) | §28 |
| 32 | FX data (emitters, curves, colour LUT) | §24 |
| 40 | ActionGraph (behaviour graph nodes; 732 node types catalogued) | §24 |
| 42 | Camera | §24 |
| 43 | CameraShake | §24 |
| 74 | DialogueSheet | §25 |
| 75 | GraphicsOverride | — |
| 80 | DamageInfo (`7:80`) | §36 |
| 90 | LootTable | §25 |
| 99 | DynamicPercussionData | §25 |
| 105 | Skeleton (hub `+0x78`) | §39 |
| 106 | StateGraph (`7:106`) | §33 |
| 109 | Generic component data (most hub components are sub-109 DTPs) | §30 |
| 113 | Table reached from `7:19` type-0 events (sound/FX HYPOTHESIS; 57 × 0x28-byte entries) | §17, OPEN |
| 114 | Hero hub / core object (component map) | §29 |
| 121 | SpeedTreeTextures | — |
| 124 | Unknown (queued separately at load) | OPEN |

If a subtype is not listed, read its bytes through the relocation form (§10) and locate its handler/readers the same way.

## 15. Animation (`type 2`)

**FACT** (executable and shipped-data evidence).

Type-2 clips are the actual keyframe tracks sampled by the animation system. There are two internal encodings selected by header byte `+0xB3`.

### 15.1 Clip header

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

Additional slot-6 fixups start at `0xF8 + 2*k` for the bone-ID array entries.

### 15.2 The two encodings

| `+0xB3` | Format | Decoder | One-frame path | Secondary relocations | Iron Man sample |
|---|---|---|---|---|---|
| 0 | Keyframe | `FUN_141209030` → `FUN_1412266a0` | `FUN_1412095c0` | `0x60, 0x68, 0x70, 0x78, 0xF0` | 19 / 50 |
| nonzero (1) | Batch | `FUN_1411ff1f0` → `FUN_1411fe950` + `FUN_1412285a0` → `FUN_141227a30` | `FUN_1411ff740` | `0x60, 0x80..0x90, 0xB8..0xE0, 0xF0` | 31 / 50 |

- **Batch format** (`+0xB3 = 1`): `+0xB0 = ceil(nf/16)` (or `0` when there are no dynamic groups, e.g. Iron Man clip `54848`), `+0x34 = nf`, `+0x38 = nb`. Bones whose mapped local index is `0xFFFF` are skipped (`FUN_14121bf00`).
- **Keyframe format** is the older/alternative encoding. The engine dispatches on `+0xB3` for every clip through vtable `+0xF0` (`DAT_1432b58f0[clip_id]`), so both formats must be handled by readers.
- Zero pointers in `+0x48..+0xA8` are valid; extra-curve consumers guard on count > 0. Zeroing `+0x3A..+0x3E` and dropping optional `+0x80..+0xA8` relocations safely omits extra curves.

### 15.3 Channels and sampling

**FACT** (disassembly of `FUN_141205ff0`, `FUN_1411f8930`, `FUN_14121a570`, `FUN_1412119f0`, `FUN_14122f380`, and shipped clip bytes):

- **Single-frame shortcut:** when `+0x34 == 1`, `FUN_141205ff0` calls `FUN_1411f88c0` (`+0xB3 == 0` → `FUN_1411ff740` → `FUN_1412286a0`, else `FUN_1412095c0`). For route 0 single-frame clips, `+0x78 + 4` holds one direct `f32` per set mask bit even for unmapped tracks.
- **Route 0 (keyframe, `+0xB3 == 0`, multi-frame):** `FUN_1411ff1f0` → `FUN_1411fe950` → `FUN_1412285a0` / `FUN_141227a30`.
  - For each of `+0x38` tracks, read one mask byte from `+0x68`. If either `0x88` bit is set, read a second byte and take the little-endian `u16 & 0x7777`. Visit set bits low-to-high.
  - Value data starts at `(+0x78 target) + 4` (meaning of the skipped 4-byte word is OPEN).
  - Descriptor low 2 bits select the encoding: **0** = dense (`N × f32` if second word is 0, else `N × i16 / 4096` padded to even); **1** = constant `f32`; **2** = segmented via `FUN_14122f380` (bits 2–3 select value format: 0 `f32`, 1 `i16/4096`, 2 signed 7/15-bit, 3 signed byte with `0x80` escape; bits 4–5 select count storage; nibble lengths with `15` escaping to two nibbles; span `F` samples `B + (F - S) * D / L`); **3** = inline signed `(desc >> 2) / 4096`.
  - Lanes 4–6 interpolate linearly; lanes 0–2 apply a length-dependent correction before interpolation and `FUN_14134c150`.
- **Route 1 (batch, `+0xB3 != 0`):** `FUN_1412266a0` → `FUN_1412119f0` (or alternate `FUN_1412102b0`, selected by `DAT_14347ad12`).
  - Each track has 2 groups (+1 if `+0xB2 != 0`). Parallel bitsets at `+0xb8` and `+0xc0` (MSB-first in little-endian `u32`s) yield a 2-bit code per group: `2` = default, `1` = constant triplet at `+0xc8`, `0` = dynamic group.
  - Sample `i` uses block `i >> 4` and lane `i & 15`. Block start = `(+0xe0) + 4 * sum(u16_at_+0xd8[0..block-1])`.
  - Within a block of `D` dynamic groups: `ceil(4D/32)` words of 4-bit width codes (table `DAT_142a511c8`), `ceil(48D/32)` words of parameters, then packed samples. Code `0` reads 3 `u16`s scaled by `1/65535` (without advancing the bit cursor); nonzero code `k` uses `factor[k] = float32(1 / (2^width[k] - 1))` (initialized by the loop at `0x141023180`), computing `int * factor[k] * (span / 255) + (offset / 255)` mapped via base + multiplier triplets in `+0xd0` (6 floats per dynamic group). All 895 surveyed blocks have four zero words past the rounded payload; advance by directory lengths.
- **Extra scalar channels (route 1):** `+0x3a` (`+0x88/+0x90`, filters `|v| >= 2^-23`) and `+0x3c` (`+0xa0/+0xa8`, unfiltered) feed `FUN_141226bc0`/`FUN_1411f7490` and `FUN_141226f20`/`FUN_1411f75d0`.
- **Live-verified behavior (mod test):** clips cloned or synthesized in batch format play in-game (e.g. custom-hero mod test 2J replayed Black Widow kick `15513`; see §46.5).

### 15.4 Runtime clip lookup

- `DAT_1432b58f0[clip_id]` holds the loaded clip pointer (set by `FUN_1412f7440` when the type-2 clip loads).
- `FUN_1412f7560` initialises AnimLib entries: `entry[+4] = entry[0]` only if the clip is already resident (`DAT_1433e0b60[clip_id] != 0`), otherwise `-1`. **This is a one-shot at bank init.** All clips a bank needs must be loaded in the same DRM before the bank initialises, or the entry stays `-1` forever (freezing the hero in a pose).
- The clip's resolved bank entry then points at `DAT_1432b58f0[clip_id]` via `FUN_14122daa0` → `FUN_14122cc80`.

### 15.5 Timing, pose-to-skeleton, masks, and fallback vectors

**FACT** (executable disassembly and shipped bytes):

- **Nominal animation time:** `FUN_14171de80` stores simulation delta in `1/30`-second units; `FUN_141231e60` budgets `100` ticks per unit × `+0x4a8`. At unit multipliers, frame cadence is `3000 / step` Hz and nominal duration is `N × step / 3000` seconds (seeking, trims, graph and fragment speeds alter playback).
- **Animation event intervals:** bank row `+0x08` points to a descriptor with a list pointer at `+0x08`. `FUN_14168f2f0` reads `{u16 flags, i16 timestamp}` advancing `8 + alignUp(4 × high_nibble, 8)` until `0xFFFF`. Ordinary timestamps match `[start × 0.01, end × 0.01)`; clip `+0x58` indices match `(start / step, end / step]`.
- **Bank record dispatch & receivers:** callback `141228c00` forwards code `4` to `FUN_1416b1020` (header bits `0–1` handler, `4–9` owner filter, `10–11` event group). Route-2 opcodes `4`/`5` use `+0x03` mode and `+0x08` name ptr; opcode `4` falls back to `evFragmentToActionGraph`. `AGMessageReceiveNode` (`0x208`) reads its event ID from `config + 0x38`.
- **Pose to skeleton & trailing bones:** `FUN_141220ce0` → `FUN_141234300` builds `0x40`-byte pose rows at header `+0x50`; `FUN_141221180` writes matrices at context `+0x3a8`. Runtime `+0xec` holds the allocated full bone count while **`+0xfc`** holds the animated loop count (`skeleton +0x08`). Trailing bones beyond `+0xfc` (up to `217` on large rigs) are initialized by `FUN_1416abca0` but never targeted by the animated loop.
- **Masks & overlays:** `animated +0x18/+0x20` holds `0x40`-byte mask records (slot `+0x0c`; inclusive bone ranges at `+0x10/+0x18` mapped through `skeleton +0x90`). `OverlayPose` (`node +0x20`): word `+0x00` mode, byte `+0x18` angle wrap (`HostedOverlay` byte `+0x01`). `BoneSet` property `+0x04` feeds port 2 (`255` = default).
- **Missing tracks & fallback vectors:** `ObjectZoneSharedData +0x50` stores one `vec4` fallback per pose row copied from bone `+0x00` via `+0x88`. Mapped all-default route-1 tracks contribute zero rotation, fallback translation, and unit scale; unmapped tracks require the fallback flag.
- **Blend callback results:** `FUN_141239740` returns the primary handler result (or zero) and discards optional handler results.

## 16. Texture and render resources (`type 5`)

**FACT** (executable and shipped-data evidence).

`type 5` is the render-resource type for textures (the same type id covers other render resources in some listings; the texture layout is the one deeply documented).

### 16.1 Texture header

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

- **Engine format → DXGI format = engine value + 3.** Confirmed across 10,000+ textures (e.g. engine `84` → DXGI `87` `B8G8R8A8`, engine `91` → DXGI `94/95` `BC6H_UF16`). Concrete mappings used when decoding/writing DDS:

| DXGI (after `+3`) | Format | Bytes per 4×4 block / pixel | Notes |
|---|---|---:|---|
| 70 / 71 / 72 | `BC1` / `BC1_SRGB` | 8 B / block | typeless 70 → 71 |
| 73 / 74 / 75 | `BC2` / `BC2_SRGB` | 16 B / block | typeless 73 → 74 |
| 76 / 77 / 78 | `BC3` / `BC3_SRGB` | 16 B / block | typeless 76 → 77 |
| 79 / 80 / 81 | `BC4` / `BC4_SNORM` | 8 B / block | typeless 79 → 80 |
| 82 / 83 / 84 | `BC5` / `BC5_SNORM` | 16 B / block | typeless 82 → 83 |
| 94 / 95 / 96 | `BC6H_UF16` / `SF16` | 16 B / block | typeless 94 → 95 (cubemaps) |
| 97 / 98 / 99 | `BC7` / `BC7_SRGB` | 16 B / block | typeless 97 → 98 |
| 61 (64) | `R8` | 1 B / px | 64 (`SINT`) bit-identical to `UNORM` 61 |
| 49 (52) | `R8G8` | 2 B / px | 52 (`SINT`) bit-identical to `UNORM` 49 |
| 87 (90) | `B8G8R8A8` | 4 B / px | typeless 90 → 87 |
| 28 / 29 | `R8G8B8A8` / `SRGB` | 4 B / px | engine 26/35/87 (<0.5%) unverified visually |
| 38 / 41 | `R16G16` / `R32F` | 4 B / px | plain formats |

- **Chunk layout:** chunk 0 = the 0x28 header, then `u32[mips]` mip offsets into the chain (only when `total != chunk0_bytes`), then an optional extra block (`28 + 16*N` bytes, ~5% of textures), then the small-mip tail (the last `c0_bytes` of chunk 0). Chunk `k>0` is one large mip each; the highest chunk holds mip 0. The top chunk is often in the ultra sub-archive (stream `0x10`). Full chain = chunks `k>0` in descending order (main and ultra) + chunk-0 tail. Some ids carry two complete single-chunk textures (main and ultra); both are exposed as variants. There is no separate "RCEN chunk header".
- **Ultra/streamed mips:** high-resolution mips can live in ultra stream records (mask `0x20000000`, stream ≠ main). The engine loads them on demand; a mod should keep the streamed record and update its sizes when replacing a texture.
- **PS4 GNF:** PS4 textures are tiled (GNF layout). Conversion to PC requires detiling with the GNF block layout for the format, then writing the PC linear layout.
- **PC UI textures (PCD):** UI textures use header magic `0x0003C1CD` (40 bytes), with `BC1` format `0x45` and `BC3` format `0x4A` (example UI override sections: `2639911`, `2639890`), referenced by `ingame_menus` / `global_menus` DTPs.
- **Hero textures:** hero bodies/suits are `type 5` resources referenced from materials, usually packed into the same DRM as the outfit mesh. `charactermesh__…` naming applies to the mesh/material side; textures are referenced by id through material slots.

## 17. Sound: FSB5 (`type 6`) and SoundPlex (`7:13`)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

### 17.1 Type 6 (FMOD FSB5)

- A `type 6` section payload has a wrapper header, and the FMOD sample bank **FSB5** starts at **+0x14** with the magic `FSB5`.
- Header `+0x14`: `FSB5` signature, version, sample count, sample header size, name table size, data size, mode/flags, hash. The sample modes include FMOD's standard codecs (PCM, ADPCM, FADPCM, Vorbis, etc.).
- The inner FSB5 sample table and data blocks follow the standard FMOD FSB5 specification.
- **Type-6 ids collide with other section types** (same numeric id can appear as type 6, type 5, type 2, type 17, type 7). Always resolve by `(type, id)`.
- Note: some type-6 sections use `sub_part = 127` in their record metadata, so naive archive indexers that assume only small part numbers can miss them.
- ~1% raw streams in archives are audio payloads that bypass CDRM compression; the wrapper still applies.

### 17.2 Sound wiring (`7:13`, `7:19`, `7:113`) — the chain is NOT established

Earlier notes claimed a proven chain `7:19 → 7:113 → 7:13 → type 6 FSB5 → FMOD`. **That chain is not proven.** Treat it as HYPOTHESIS/OPEN.

**Facts:**

- Type 6: Iron Man has 2,152 type-6 resources and Kate 1,984; all sub 0, all with `FSB5` at `+0x14` (300 checked); ids run 10..9997. Type-6 ids overlap other kinds (874 of Iron Man's 2,152 also exist as type 2 (866), type 17 (9), or type 14 sub 103 (1); e.g. 2278 is both a type-6 id and Iron Man's 14:103 object). A slot-5 value equal to a type-6 id proves nothing unless the id exists **only** as type 6. Earlier "7:19 → type 6" matches (ids 44, 47, 2278) were such collisions.
- **No typed reference to type 6 exists:** no type-7 resource in `ironman.drm` has a slot-1 or slot-2 reference to type 6.
- `7:13` (SoundPlex data): 1,695 DTPs in Iron Man; u32 `+0x00` is a **kind** (6 ×1473, 13 ×99, 0 ×59, 8 ×48, 9 ×11, 7 ×5); the slot-5 id at `+0x10` is the record's own id in all 1,695; there are no strings. It is not a "node types 0–16" graph in the way earlier notes described.
- `7:19` type-0 events with flags `0x50/0x54/0x58` (1,437 in Iron Man): `+0x0C` holds a `7:113` id (e.g. 1457816); that `7:113` record (body 2,312) has **57 entries of 0x28 bytes** from `+0x20`, each with a small slot-5 id at entry `+4` (values 1..57). `+0x10` is a small id; `+0x18` is the event list's own id. HYPOTHESIS only: event → 7:113 entry → sound or FX.
- **Sound components (Iron Man core 7:1185092):** `sound 7:250819` (body 636, `+0x00` = 11, 24 pointers, 18 slot-5 ids) reaches `7:13` kinds 6, 0, and 13. `soundskeletal 7:250822` (body 2,960, `+0x00` = 1) reaches `7:13` kind-7 records. `statecontrol 7:250826` has 163 slot-5 ids: 91 are `7:42`, 34 are `7:43`, 13 are `7:113`, 13 are absent, and **12 exist only as type 6** (3363–3366) inside small blocks of u32 opcode-like words at `+0x24` or `+0x84` (48–264 bytes, no strings). Those 12 are the **only unambiguous type-6 references** in `ironman.drm`; HYPOTHESIS: a statecontrol script op naming an FSB5 bank.
- `7:107`: 14 per DRM, 20 bytes each and **not a DTP** (no relocation table): `{u32 0x12/0x16/..., f32 1.0, f32 100.0/1000.0, …}`; referenced as slot-2 externals from `7:109` (11) and `7:114` (5). HYPOTHESIS: small parameter records, not sound references.

**Consequence for modders:** do not assume a typed sound reference path exists in `7:19` or `7:13`. In live test 4 (§46.5), replacing a type-6 FSB5 bank loaded without crashing, but the custom 720 Hz zap chime was not clearly audible (vanilla `6:971` header uninspected; OPEN).

## 18. Shader libraries (`type 9`, DXBC)

**FACT** (executable and shipped-data evidence).

- A `type 9` section is a shader library: a container of **DXBC** programs (VS/PS/CS/GS/HS/DS) with an index table. The name "ShaderLib" is the engine's.
- Each DXBC program is standard Microsoft DXBC: `DXBC` header, checksum, chunks (`RDEF`, `ISGN`, `OSGN`, `SHDR`/`SHEX`, `STAT`, …).
- A material's passes reference shader libs and technique/entry pairs; the library must be in the same DRM and **before** the material.
- **PC shader libs keep their PC identity and location.** In the Spider-Man port, PS4 programs are translated into PC DXBC and packed as new libraries. For new effects/heroes, clone existing PC libs where possible; a new shader must be a valid DXBC program matching the same pipeline and signature.
- PS4→PC translation notes (attribute map, stream remap for `NORMAL0`, skin-weight denormal root cause, cb0/cb1 handling, entry tables) are in §47.

## 19. Materials (`type 10`)

**FACT** (executable and shipped-data evidence).

### 19.1 Layout

- The material body is a fixed header whose main magic is `DtaM` at **+0x94** (verified on Iron Man classic materials).
- **Pass pointer slots:** `+0x98 + 8k` for `k = 0..7` (null = unused pass; slot 0 is a depth/shadow pass with only a vertex stage). Each pass record is **0x118 bytes**.
- **Pass record:** `+0x08` vertex-stage ShaderLib ref, `+0xC8` pixel-stage ShaderLib ref, `+0xD0` u8 texture count (+ padding), `+0xE0` pointer to the texture table, `+0xE8` u32 count of float4 material constants, `+0xF0` pointer to the constants block ("cb3": tint, UV scale, …), `+0xF8` four further constant-block pointers, `+0x30` shared-block pointer.
- **Texture slots:** **24-byte entries**: `+0x00` texture ref `(5, id)`, `+0x08` u32 class (0/1/2; 1 seen on sRGB albedo), `+0x0C` f32, `+0x10` f32, `+0x14` u8 shader slot, `+0x15` u8 `0xFF`, `+0x16` u8 flags, `+0x17` u8 filter.
- The material has external references to: shader libraries (`type 9`), textures (`type 5`), and sometimes other helpers. All must be declared in the same DRM. The DRM section list must put shader libraries **before** the material.
- Some materials carry a PCD/UI tail used by UI-only material variants.
- **Material slot mapping for copies:** when cloning a suit, the material-index mapping from the template must match one-to-one (e.g. Iron Man MarkIVIconic has 21 material slots while Kate Bishop's suit has 24). A slot-count mismatch between template and body fails binding.
- Unofficial port note: in the classic Spider-Man PS4→PC body port mod, the material slot limit truncated extra slots. Check material slot count when reusing any body mesh.

### 19.2 Layered suit materials and swatches

**FACT (offline)** unless marked otherwise: read from shipped materials and their pixel shaders, not from a running game.

Most hero suits are not painted as one big texture. A **layered material** combines two kinds of texture:

- **Outfit maps**, made for one outfit and laid out on its UVs (tiling 1): a layer mask that says which layer goes where, a colour map, a normal map and a shading mask.
- **Swatches**, small tiles of leather, cloth, scratches or grunge that repeat many times over the suit. Many heroes share the same swatch ids.

Browse all 868 swatch sets with pictures: [swatch gallery](swatches/index.html). The same data for scripts: [swatches.json](swatches/swatches.json).

- **What was scanned:** 969 hero body-mesh DRMs with 5,491 materials. They use 1,482 swatch textures.
- **What a set is:** textures that appear together in at least 85% of the same materials. A set is our grouping, not a game structure. One layer can need two sets (the Thor Ragnarok leather is S0036 + S0043).
- **Where the tiling is stored:** the shader multiplies the UVs by a material constant (`+0xF0` block). The f32 at `+0x0C` of a texture slot repeats that number. In pass 4 of 3,655 materials the two agree in 35,194 of the 35,735 slots that could be traced (98.5%); another 5,150 slots could not be traced.
- **Exception:** a slot value of `0.004` is not a tiling. Read the constant instead.
- **To change the tiling, change the constant.** That the slot value alone changes nothing on screen is a **HYPOTHESIS**; its purpose is **OPEN**.

Slot names used here and in the gallery come from tracing the pixel shader with VISION:

| Slot | What the tile does |
|---|---|
| `surface` | Roughness and weave relief. Bright yellow, green or cyan tiles are packed data, not colours |
| `normal` | Bumps |
| `base_color` | Colour, which the material then tints |
| `secondary` | Extra shading. To switch it off use a white texture (`73129`), not black |
| `mask` | Scratches, dirt, grunge |

### 19.3 How to use a swatch

The easiest way is to copy a game material that already works and swap its tiles.

1. **Pick a set** in the gallery and note its texture ids, slots and tiling.
2. **Copy a layered material** and give the copy a new id. Thor's Ragnarok vest `10:3895431` (`charactermesh__thor__ragnarok_o17__body__body__default`) is a good start; its layers are listed in §19.4.
3. **Replace every outfit map** with your own. A map left from the donor shows the donor's UV pattern on your suit.
4. **Swap the swatch ids slot for slot:** surface for surface, normal for normal, colour for colour. Do it in every pass that lists the old id.
5. **Set the tiling constant** of that layer. Start with the set's usual tiling. If the texture density of your UVs differs: `your tiling = donor tiling x donor UV density / your UV density`, with density in UV units per centimetre of surface.
6. **Declare every swatch** you use in the DRM that holds the material (§19.1, §12).
7. **Check it in game.** The gallery ball does not show final size, colour or shine.

Example: canvas (S0019) on the base layer of the vest, written for VISION's `mod.json`. Names in capitals are your own textures.

```json
{
  "name": "my_canvas",
  "copy_of": 3895431,
  "textures": {
    "174364": "MY_LAYER_MASK",
    "174360": "MY_COLOUR",
    "174362": "MY_NORMAL",
    "174336": "MY_SHADING",
    "99694": 85130,
    "99578": 85099,
    "99210": 85129
  },
  "params": { "pass4.c14.xy": [10.0, 10.0] }
}
```

Common problems:

| You see | Likely cause |
|---|---|
| Strange shapes or a ghost pattern | An outfit map of the donor is still in use |
| Weave far too large or too small | Tiling copied without correcting for UV density |
| Bright yellow or green cloth | A packed `surface` tile was put in a colour slot |
| Flat black | A `secondary` tile replaced with black, or a layer mask whose smaller mips lost their colour channels |
| Right texture, wrong shine | Roughness offset of that layer (`pass4.c20.x` for the vest's base layer; higher is more matte) |

### 19.4 Worked reference: Thor Ragnarok vest `10:3895431`

**FACT (offline)** for ids, constants and tilings (pass 4). The mask channels were measured offline by rendering with the game's shader.

| Layer mask (`174364`) | Layer | Surface / normal / colour | Tiling constant | Shipped tiling |
|---|---|---|---|---|
| all channels 0 | layer2 (base) | `99694` / `99578` / `99210` | `c14.xy` | 15 |
| red | layer3 | `86564` / `86595` / `86597` | `c9.xy` | 10 |
| green | layer5 | `83529` / `83395` / `73129` | `c10.zw` | 9 |
| blue | layer1 | `104091` / `104095` / `104050` | `c12.zw` | 15 |
| alpha | layer4 | `86564` / `86595` / `86597` | `c11.zw` | 3 |

- **Outfit maps to replace:** `174364` layer mask, `174360` colour, `174362` normal, `174336` shading. For a part made of one material, use a layer mask that is 0 in all four channels, alpha included.
- **Colour:** the base layer takes its colour from the colour map `174360`. The other four layers ignore that map and use tints: layer1 `c0`, layer3 `c2`, layer4 `c3`, layer5 `c4`.
- Layers 3 and 4 share the same ids, so swapping by id changes both.
- **PLAYER CONFIRMED** on a custom suit using this material with S0036 + S0043 and its own colour map: "the top is maybe a bit too shiny. but the swatch looks good". Raising `c20.x` makes it more matte.

### 19.5 Common swatch sets

Descriptions come from looking at the tiles, except where the table says **Seen in game**. The other sets are in the [swatch gallery](swatches/index.html).

#### Leather and suede

| Preview | Set | Looks like | Texture ids | Usual tiling |
|---|---|---|---|---|
| ![S0036](swatches/previews/S0036.jpg) | [S0036](swatches/index.html#S0036) | fine pebbled leather grain (Thor Ragnarok vest), goes with S0043. **Seen in game:** With S0043 on another suit: reads as real leather. | `99694` surface, `99578` normal | 10, 15, 25 |
| ![S0043](swatches/previews/S0043.jpg) | [S0043](swatches/index.html#S0043) | brown leather colour (Thor Ragnarok vest), goes with S0036. **Seen in game:** With S0036 on another suit: reads as real leather. | `99210` colour | 10, 25, 20 |
| ![S0011](swatches/previews/S0011.jpg) | [S0011](swatches/index.html#S0011) | chunky brown leather (Captain America Endgame). **Seen in game:** Chunky flakes; rejected as leather for another suit. | `84975` surface, `84942` normal, `84958` colour, `84954` secondary | 20, 10, 30 |
| ![S0015](swatches/previews/S0015.jpg) | [S0015](swatches/index.html#S0015) | dark worn leather, bumpy normal | `81629` surface, `81623` normal, `145339` colour | 10, 15, 20 |
| ![S0037](swatches/previews/S0037.jpg) | [S0037](swatches/index.html#S0037) | soft suede / felt (Thor default). **Seen in game:** On another suit: looks like felt, not leather. | `122182` surface, `122214` normal, `122232` colour, `122200` secondary | 30, 20, 50 |
| ![S0042](swatches/previews/S0042.jpg) | [S0042](swatches/index.html#S0042) | tan suede/leather | `122198` surface, `122185` normal, `122259` colour, `87344` secondary | 30, 50, 20 |

#### Cloth and knit

| Preview | Set | Looks like | Texture ids | Usual tiling |
|---|---|---|---|---|
| ![S0006](swatches/previews/S0006.jpg) | [S0006](swatches/index.html#S0006) | canvas / fabric, tan colour | `85084` surface, `85093` normal, `85135` colour | 20, 30, 15 |
| ![S0019](swatches/previews/S0019.jpg) | [S0019](swatches/index.html#S0019) | olive-brown canvas | `85130` surface, `85099` normal, `85129` colour | 10, 20, 30 |
| ![S0029](swatches/previews/S0029.jpg) | [S0029](swatches/index.html#S0029) | fine basket weave | `85277` surface, `85278` normal, `85279` colour | 40, 30, 50 |
| ![S0030](swatches/previews/S0030.jpg) | [S0030](swatches/index.html#S0030) | chunky basket weave | `85022` surface, `85146` normal, `85064` colour | 200, 60, 70 |
| ![S0033](swatches/previews/S0033.jpg) | [S0033](swatches/index.html#S0033) | diagonal twill (denim-like) | `85458` surface, `85580` normal, `85460` colour | 250, 200, 100 |
| ![S0078](swatches/previews/S0078.jpg) | [S0078](swatches/index.html#S0078) | diagonal twill (Captain America Endgame) | `85260` surface, `85261` normal, `85262` colour | 70, 30, 35 |
| ![S0041](swatches/previews/S0041.jpg) | [S0041](swatches/index.html#S0041) | diagonal ribbed stripes | `84973` surface, `84972` normal, `84940` secondary | 70, 10, 50 |
| ![S0027](swatches/previews/S0027.jpg) | [S0027](swatches/index.html#S0027) | knit weave | `85204` surface, `85205` normal, `85207` secondary | 100, 80, 130 |
| ![S0047](swatches/previews/S0047.jpg) | [S0047](swatches/index.html#S0047) | vertical rib knit | `86793` surface, `86770` normal, `86906` secondary | 50, 100, 80 |
| ![S0017](swatches/previews/S0017.jpg) | [S0017](swatches/index.html#S0017) | navy fabric | `85248` normal, `85249` colour, `85247` secondary | 10, 15, 20 |
| ![S0039](swatches/previews/S0039.jpg) | [S0039](swatches/index.html#S0039) | light blue fabric | `85323` surface, `85324` normal, `85325` colour, `85326` secondary | 30, 10, 20 |
| ![S0031](swatches/previews/S0031.jpg) | [S0031](swatches/index.html#S0031) | dark olive fabric, cloudy mask | `85148` surface, `85106` normal, `145342` colour | 10, 15, 50 |
| ![S0005](swatches/previews/S0005.jpg) | [S0005](swatches/index.html#S0005) | grey-brown grunge fabric set (colour, normal, mask) | `83592` surface, `84985` normal, `83597` colour | 10, 20, 5 |

#### Other surfaces

| Preview | Set | Looks like | Texture ids | Usual tiling |
|---|---|---|---|---|
| ![S0009](swatches/previews/S0009.jpg) | [S0009](swatches/index.html#S0009) | light material with fine cracks. **Seen in game:** At tiling 10 on large plates it reads as concrete. | `83607` surface, `83604` normal, `83606` colour | 20, 10, 15 |
| ![S0035](swatches/previews/S0035.jpg) | [S0035](swatches/index.html#S0035) | grey speckled material | `85087` surface, `85060` normal, `85140` colour, `85019` secondary | 20, 15, 10 |
| ![S0048](swatches/previews/S0048.jpg) | [S0048](swatches/index.html#S0048) | rust-orange worn leather/metal | `84945` surface, `84968` normal, `84948` colour | 20, 10, 11 |
| ![S0024](swatches/previews/S0024.jpg) | [S0024](swatches/index.html#S0024) | colour variation, brown | `86564` surface, `86595` normal, `86597` colour, `86665` secondary | 10, 20, 15 |

#### Detail normals, wear and dirt

| Preview | Set | Looks like | Texture ids | Usual tiling |
|---|---|---|---|---|
| ![S0001](swatches/previews/S0001.jpg) | [S0001](swatches/index.html#S0001) | generic micro normal (near flat), used everywhere | `84981` detail normal | 10, 20, 30 |
| ![S0003](swatches/previews/S0003.jpg) | [S0003](swatches/index.html#S0003) | subtle generic normal | `80015` normal | 10, 20, 15 |
| ![S0044](swatches/previews/S0044.jpg) | [S0044](swatches/index.html#S0044) | fine detail normal | `83529` surface, `83395` normal | 50, 30, 5 |
| ![S0004](swatches/previews/S0004.jpg) | [S0004](swatches/index.html#S0004) | scratches + dirt mask | `81641` mask | 10, 15, 20 |
| ![S0010](swatches/previews/S0010.jpg) | [S0010](swatches/index.html#S0010) | scratched/worn mask | `81818` mask | 10, 15, 20 |
| ![S0020](swatches/previews/S0020.jpg) | [S0020](swatches/index.html#S0020) | fine scratches mask | `83549` mask | 10, 15, 5 |
| ![S0002](swatches/previews/S0002.jpg) | [S0002](swatches/index.html#S0002) | grunge / variation mask | `80004` surface | 10, 20, 15 |
| ![S0007](swatches/previews/S0007.jpg) | [S0007](swatches/index.html#S0007) | soft cloudy variation mask | `83515` surface | 10, 20, 30 |
| ![S0008](swatches/previews/S0008.jpg) | [S0008](swatches/index.html#S0008) | blotchy variation mask | `81628` mask | 5, 10, 3 |
| ![S0023](swatches/previews/S0023.jpg) | [S0023](swatches/index.html#S0023) | heavy grunge mask | `145338` mask | 5, 10, 12 |
| ![S0026](swatches/previews/S0026.jpg) | [S0026](swatches/index.html#S0026) | grunge mask | `145341` mask | 5, 10, 15 |
The previews are our own renders of the tiles on a ball, always at the same scale. The game's texture files are not part of this repository; export them from your own copy of the game by id.

## 20. Object, model, DNADB, and type 13 (`types 11–13`)

### 20.1 Type 11 Object

- An object section describes an entity/prefab: a list of components and/or a reference to a hub-like object data. For world objects (`wp_*`, `pr_*`, `fx_*`), the object carries the components that make it behave as a weapon origin, projectile, FX emitter, etc.
- Hero objects are not type 11: they are hub DTPs (subtype 114, §29). Type 11 objects appear as zone objects and referenced actors.
- Object data is reached in zones via type-14 sub-103 descriptors (§21).

### 20.2 Type 12 Model (render resource)

**FACT** (executable and shipped-data evidence).

Subtypes of type 12:

1. **Subtype 26 — model record (`.mamodel`):** its relocation table's external `Model` ref names the mesh data (subtype 27) and external `Material` refs, ordered by body offset, are the **material slots**. `FUN_14142b0c0` reads `model+0` → mesh, `*(model+0x10)+8+i*8` → material `i`, `*(model+8)+8+i*8` → optional ref `i`.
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
- **254 hero meshes bind** to the skeleton system (out of the hero mesh census); binding uses the skeleton's permutation/mapping tables (§39).
- **Hero bodies live in `hybrid_*` DRMs** (suit/body packages), not always in the hero's main DRM. A hero DRM holds the hub and gameplay data; the body mesh + materials + textures are in separate outfit/body DRMs referenced by variant/outfit entries.
- Mesh names matter: `charactermesh__<hero>__<slot>__<part>__…__versionNN`. The engine's mod-outfit gate (`archive id ≥ 12`) looks for `charactermesh__` paths when binding active outfits.
- PS4 Nesh differences: some vertex formats, normal encodings, and LOD flags differ from PC. A type-12 resource that does not start with `Nesh` is not mesh data (e.g. subtype 126 is `DNADB`).

### 20.3 Type 13 Enlighten

- Type 13 is **Enlighten** (lighting/global-illumination data), not a collision mesh. The handler table has no collision-mesh section type. Physics collision for projectiles and world queries uses native runtime queries, and hero gameplay hit volumes are move-event contact volumes (opcode 3, §35).
- Type 13's internal layout is not researched; hero mods do not need it.

## 21. Zones and biomes (`types 14, 16`)

### 21.1 Type 14 Zone

- A zone DRM (`zonelist.ids` maps zone ids to DRM file names) contains a type-14 **ZoneSection** whose id equals the zone id.
- The zone section lists zone objects (`zp_*`, `wp_*`, `pr_*`, `hero_*`, hubs, etc.). In the hero chain: `variant +0x08` is a u16 zone id → `ids\zonelist.ids` → `<zone>.drm` → type-14 ZoneSection → hub (`7:<hub id>`, subtype 114) → components.
- Zone object descriptors are DTP **subtype 103** records inside the zone data. They declare objects such as `wp_spiderman_animated_web_right` or `pr_ironman_rocket`.
- Unofficial port mod lesson: the PS4→PC Spider-Man port mod (archive `20`) added zone descriptors for two web DRMs (`14:21224`, `14:21225`). Removing them did not fix the `World::AcquireEntity(21224, true)` crash; no payload referenced those type-14 IDs. The crash came from a missing entity registry entry; a null-entity guard at `0x13B74C0` avoids it (see §47).

### 21.2 Type 16 Biome

- Biome data (environmental/zone biome settings). Named only; not needed for hero work.

## 22. AnimLib (`type 15`)

**FACT** (executable and shipped-data evidence).

AnimLib is the bridge between animation IDs used in graphs and the actual type-2 clips.

### 22.1 Layout (verified on `1172581` and `250708`)

- Header: **0x28 bytes**: `+0x00` owner id (slot 5), `+0x08` and `+0x18` both point to the entry array at `0x28`, `+0x10` u32 count. Body size = `0x28 + 0x20·n` exactly.
- Entries: **0x20 bytes** each:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Clip id (slot 5; a type-2 section id in 1873/1873 and 1060/1060 entries) |
| +0x04 | u32 | `−1` on disk (no exceptions); resolved at bank load to the clip id if the clip is resident, else `0xFFFFFFFF` |
| +0x08 | u64 | Optional slot-2 external to a `7:19` event list (1383 / 855 entries) |
| +0x18 | u32 | Flags: `0x21` in 1677/1873; also `0x33`, `0x34`, `0x52`, `0x74`, `0x72` |

- `AnimLibSection` vtable slot 12 (`FUN_1415B0D30`) runs on bank load: it calls `FUN_1412F7560(rows + 0x18, count + 0x10)` and registers the bank by section id (`FUN_141237F00` into `DAT_14321DF90`). For each 0x20-byte row it sets `+0x04 = +0x00` if `DAT_1433E0B60[clip] != 0` (clip loaded), else `0xFFFFFFFF`; a zero clip id also gets `0xFFFFFFFF`.
- Note: if an entry array is 16-byte aligned (starting at `+0x30` instead of `+0x28`), both `+0x08` and `+0x18` header pointers must point at that aligned offset.

- The runtime lookup `clip_id → DAT_1432b58f0[clip_id]` is done by `FUN_14122daa0` → `FUN_14122cc80` (bank lookup) and `FUN_1415b0d30` / `FUN_1412f7560` (AnimLib init).
- Example hero banks: Iron Man slot 11 uses graph `7:1449601` and bank `7:250708`; Widow uses graph `7:1445920` and bank `7:1445921`; shared pool graph `7:1934549`. `animated` holds up to 28 layer slots per hero (see §29, §38).

## 23. Localized strings (`type 17`)

**FACT** (executable and shipped-data evidence).

- Type-17 sections hold a relocation table of 16 internal pointers (`ref_size = 0xA0`, counts `(16, 0, ...)`, padded with `0xCC`), body `+0x00 u32 = 16`, `+0x08` array of 16 `u64` pointers to string records (`u32 length` + encoded UTF-8 including NUL, 4-byte aligned; identical strings share one record).
- Language slot indices: 0 English, 1 French, 2 German, 3 Italian, 4/5 Spanish, 6 Arabic, 7 Portuguese (Brazil), 8 Polish, 9 Japanese, 10 English (copy), 11 Korean, 12/13 Chinese, 14 Russian, 15 Czech. Bytes decode via the 6-step transform in §13.1 (`FUN_14173c880`).
- Lookup path: `FUN_14173b5b0(id, outFlag)` (`-1` → `"INVALID STRING ID"`, `0` → empty, MKB active → remaps through the 82 pairs in `7:91385`, then `FUN_14173c950(id)` → `LocalStringSection` vtable `+0x70` → `FUN_14173c880` + `FUN_14173c680` token expansion for `[IA]` tokens like `[UI_Menu_Continue]`; null → `"ERROR OUT OF TABLE RANGE"`).
- `globallocalization.drm` contains DTP `7:91385`, the global string key map: **2,173 entries plus 82 remap pairs**, mapping hashed string keys to `(section id, offset)` in the string tables. Across 15 core DRMs (`globallocalization`, `globalplayablecharacterdata`, 13 hero DRMs) there are 5,540 unique type-17 IDs (95 duplicated, all byte-identical).
- To add text without touching stock tables, allocate a new type-17 ID (stock stays `< 60,000`; `0xFFFFFFFF` neutral locale mask applies across all languages) and update the referencing UI/roster/skill fields.

## 24. Event lists (`7:19`), FX data (`7:32`), cameras (`7:42`, `7:43`)

### 24.1 `7:19` event lists (DATFXA)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

Two different things carry "events". Do not confuse them:

1. **MeleeMove timeline events** — fixed 0x68-byte records inside the move table, 41 opcodes (§35).
2. **`7:19` animation event lists** — variable-length typed records referenced from AnimLib entries and elsewhere, terminated by a `u16 0xFFFF` sentinel.

Observed layout facts for `7:19` lists:

- A list is a sequence of typed entries ending with `u16 0xFFFF`.
- Entry types observed: `0`, `1`, `2`, `5`, etc. Each begins with a small header (type, flags, size) followed by payload.
- Flags value `0x60` appears on entries.
- **Sound entries** use a **32-byte header** before their sound event reference.
- The list's entries are consumed at runtime by the animation event dispatcher; type-0 events with flags `0x50/0x54/0x58` hold a `7:113` id at `+0x0C` (see §17.2; the route from there to type-6 banks is OPEN).
- Full per-type payload layouts beyond types 0, 1, 2, 5 and the 32-byte sound header remain **OPEN**.

### 24.2 `7:32` particle FX data

**FACT (partial)** (executable disassembly, shipped bytes, and offline round-trips).

- **Container & emitter array:** DTP subtype `32` (`7:32`) holds a relocation prefix followed by the body. Body `+0x02` is the `u16` emitter count (typically `1–200`), and `+0x08` is a relocated pointer to the emitter record array, stride **`0xA0` (160 bytes)**.
- **Emitter module slots:** each 8-byte slot inside an emitter record points to a fixed-size module block:

| Slot offset | Size (B) | Role |
|---:|---:|---|
| `+0` | `24` | module |
| `+8` | `32` | module |
| **`+16` (`0x10`)** | `56` | **Colour** (links to external colour-curve block) |
| **`+40` (`0x28`)** | `640` | **Main** |
| `+48` (`0x30`) | `120` | module |
| `+56` (`0x38`) | `40` | module |
| **`+64` (`0x40`)** | `112` | **Size** |
| **`+72` (`0x48`)** | `40` | **Physics** |
| `+80` (`0x50`) | `56` | module |
| `+88` (`0x58`) | `112` | module |
| `+96` (`0x60`) | `48` | module |
| `+104` (`0x68`) | `56` | module |
| `+112` (`0x70`) | `56` | module |
| **`+120` (`0x78`)** | `56` | **Velocity** |
| `+128` (`0x80`) | `80` | module |
| `+152` (`0x98`) | `56` | module |

- **Colour-over-life LUT:** the colour module (`+0x10`) points to an external curve block whose offset **`+0x7C` (124)** holds a **31-entry colour LUT**, 4 bytes per entry in **`B, G, R, A`** order (little-endian `0xAARRGGBB`). When recolouring, preserve alpha-over-life and check for **shared curve blocks** (one curve block can be referenced by multiple modules inside a `7:32` set; editing it affects all referencing modules).
- **Safe cloning & remapping:** never recolour a shared stock `7:32` FX set in place. Clone it under a fresh ID, remap all `c1` (type-7), `c2` (type-7), and `c5` references inside both the cloned FX sets and local non-FX DTPs, and only modify bytes outside relocation slots so section sizes stay unchanged. *(Offline test note: a custom-mod recolour pass cloned 395 `7:32` sets → `106,616` emitters / `319,848` LUT refs, with `236` shared colour curves skipped to avoid leaking edits and `25` non-emitter sets left untouched.)*
- **Connection to runtime:** `7:32` resources are started by `FUN_141576bf0` (`cdc::FXFXAPlay`), reached through `fxeventhandler` (`0xbac5a9aa`) and `fxtarget` (`0xd405b931`); see **§41** for the full dispatch path, timeline stream, ActionGraph nodes, and verified `FxEvent` names.

### 24.3 Cameras (`7:42`) and camera shakes (`7:43`)

- `7:42` camera definitions (shot/follow/exploration/aim settings, FOV, offsets, damping) and `7:43` camera-shake definitions (amplitude, duration, frequency curves). Used by heroics, cinematic hits, and champion/heroic camera actions.
- Live evidence: heroics trigger camera events by name, e.g. `Camera_Ironman_Heroic_Support_Start/Stop` (from the `7:19` event list referenced by the EMP bank entry `1060`), proved in live test 3E (§46).
- Hero camera controllers (runtime): `ExplorationCameraController` RVA `0x1A5B9C0`, `AimCameraController` `FUN_141A68BB0` (used by scaling mods such as the Wasp mod's Giant Form; see §42).

## 25. Roster, damage, loot, and other DTP subtypes

Short entries; full layouts in the linked chapters.

| Subtype | Role | Notes |
|---|---|---|
| 25 | GPCD roster (`7:1133877`) | 13 records × `0x248`; full layout §28 |
| 74 | DialogueSheet | Dialogue lines/cues and subtitles; named only |
| 80 | DamageInfo | Full layout §36 |
| 90 | LootTable | Gear/loot rolls; named only |
| 99 | DynamicPercussionData | Dynamic music/percussion cues; named only |
| 105 | Skeleton | Full layout §39 |
| 106 | StateGraph | Full layout §33 |
| 109 | Generic component | Most hub components are sub-109 DTPs; layout depends on the component (§30) |
| 114 | Hero hub | Component map (§29) |
| 121 | SpeedTreeTextures | Named only |
| 124 | Unknown | OPEN |
| 126 | DNADB / RigLogic | Facial rig data |

Other data families that appear in DTPs:

- **Trait/skill data** `7:1140227`: 5,601 trait/cost records, stride `0x260` (see §43).
- **Input bindings** `7:1127155` (subtype 15): 6 binding schemes, 0x48-byte scheme entries, 0xF0 action rows (§31).
- **PowerMeter** per-hero DTP, e.g. Iron Man `7:250811`: 33 meter entries, 20,464 B raw (§42.2).
- **Global localization** `7:91385`: key map (§23).
- **Zone object descriptors**: subtype 103 (§21).

## 26. UI resources (GFx, Flash, HUD)

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- Menus and HUD are built on Scaleform/GFx (Flash movies). The game ships GFx movie packs in DTP resources named for UI modules (e.g. `ingame_menus`, `global_menus`). Standard Flash/SWF decompilers can inspect the embedded GFx movies.
- UI DTPs hold a list of movie/resource entries with PCD tails; UI textures use the PCD header `0x0003C1CD` (40 bytes, `BC1` = `0x45`, `BC3` = `0x4A`, see §16).
- **Power meter HUD** is driven by the hero's PowerMeter DTP (`§42.2`): meter segments and values are read from DTP rows; row 11/12/13/25 carry hero name strings at `+0xB8`/`+0x98` (the `ReadHeroCharName` path).
- **Roster screen/UI:** hero selection, preview, and portraits use the roster row's name SID (`+0x18`), card text (`+0xD8`), inline card art (`+0x40/+0x48`), and UI pointers (`+0x48`, `+0x70`, `+0x90`, `+0xB8`, `+0xE0`, `+0xE8`, `+0xF8`); the list is built from availability-gated rows (§28.3). There is no `+0x218` icon field used by the roster UI (though `+0x210/+0x218` stores 3 × `0x20` heroic enhancement entries with no traced exe reader; see §43). Outfit card art uses outfit records, `globaloutfitdata` DTP `1138808`, and catalog nodes. The roster-selection slot 52 (`RVA 0x233E820`) is preview-only; the actual equip path is `RVA 0x22F2070`.
- **Skill UI:** skill cards bind through Scaleform GFx (`FUN_14135c6e0` for skill icons; `CosmeticVendor_Type_%s_thumbnail_%s` at `0x1421badb0`; `SetHeroCardData` at `0x14221f4e0`). Card image IDs are texture IDs (e.g. slot 217 → `3779141` / `3779052`, slot 161 → `3779142`). On-screen verification of custom skill cards remains OPEN (one modified text+icons build reached loading tips and exited with code 5).

# Part IV — Characters

## 27. The character chain from roster to animation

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
- **FX:** MeleeMove `+0x28` (`evMeleeTerrainHit` FX event ID; `+0x24` copied with timeline sharing) → `fxeventhandler` (`FUN_141f02de0`) → `cdc::FXFXAPlay` (`FUN_141576bf0`) → FX particle `7:32` (§24.2, §41). `7:19` event lists also trigger FX, sound, and camera.
- **Weapons/projectiles:** timeline opcode 1 spawns a projectile; the weapon is chosen by socket selector from the hero's attachment data; the spawned object carries physical/projectile/projectileresponse components (§40).
- **Meter/heroics:** `powermeter` rows, statecontrol definitions, and opcode `0x13` timeline events drive energy, heroics, and forms (§42).

## 28. The playable-character roster (`7:1133877`, subtype 25)

**FACT** (executable and shipped-data evidence).

- Location: DTP `7:1133877` (subtype 25) in `pcx64-w\globalplayablecharacterdata.drm` (primary section: Object 62, sub 30). The container is about 3.4 MB; the port measured 1,754,608 B for the PC body and 3,435,256 B for PS4 — confirm with the parser.
- Body `+0x00` is a c0 pointer to the main struct: u32 flags, then `{ptr, u64 count}` arrays at `+0x08` (**roster, 13**), `+0x18` (1), `+0x28` (`603 × 0x38`; no direct exe reader in Steam 2.8.2), `+0x38` (8 skill categories), `+0x48` (31), `+0x58` (3).
- At runtime the executable keeps the main struct in **`DAT_144d96e18`**: `+0x08` record pointer, `+0x10` **u8 count**, stride **0x248**. Getters: `FUN_141ec6410` index→id, `FUN_141ec6450` id→index, `FUN_141ec64a0` id→record, `FUN_141ec6500` key4→record, `FUN_141e78ff0` default traits. 117 functions read it or its getters.
- **Vanilla PC has 13 records of 0x248 bytes each**: 12 heroes plus Hulkbuster at index 6. `AV1_SpiderMan` is already record 10 in vanilla archive 11; the executable's licence table simply has no Spider-Man licence. Row 0's body starts at `+0x18` (the rows are not each 16-byte aligned; the row array's `REC + 8` tail block is 16-aligned — important when appending rows).

### 28.1 Record fields (0x248 bytes, relative to the record start)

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
| +0x1A4 / +0x1A8 | count / ptr | Base stat entries (stride `0x28`): `FUN_141aee310` maps byte `+0x04` via `FUN_141ec69e0` into `globalcharacterstatdefines` (`7:1140222`, stride `0x70`, stat ID `+0x2C`) |
| +0x1B0 / +0x1C0 | ptrs | `60 × 0x10` shared enhancement list / `50 × 0x10` placeholder list (no exe reader found in Steam 2.8.2) |
| +0x1E0 / +0x1E8 | ptr / count | Default traits (`0x30` bytes each, `u8` count; `FUN_141e78ff0`) |
| +0x1F0 / +0x1F8 | ptr / count | Skill categories (`0x118` bytes each; see §43.2) |
| +0x210 / +0x218 | ptr / u32 | `3 × 0x20` heroic enhancement entries with skill-name pointers (no exe reader found across all 100,021 decompiled functions) |
| +0x48, +0x70, +0x90, +0xB8, +0xD8, +0xE0, +0xE8, +0xF8 | ptrs | UI texture/string pointers (e.g. `scaleform\sharedtextures\Characters\Iron_Man`, `Character_IronMan`) |

The **ownership mask** is not a record field: `FUN_141dae330` builds a **u64 bitmask indexed by record index** (owner `+0x340`), so at most 64 heroes can be distinguished by the HERO ROSTER screen. Licence ids use a case-insensitive Murmur3-x64-128-style hash with seed `len^8` over `"dlc"`, `":"`, and the licence name. Licence names come from `.nfo` `license` lines and must appear in the executable table at `PTR_s_bigfile_000_142ae6ff0` for an archive name-prefix match.

### 28.2 Vanilla roster (archive 11) and the unofficial Spider-Man port delta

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
- **Custom-hero mod example (Wasp — not vanilla):** hero id `1599128512` (`0x5F50C3C0`), hero number `0x08`, object `21984`, appended at index `13` (`Wasp`, `key4 = 0x801908e3`, `+0x108 = 0`, `+0x11C = 1`).
- **Unused hero numbers (`+0x00`, `u8`):** only five non-vanilla values `≤ 0x12` work safely: **0x05, 0x08, 0x09, 0x0A, 0x0C** (5, 8, 9, 10, 12). **`0x0E` (14) hung the game.**
- **Identity in saves:** the 32-bit `hero_id` at `+0x08` is what the save stores; changing it orphans saved hero selection/progress.
- **Single-table override rule:** because `globalplayablecharacterdata` (`7:1133877`) is one global table, multiple custom heroes installed simultaneously must be combined into a single roster table published by the highest-priority mounted package (each hero still ships its own assets).

### 28.3 How the HERO ROSTER screen decides who appears

- The main-menu hero roster is `Menu_CharacterSelect` in `global_menus` GFx resource **2639468** (root `menu_characterselect`); C++ state `UiMenuStateCharacterSelect`, state id **0x20** (enter `FUN_1421dcd70`, update `FUN_14220e0e0`, populate `FUN_14221a860`). It is not the Social "Roster" page.
- Populate loops the roster table (`DAT_144d96e18`, u8 count at `+0x10`, records at `+0x08`, stride `0x248`) and includes a row if **availability bit `roster_index` in the profile's u64 mask (`FUN_141d91ed0` → `+0x340`) is set** OR the fallback `FUN_14211ab50` returns true (only when `+0x108 != 0` and the profile's default/selected hero id equals `row+0x08`).
- Availability mask build (`FUN_141dae330` → `FUN_141fb8de0`): `+0x11C != 0`; story gates `+0x120/+0x124` and `+0x128/+0x12C`; special gate fields `+0x130`, `+0x131`, `+0x134` against session state; `row+0x04` key4 must be in the session's allowed-hero list (when that list exists); and if `+0x108 != 0`, the licence must be owned. Fail = the hero is omitted entirely, not shown locked.
- UI reads: name SID at `+0x18`; card text at `+0xD8`; list card art from the inline string at `+0x40/+0x48` (`null` = no async card art and immediate enable). GFx `AddHero` places 3 cards per row and has no fixed hero count: **no GFx edit is needed to add heroes**. The mask allows at most 64 indexed heroes.
- Custom-hero checklist: append a valid 0x248 row (unique hero id, key4, hero number; total indexed ≤ 64); make availability pass (`+0x11C = 1`; no licence or an owned one; copy story gates from a hero that passes in the intended state; key4 allowed by the session list); provide entity bootstrap data (`+0x1E0` default traits, `+0x170` variants, appearance/outfits, stats/skill data); set `+0x18` name SID and safe `+0xD8`/UI pointers (verified on custom-hero mods); give variants the new hero's own names/fallbacks. Refresh happens on session/roster events; the list rebuilds on enter or when empty.

## 29. Variants, zones, hubs, and components

**FACT** (executable and shipped-data evidence).

1. The roster record's variant array starts at `+0x170`. Each variant entry is **0xB8 bytes**; `+0x08` is a **u16 zone id**.
2. Zone id → `ids\zonelist.ids` lists zone DRM names. Open the zone DRM and find the **type-14 ZoneSection** whose section id equals the zone id.
3. The zone contains a reference to the hero hub: a DTP **subtype 114** (`7:<hub>`).
4. The hub's component map starts at `+0x28` (array pointer/count) and `+0x30`: entries `{u64 key, ptr → component DTP}`. The key is `h64(component_name) & 0xffffffff` (32-bit hash). Each component is its own DTP (normally sub 109, some special subtypes).
5. Every vanilla PC hero (and Hulkbuster, and the unofficial Spider-Man port mod) has 51–54 hub components; the 12 core heroes share **51 components**. Hulk 54, Widow 52, Kamala 52, Kate 52 (extra objects/layers); the rest 51. 46 of 52 observed key hashes are named.

### 29.1 Hub and component ids per hero

12 vanilla PC entries (plus Hulkbuster) from `bigfile.update2` (archive `11`), and `AV1_SpiderMan` from the **unofficial PS4→PC port mod** (archive `20`). Columns: hero, DRM stem, zone, hub, meleemove, animated, statecontrol, movesetprofile, powermeter, character, component count.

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
| AV1_SpiderMan *(port mod)* | spiderman | 17204 | 4070160 | 4070106 | 4070079 | 4070126 | 4070107 | 4070113 | 4070086 | 51 |
| AV1_Jane_Foster | jane_foster | 21714 | 3895981 | 3895801 | 3895765 | 3895822 | 3895803 | 3895809 | 3895779 | 51 |
| AV1_WinterSoldier | winter_soldier | 9005 | 2720252 | 2334741 | 2334713 | 2334762 | 2334742 | 2334749 | 2334721 | 51 |

Note: vanilla PC has **13 roster records** (11 playable heroes + Hulkbuster at index 6 + the locked `AV1_SpiderMan` row at index 10 with no PC licence). Spider-Man's zone, hub, and component sections above come from the **unofficial PS4→PC port mod** (`spiderman.drm`, archive `20`), not vanilla PC.

## 30. Component catalogue and layouts

**FACT (partial)** (executable and shipped-data evidence, with items still open).

The hub is the hero's component registry. Each named key maps to a component DTP. Confirmed named keys and their roles:

| Component key | Data | Role |
|---|---|---|
| `meleemove` | `7:109` | Move table (0x428-byte records, timelines, damage refs) |
| `animated` | sub 109 | Animation layer slots {state graph, bank id}; see §38 |
| `statecontrol` | sub 109 | Definitions, states, selectors, transition rows, runtime cache (§32) |
| `movesetprofile` | sub 109 | Combo profiles/groups (§37) |
| `powermeter` | sub 109 | Meter entries and hero name strings (§42.2) |
| `character` | sub 109 | Character identity/base data |
| `characterclass` | sub 109 | Class/archetype data |
| `characterbase` | sub 109 | Base character data |
| `player` | sub 109 | Player controller binding data |
| `controller` | sub 109 | Controller/input behavior |
| `drawable` | sub 109 | Renderable binding (model refs) |
| `attachment` | sub 109 | Attachment/weapon socket data (§40) |
| `physical` | sub 109 | Physics/mass-like properties (§42.3) |
| `damage` | sub 109 | Damage-related data |
| `fxeventhandler` | sub 109, key `0xbac5a9aa` | FX event table / handlers / triggers / conditions (§41) |
| `fxtarget` | sub 109, key `0xd405b931` | FX target data |
| `inventory` | sub 109 | Inventory data |
| `sound` | sub 109 | Sound component (0x18-byte entries) |
| `soundskeletal` | sub 109 | Bone-attached sound |
| `projectile` | sub 109, key `0x190d65dd` | Projectile component (type 1 normal, 3 beam, `+0x4C` FX id) |
| `projectileresponse` | sub 109 | Projectile hit/response rules (§40) |
| `ragdoll` | sub 109 | Ragdoll binding (lead only) |

**All 46 named component keys:** `spatialawareness, soundskeletal, materialswap, squadcontroller, projectileresponse, drawablemodifiers, characterbase, controller, character, interactable, dynamictuning, attachment, markupdetection, animated, concealment, animtarget, sensible, objectnetdata, inventory, ragdoll, powermeter, survivalinstinct, capabilities, interact, bonesprings, statecontrol, health, characterclass, dynamicbones, physical, p2pcommunication, proxy, drawable, scoreattack, radar, meleemove, fxtarget, movesetprofile, sound, forcefield, spawn, player, repulsor, fxeventhandler, targetindicator, damage`. The `repulsor` component is present in all 12 vanilla hero cores (Kate, Hulk, and Widow included); `weapon` and `seize` are in none. The 51 components common to all 12 cores are standard engine scaffolding; Kate Bishop's only non-universal component is `dynamicbones`. Additional key hashes observed: `dae0765f` = `buff`; still unnamed (**OPEN**): `5d8eab4c`, `85f20169`, `6a8eda39`, `a254906e`, `672feed8`, and Hulk-specific `f4b9876c`, `0cab14f1`.

Layout notes:

- The hub map (subtype 114, §29) has `{u64 key, u64 data_ref}` entries. The data pointer is an external `(7, id)` reference resolved at load.
- Component payloads are DTP sub-109 tables. Their internals differ per component: some are fixed structs, some are arrays of rows with relocation pointers and string pointers, some are keyed sub-tables. Always start from the component's reader function in `avengers.exe`.
- **String pointers inside components are real data.** Example: `powermeter` rows 11/12/13 `+0xB8` and row 25 `+0x98` hold `"Ironman"`; `ReadHeroCharName` reads that string. Cloning a component without patching those pointers leaves the wrong hero name (see §42.2).
- Component-key hash `0x038630d1` identifies `powermeter`, allowing a hub entry to be repointed to a cloned `(7, id)` PowerMeter DTP without modifying unrelated components.
- The 51 stock components are the safe minimum set for a new hero: a new hub can clone all 51 and swap only the gameplay-specific DTPs (moves, graphs, banks, statecontrol, movset, powermeter, unique FX/audio).

## 31. Input, bindings, and action IDs

**FACT (partial)** (executable disassembly and shipped bytes).

- **Binding schemes (`generalbank` `7:1127155`):** `*(D+0x10)` points to 6 subtype-15 DTPs. **Scheme `0`** is the default for gamepads (and the only scheme used under Steam Input); **scheme `3`** is used whenever mouse+keyboard is active (`DAT_1430ce834`).
- **Scheme entry (`0x48` bytes):** `+0x00` logical action ID (written by `FUN_141f99bf0` → `FUN_1413cfcb0`), `+0x04` channel, `+0x05/+0x06` control indices (`0xFF` = none), `+0x07` trigger, `+0x08/+0x0C` params `p0`/`p1`, `+0x14` combine mode, `+0x24/+0x28` chained sub-nodes.
- **Control descriptor (`16` bytes):** `+0x01` class (`1` = button, `2` = axis), `+0x04` code (below `32` = remap output: pad button `k` ← CDC `64+k`; keyboard binding `i` from `0x180+i` → table at `0x142A5AAE0`), `+0x08/+0x0C` active range.
- **Special axes & actions:** mouse axis codes `16/17/18` = cursor delta X/Y and vertical scroll. Actions `244/245` copy rows `0x352/0x353` (`FUN_141fa19c0`); actions `270–272` are mouse-delta accumulators (`FUN_141fa1630`). Mapper rows clear every frame (`FUN_1412e5a20`); `FUN_1412ebfb0` overrides from `mapper +0x1A8`; entry `+0x20` selects a 64-byte response curve (`FUN_1412e9cc0`).
- **Action rows (`PlayerController +0x40`):** one buffer rewritten every frame (vtable `+0x18` and `+0x20` are both `FUN_141fe5c00`). Edge and age come from `+0x2C/+0x30`; bit `1` of `+0x34` holds the active request. Nothing consumes a row — rows reset only on cinematic start, block/unblock-all, or `AGInputDisableActionNode` (ActionGraph type `0x109`, list at `+0x20`, count `+0x28`, IDs `+0x2C`, flags bits `0–3`: block list / unblock list / unblock all / block all).
- **Important correction (def 0 selector 31):** every hero's definition 0 has kind `0`, which registers **no** `ActionRequested` or `InputTimeSince` factory. Its factory-31 descriptors therefore fall back to `FUN_142005510` (constant **TRUE**): no effect when non-inverted, a **permanent block** when inverted. Earlier notes claiming Iron Man def 0 transition `1519` (action `198`, inverted) was "true while LB+RB is not held" are **RETIRED** (see §51.2).
- **Confirmed action IDs:** `87` = Dodge; `194` = press edge, `195` = held, `196` = threshold (among 119 distinct action arguments observed across tables; full physical→logical map remains **OPEN**).
- **Runtime state & movement:** `PlayerController` owns the active-selector index (`0x1A99EB0`) and hit registry (`0x1DD4F90`). Move dispatch enters `FUN_141e7c720(component, u16 move_index)`. Blocking roots the hero and locks facing so external forces cannot steer while blocking.

## 32. Statecontrol: definitions, states, selectors, and conditions

**FACT (partial)** (executable and shipped-data evidence, with items still open).

Statecontrol is the hero's high-level state/transition machine. It sits above the animation state graphs: it decides which move/selector/graph the hero should run, then commands the state graph and animation layers.

### 32.1 Layout

- Component size for a stock hero: about **1.27 MB**.
- **5 definitions** (`0x80` each) in the component. Definition 0 is the main/ground definition; other definitions cover air, special modes, etc.
- States: **0x48-byte** records starting at `definition + 0x38`.
- Transition/selection rows: **0x38 bytes**.
- Descriptors: **0x18 bytes**.
- Property rows: **0x28 bytes**.
- Runtime slots: **0x20 bytes**.
- Factory tables dispatch by a `kind` byte (0–5 for definition behavior). The selector tables live per definition.

### 32.2 Selectors and transitions

- **Selector 31 = `ActionRequested`.** Registered in **definition 1 (kind 1)**, **not** definition 0 (kind 0, where missing factories fall back to constant-TRUE `FUN_142005510`).
- **Evaluation order:** pending row (released when wait bits `1/2/3/11` clear) → state's ordinary rows → ancestor rows with branches → apply via `FUN_141fff630` (dst `< 0` = current state, null = default) → chaining. Also triggered by entity messages, queued messages, global events registered on state entry (keyed `{+0x00 message key, +0x04 global event id}`), and network replay. Word `0x71` evaluates another row as a sub-condition.
- **Condition factories:** `FUN_1420014b0` layers definition-specific overrides (`kind 0–5` at `def +0x14`) over the common table; `FUN_142000dd0` overrides descriptor `+0x08`; `FUN_1420047f0` instantiates conditions from `0x18`-byte descriptors; `FUN_141ffe210` evaluates them (transition flags bit `10` = combine mode).
- **Caching & invalidation:** rows cache against evaluation counter `+0x6FC`; latched conditions stay valid (`+0x0C = 0x40000000`) until invalidated by action-row changes (`provider +0xDAF0 + action × 0x40`, `FUN_14165c670`), per-frame list `+0x6C0`, per-transition list `+0x6D0`, event listeners, or factory generation `+0x698`.
- **Selector ownership & unlinked rows:** slots bind own state → nearest ancestor → definition default (`FUN_1420098a0`, `FUN_142008d20`); type `0x80` defers to parent. Of `4,815` candidate selector transitions, **584 are unlinked** (`528` unreferenced, `43` branch children of unlinked parents, `13` sub-condition only; `107` statically blocked). Runtime reachability remains **OPEN**.
- **Condition type 0x1C:** compares a state-graph variable (`DAT_144d97b00`) against `condition + 0x10` (the hash/key): `FUN_14121cec0(ag, DAT_144d97b00) == *(int*)(cond + 0x10)` (FACT; `FUN_141899080` / `FUN_14209b560`). Other documented condition types: `0x02, 0x03, 0x04, 0x1C, 0x26`.
- **Condition 0x26** is a kit/weapon state check used in parent graph transitions (Iron Man parent machine `0xe0c8`: transitions 0→1 light ground, 0→2 heavy gate on 0x26, not 0x1C).

### 32.3 Related data

- The `player`, `controller`, `movesetprofile`, `characterclass`, and hub ActionGraph listeners also take part in state selection (OPEN).
- Live runtime uses `statecontrol` runtime slots (`0x20` bytes each) and a cached active selector index.

## 33. State graphs (`7:106`)

**FACT** (executable and shipped-data evidence).

A state graph is a DTP subtype 106. It holds **machines** with states, transitions, condition groups, node graphs, and nodes (including animation Fragment nodes). One graph is only a template until a context (root instance) instantiates it.

### 33.1 Structures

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

### 33.2 Context and bank selection

- `FUN_141216F90(instance, object, variant, kind, …)` fills the root instance from the object's `animated` component. **Kind 0** picks the root: variant ≥2 and `+0xD0` set → root at `+0xD0`; variant 1 and `+0xC8` set → root at `+0xC8`; else data `+0x30[0]`. **Kind 1** (hosted) uses entry `+0x40[variant]`; `FUN_141232550` pre-creates every hosted root whose `+0xC` preload byte is set. **Kind 2** is the model-viewer swap path.
- **Root entry (0x10):** `+0x00` optional c2 pointer to the subtype-106 root, `+0x08` u32 bank override, `+0x0C` preload byte, `+0x0D` byte. **Effective bank = entry `+0x08` if nonzero, else `*(u32*)root`** (root `+0x00`). The instance is passed as **context** into `FUN_141225000(…, ctx = instance, "*ROOT*" / "*HOSTEDROOT*", machine)` and propagates unchanged through nested graphs and machines.
- **The Fragment node does not name a bank.** `FUN_1411ECB30` builds `AnimFragmentNode` with `FUN_1411F0140(node, ctx, props = *(node+0x20))`; `FUN_1412173D0` stores the context at node `+0x10`. The bank is `*(u32*)ctx`. If the slot is `0xFFFF` there is no clip; otherwise `FUN_14122DAA0(bank, slot)` returns clip pointer `DAT_1432B58F0[row+4]` when `slot < count`, `row+0 != 0`, and `row+4 < 150000`; `row+8` and `row+0x18` are kept at node `+0x50/+0x58`.
- **This corrects earlier claims:** a graph DTP has no bank field; the bank comes from the root context (override first). `animated` layer slots therefore carry `{root/graph ref, bank override}`.

### 33.3 Bank lookup, one-shot rule, and failures

- `FUN_14122DAA0(bank, slot)` → `FUN_14122CC80`: look up the bank in `DAT_14321DF90`; `count = *(u32*)(bank+0x10)`; rows at `*(ptr*)(bank+0x18)`, stride **0x20**; return `DAT_1432B58F0[row+4]`.
- **Bank-init one-shot:** AnimLibSection load (`FUN_1415B0D30` → `FUN_1412F7560`) sets each row `+0x04` to the clip id only if `DAT_1433E0B60[clip] != 0` when the bank loads; otherwise `0xFFFFFFFF`. Clips must be in the same manifest and loaded before the bank. (This is what A-posed early Wasp states; see §46.5 Test 2J.)
- **Corpus (12 vanilla PC + 1 unofficial port mod):** 13 hero entries, 29–33 root contexts each; 56,111 fragment visits: 8,974 have slot `0xFFFF`; 47,130 resolve to a nonempty bank row; **7 exceptions**: Black Widow / Kate hosted root 29 slots 1873, 1880–1883 (Widow) and 1882, 1890 (Kate) are out of range for override bank 248411 (1,873 rows) though their own banks (248404: 1,884 rows; 2334624: 1,891 rows) would hold them; Spider-Man *(unofficial port mod)* hosted 17 and 21 have 19 clip IDs with no type-2 section in the DRM or include lists.
- **Bank-relative shared slots:** graph DTPs 1446405 and 1936593 are byte-identical copies in every hero DRM checked (Iron Man, Widow, Kate, Hulk, Thor, Spider-Man). The same shared fragment slot 52 maps to different clips per hero bank: Hulk 56175, Widow 54617, Iron Man 56752, Cap 56038, Thor 55508, Kamala 54617, Hulkbuster 58597, Kate 54617, Hawkeye 55508, Black Panther 68000, Spider-Man 81355, Jane Foster 54617, Winter Soldier 58911.
- **Example Iron Man trace:** animated 250706, root entry 0 → root DTP 1448038 (sub 106, own bank = override = 250707, 2,357 rows) → machine → state 0 (kind 0) → node graph `root0/s0/n0/s0/s13/n0` → Fragment (props in DTP 1446405) slot 436 → row clip 55673 (type-2 in Iron Man DRM).

### 33.4 Condition types, edges, and symbols

- Condition `+0x28` type: **0x02** f32 (+0x00) + compare code (+0x04); **0x03** symbol fixup (+0x00) + f32 (+0x04) + compare code (+0x08); **0x04** only a symbol fixup at +0x00 (3,548/3,548; kind 3/2); **0x1C** key at +0x10 (+0x00 nonzero in 70 cases); **0x26** slot at +0x00 and hash at +0x10 (452 distinct goal hashes, 8,628 uses; none matches `str_hash32` of preset names or 28,136 searched strings — copy from vanilla data).
- **Edges:** every edge carries a slot-6 u16 fixup at edge+0 (25,319/25,319) resolving to an `ids\symbol.ids` pin name: 579 = `out` (13,332 edges), 1020 = `alwaysoff`, 986 = `alwayson`, then others (782, 927, 112, …). When cloning a graph, keep these fixups.
- **Leaf graph shape:** a minimal single-leaf node graph uses header `01 01 00 01` and one edge `0f d0 0f d0 00 00 00 00 00 ff` (with `0xD00F` replaced by slot-6 pin fixups). In general, clone vanilla graphs rather than constructing `7:106` structures from scratch.
- **Live proof:** tests 2G–2J (see §46.5) proved a new state `st[38]` and bank entry `1060` execute: Test 2J points a transition to state 38 and plays Widow kick `15513` (PASS).

## 34. MeleeMove tables (`7:109`)

**FACT** (executable and shipped-data evidence).

A per-hero DTP (`7:109`) holding 0x428-byte move records, events, and condition/selection arrays. Records are cloned and patched; never authored from scratch.

### 34.1 Table header (Iron Man `7:250749`, 1,511,820 bytes)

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
| +0x7C | u32 | `0` in all 9 vanilla tables checked (unused) |
| +0x80 | ptr | Small block before the record array |
| +0x88 | u32 | 1 (Hulk 2) |
| +0x90 / +0x98 | ptr / u32 | `{int switch, int on, int off}` table, count 4 in every hero (`FUN_141e7d3a0` "MeleeMoveSwitchCombo") |

The table has **no slot-1/2/3/4 relocations**; Iron Man's relocations: slot 0 ×31,788, slot 5 ×489, slot 6 ×2,656. Basic structural invariants for a valid table: no slot 1/3/4 relocations; valid record pointer at `+0x70` and count at `+0x78`; unique `+0x180` name per record; all slot-0 targets inside the body; all member lists resolve to record starts. These alone do **not** guarantee acceptance (34 additional pointers, slot-6 fixups, and value fields must also stay valid).

### 34.2 Record layout (0x428 bytes)

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | **Event count**; groups have 0 |
| +0x08 | ptr | **Event array pointer** (`0x68`-byte events, §35) |
| +0x10 | ptr | **Parent record** (template `_…_timers_` or another move; never a group; 225/635 Iron Man records) |
| +0x1C, +0x80, +0x12C, +0x12E | u16 (c6) | `0xA2, 0xA3, 0x6F, 0x75` in every record of every hero (HYPOTHESIS: type-table indices) |
| +0x24 / +0x28 | u32 | `+0x24` copied during timeline sharing (see §46.2 rule 5); **`+0x28`** is the `FxEvent` ID dispatched by `evMeleeTerrainHit` (`FUN_141e370b0`, §41.4) |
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
| +0x188 / +0x1D0..+0x380 | arrays | Verified element strides (`FUN_141a97890`): `+0x188` hit overrides `0x28`; `+0x1D0`/`+0x200` type lists `4`; `+0x210` `6`; `+0x1E0`/`+0x1F0`/`+0x278`/`+0x370` statecontrol queries `0x18`; `+0x220`/`+0x230`/`+0x2B0`/`+0x2C0`/`+0x380` trait lists `8` (`{u32 trait, u32 negate}`); `+0x268`/`+0x360` properties `0x10`; `+0x2D8` `4`; `+0x300` distance overrides `0x28`; `+0x338` hit IDs `8` (`+0xC8`, `+0x1B0`, `+0x258` remain OPEN) |

- **Relocation pattern (same in all 9 checked tables):** 35 slot-0 pointers present in every record: `+0x08, +0x60, +0xA0, +0xB8, +0xC8, +0xE8, +0x108, +0x140, +0x150, +0x180, +0x188, +0x1B0, +0x1C0, +0x1D0, +0x1E0, +0x1F0, +0x200, +0x210, +0x220, +0x230, +0x248, +0x258, +0x268, +0x278, +0x2B0, +0x2C0, +0x2D8, +0x300, +0x318, +0x338, +0x360, +0x370, +0x380, +0x3A0, +0x3B0`. Always also +0x10 (parent, sometimes), +0x418/+0x420 sometimes. A scratch record would dereference null; clone vanilla.
- **`+0x60` operations:** types: 4 damage multiplier ×float (1,033), 1 (940; no reader), 9 (857; no reader), 10 (690; no reader), 8 statecontrol op (602), 6 meter multiplier (64), 11 nested list (8). Decoded: 3 resource add, 4 damage ×float, 5 damage type, 6 × meter, 7 damage tag, 8 statecontrol op (slot table `((move|0x80000)<<5)|op`), 11 nested list (recursion depth 5). **Open: types 1, 9, 10.**
- **`+0x168` distinction (RETIRED claim):** the live `meleemove` **component** `+0x168` is the current **u16** move index (previous at +0x16A); the stored record's `+0x168` is a **u32 condition-0x1C/animation key** (not a name hash, not proven to be a state-graph id). Do not mix them.

### 34.3 Record counts per hero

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
| Spider-Man *(unofficial port mod)* | 581 | — | — | — | — | — |
| Jane Foster | 553 | — | — | — | — | — |
| Winter Soldier | 601 | — | — | — | — | — |

**13 tables (12 vanilla PC + 1 unofficial Spider-Man port mod): 7,745 records, 81,333 events, 2,837 records with a parent.** **Every damage reference in every table is subtype 80** (`damage_not_sub80 = 0`). 515 names appear in all 12 non-port tables (170 groups, 292 moves, 53 templates).

### 34.4 Patching notes and Wasp custom-mod table

- Records should be cloned and patched. A minimal new move copies a template record and changes `+0x168` (+ matching `0x1C` conditions), the damage id at `+0x3C`, the event array, FX key, and member/group fields — keeping all other 34 pointers and slot-6 fixups intact.
- Key invariants to check after editing: timeline count/pointer (`+0x00/+0x08`), previous-move indices (`+0x248` as `u32` record indices, stride 4), manifest sizes, non-shared condition records, slot-6 fixups, channel bounds (`0–8`), and follow-up windows (see §46.2 for all 25 verified rules).
- **Wasp custom mod *(not vanilla)*:** private table `13054398` (final `7:13108782`, **642 records**, 635–641 identical to Iron Man's). Key formula: `key = 1308622848 + N − 635` (slot 635 = `0x4E000000`; slot 668 = `1308622881`). Slot map: **635–638, 665, 666** Ground Light (Needle 1–6); **639–641, 667** Ground Heavy (Hornet 1–4); **642** Lift-Off (L,L,H); **643–645** Air Light (Dart 1–3); **646, 647, 668** Air Heavy (Dive 1–3); **648, 649** sprint/evade Rush and Sidestep; **650–655** Miniature Zip, Cross, Spiral, Pierce, Plunge, Lance; **656–657** Throw (damage ids also used by Pym — never repurpose); **658–664** Giant. Early names at 635–641: `wasp_pym_throw`, `stinger_1..3`, `burst`, `air_sting`, `giant_smash` (`0xC4738EAA`). Giant slam pilot uses slot **662** (bank 13052823 row 1087, clip 149850; §46.3).

## 35. Move timeline events (`0x68` records, 41 kinds)

**FACT** (executable and shipped-data evidence).

Every MeleeMove record with events points (+0x08) at an array of **0x68-byte** event records (**81,333** events across 13 tables; White Tiger Aura 0 events, `light_g_combo_1` 7).

### 35.1 Event layout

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

**Merging and order:** a move runs **its own events plus its parent chain's** (none of 773 parent-descendant timelines contain the parent's event time exactly). Merged lists are **sorted by `+0x0C`**; ties up to 32 keep authored order, larger ties use the engine's introsort order (deterministic, not authored — 741 merged lists exceed 32 entries and every one has ties). A gated or skipped event is still consumed: the executor always returns true.

### 35.2 Channels and clocks (`FUN_141E57E20`)

| Channel | Clock |
|---|---|
| 0 | `trunc(comp+0x154 (move ms) × 0.03)` (0 at frame 0 of the move) |
| 1–6 | `trunc(comp+0x230 (frame clock) − sub+0xE4[ch])` (sub+0xE4..0x110 holds one start frame per channel) |
| 8 | Fires once when the state exits (e.g. window close) |

An event fires when its clock reaches `+0x0C` and the cursor has not passed it. Component **`+0x902`** freezes both timeline clocks. `+0x08` is therefore the **melee state index** and `+0x0C` the tick count on that state's clock.

### 35.3 Opcodes — verified vs open

| Opcode | Meaning (verified static trace unless marked) |
|---|---|
| 0x00, 0x10 | **Direct hit**: target id or grabbed target (0x10), flags +0x14, optional damage id |
| 0x01 | **Spawn** (type/resource id at `+0x18`; also used by the Wasp mod for Pym spawns) |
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
| **0x16** | **Conflict (OPEN):** static trace shows a **callback** (`+0x18` instance, fn ptr `+0x20`), 1 use in the corpus; an alternative trace describes a custom host animation layer (see §35.4) |
| 0x1C | **Statecontrol op**: opcode at +0x10, state id +0x18, control input (+0x24, +0x28) |
| 0x22 / 0x23 | **Trait add / remove** (+0x28 trait, +0x3C flags; actor mask +0x18; `0x22` may also configure IK — HYPOTHESIS) |
| 0x24 / 0x25 | Setup/teardown of ctx+0x968 |
| 0x27 | Args +0x14, +0x18 (5 events) |
| 0x28 | Flags at +0x14 (op), +0x18, ctx+0x37C (111 events) |

Opcodes with no static trace: some cases above name the function that handles them; any meaning not in this table is OPEN. Informal opcode enum names seen in community notes are **hypotheses** unless a reader function was traced.

**Hit registry (16 slots at component `+0x490`, stride 0x20):** cleared at move start (`FUN_141D1C9A0`). `FUN_141DD4F90(target, mode = record+0x78, frames = record+0x7C)`: modes 0/1 fail if the target is present; mode 2 allows a re-hit after expiry; a new target gets expiry `now + frames × 1000 / 30`; a full registry fails the hit. Contact volumes use the same registry (`FUN_141DCCF40`, expiry now+1).

**Follow-up windows:** 14 slots at sub `+0x135..+0x142`, read by condition kind 0x18 (`FUN_141A01480`, callers `FUN_1419AE680`, `FUN_1419F0210`); opcode 5 clears `+0x175` and the arm bit. **Control-input selector:** opcode 0x1C with statecontrol op kind 0x1F registers at slot `((slot + 0x10EA) × 0x20)`; selector **36** reads slot **444** and selector **37** reads slot **0x1BD** — this is how landing/combo counter rules pass data between moves.

### 35.4 Opcode 0x16 — conflict between two traces (OPEN)

- **Trace A (static, `FUN_141E57E20`):** case `0x16` calls one instance with pointer `+0x18` and a function pointer at `+0x20`; called as `(ctx, instance, arg)` where `arg` is `event+0x28`. Only one event uses it across the 13 tables examined (the unofficial Spider-Man port mod table). It does not read or write any animation graph object — it is a **callback**.
- **Trace B (HYPOTHESIS):** `AGPlayerAnimGraphSetCustomMovesetHost` (`FUN_141f59460`) scans `animated + 0x70` layer-selection records (`0x38` stride) for `+0x02 == 0x16` matching a host `object_id`, and a kind-`0x16` entry resolves a key in `player_ag + 0x3570` to spawn a host layer (`FUN_141f5bdb0` case `0x3E9` → `FUN_141f778c0`). Neither Iron Man nor Widow has kind-`0x16` layer records.
- **Resolution:** the two traces disagree on opcode `0x16` at runtime. Do **not** rely on `0x16` for custom host layers until Trace B is re-verified against Steam 2.8.2.

### 35.5 Events vs `7:19` lists

- MeleeMove timeline events: fixed 0x68-byte records inside `7:109`, opcodes 0–0x28.
- `7:19` event lists: header 0x18 bytes: `+0x00` u64 (0, or placeholder `0x0000010000000001`); `+0x08` ptr to the list at `0x10` in 1,501/2,399 records (else 0); list ends at u16 `0xFFFF`, then zero padding to 8 bytes; events are **not** sorted by frame (1,274 lists). They carry typed records (sound, camera, FX; §24, §25) referenced from AnimLib entry `+0x08`, not move timelines. Do not mix the two formats in code or notes.

## 36. DamageInfo (`7:80`)

**FACT** (executable and shipped-data evidence).

Every move damage reference (slot-5 at record `+0x3C`) points at a subtype-80 DTP in the same DRM. **DamageInfo is clone-and-patch only**: copy a stock record with the right damage class and patch only the fields listed below.

### 36.1 Corpus facts

- Records are **shared across heroes**: 30 of 118 distinct damage ids are referenced by more than one hero (THOR_01, HULK_SMASH_GENERIC, …).
- Body size **800–884 bytes**; most common 844, 860, 848, 836. **10 slot-6 fixups at `+0x178 + 0x1C·k`** (value 860 in 5,339/5,360; also 882, 883, 3,616) — keep them (HYPOTHESIS: handler indices).
- Fixed pointers below `+0x2C8`: `+0x28, +0x40, +0x60, +0xF0, +0xF8, +0x108, +0x138, +0x2B8` (zero on disk; the engine fills them). Record 32 of Iron Man (`7:1569824`) is 801 bytes and still runs from user reports. The **name string sits after `+0x2C8`** and addresses are `body + 0x24 + offset`.
- Constants: `+0x04 = 20`; `+0x2C0 = 0x0012D687`; `+0x2B0` is an opaque per-record value (561 values over 520 records).

### 36.2 Fields

| Offset | Type | Meaning |
|---|---|---|
| +0x08 | f32/u32 | **Base damage** |
| +0x0C | f32/u32 | **Stagger** |
| +0x1C | f32 | **Reaction force** (knockback impulse) |
| +0x78 / +0x7C | — | Knockback parameters (also hit-registry mode/frames, §35.3) |
| +0x8C | u32 hash | **Damage class**: light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108` |
| +0x110 | — | **Element** — unconfirmed HYPOTHESIS |
| +0x150 / +0x154 | f32 | Radius / force (derived) |
| +0x190 | f32 | Status time |
| +0x48 | — | Target mode (1 single, 7 area — HYPOTHESIS names) |
| +0x30 | — | Class/category (HYPOTHESIS: same ids as +0x8C) |
| +0x38 | — | Hit level (heights 0–1000) |
| +0x70 | — | Reaction type (HYPOTHESIS: 80 = `CombatReaction`) |
| +0x84 | — | Flat damage override when ≥ 0 (HYPOTHESIS) |
| +0x144 | u32 | Hash (HYPOTHESIS: "class") |
| +0x18, +0x20, +0x104 | — | Additional floats / optional id (semantics OPEN) |

### 36.3 Clone recipe

1. Copy a stock record with the same `+0x8C` damage class (and the same body size if possible).
2. Patch **only**: `+0x08` (damage), `+0x0C` (stagger), `+0x1C` (force), `+0x78` (knockback), and `+0x110` only if the element is truly needed (unproven).
3. Leave all pointers, the 10 slot-6 fixups, `+0x2B0`, and `+0x2C0` untouched. Then add a name string after `+0x2C8`.

Do **not** fabricate a compact `0x80`-byte DamageInfo struct from scratch: it matches none of the 520 shipped records. To swap damage cleanly, either substitute an existing subtype-80 id or clone a full stock record and patch only the fields above.

- **Consumer:** `FUN_141A95730` and the timeline executor `FUN_141E57E20`; hit handling applies DamageInfo with multipliers from state and the move's `+0x60` operations.
- **Related systems:** stagger, armor, invulnerability, critical hits, status, repeated-hit suppression, team filters, hit volumes, target acquisition. Full source-to-result tracing for every status/armor interaction is partially **OPEN**.
- **Scaling note:** Iron Man is not a good isolated `+0x08` damage test subject — level, difficulty, and defense scale the final number.

## 37. Moveset profiles, groups, and combo rules

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- The `movesetprofile` component (sub 109) holds profiles that register modifiers/groups over the move table. `characterclass`, `player`, and `statecontrol` cooperate.
- **`MovesetProfileComponent` layout** (`ctor FUN_141dc4300`, index `DAT_1432290A4`): `+0x160` profile pointer, `+0x1C0/+0x1C8` live entries, `+0x1CC` `0x369` action-override booleans, `+0x1B0/+0x1B8` priority-sorted refcounted modifier stack (`add FUN_141DD2130`, `remove FUN_141DF5E40`, `rebuild FUN_141E4DBA0` every update).
- **Profile header:** `+0x00` modifier count, `+0x08` modifiers (stride `0x18`: count, edits ptr), `+0x10/+0x11` band-A modifiers, `+0x14/+0x18` band-B thresholds, `+0x1C/+0x1D` band-B modifiers, `+0x20` entry count, `+0x28` entries (stride `0x20`: key, category, type, `s16` writer, value, action/flag). Each edit (`0x18` B) holds entry index, value, byte, and trait-ID ptr (gated by `FUN_141E88A30`).
- **Edit types:** `0` = set, `1` = set+block (nonzero forces `ActionRequested` `FUN_14203F940` FALSE via `FUN_141E0A870`; `FUN_141E0A8F0` checks `value == 0`), `2` = blend, `3` = flag+blend (`FUN_141E0A740` returns floats used by flight physics).
- **Eligibility vs selection:** melee selection (`FUN_142077C20/E60`, `FUN_141A97890`) does **not** read the moveset profile. It uses `+0x3DC` (`is_group`), `+0x3DD` (first-match vs random eligible), `+0x3DE` (cursor), `+0x418` (non-group gate), and live melee component fields `+0x120` (override state `0–8`, checked against `+0x318/+0x320`) and `+0x870` (target-claim state `0/1`; value `2` unexplained).
- **Combo groups:** a MeleeMove record's group field (`+0x3DC`) and previous-move list (`+0x248` indices) define chains. A move can follow only moves listed in its previous-move list. This is why multi-form custom movesets model chains as explicit groups.
- **Cross-check coverage:** 6,637 move keys match by slot across 11 PC hero move tables, and 23 sampled packages match section length, graph count, and node count (326 graphs, 52,138 nodes). These checks do not prove every field or loader behavior.
- **Special cases:** Kamala form groups, Winter Soldier intrinsic groups, Iron Man flight branches are the key contrast cases still to trace fully (**OPEN**).
- **Shared-record constraint:** `0x1C` condition records can be shared between moves; always clone before editing so unrelated moves do not silently change.

## 38. The animation chain: `animated` → bank → AnimLib → clip

**FACT** (executable and shipped-data evidence).

### 38.1 `animated` component layout (sub 109)

| Offset | Type | Meaning |
|---|---|---|
| +0x30 | ptr | Pointer to the default/root layer slot (slot = `{graph ext at +0x00, u32 bank_id at +0x08}`). Used when the mode parameter is 0 or 2 |
| +0x38 | u32 | Hosted layer count (e.g. **28** in vanilla Iron Man `250706`) |
| +0x40 | ptr | Array of **0x10-byte** layer slots. `+0x60` points at the same array in some heroes |
| +0x70 | ptr | Array of **0x38-byte** layer-selection descriptors; `+0x78` = count (**16** in Iron Man and Widow) |

**0x10-byte layer slot:**

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | c2 ref | Optional pointer to the subtype-106 graph root (root entry `+0x00`) |
| +0x08 | u32 | **Bank override**: effective bank = this value if nonzero, else `*(u32*)root` (root `+0x00`, the graph's own AnimLib id) |
| +0x0C | u8 | Preload/eager byte (`FUN_141232550`: nonzero preloads the root at manager init) |
| +0x0D | u8 | Byte passed to `FUN_141216f90` |

- **Root selection:** kind 0 picks the root: variant ≥2 and `+0xD0` set → root at `+0xD0`; variant 1 and `+0xC8` set → `+0xC8`; else `+0x30[0]`. Kind 1 (hosted) uses `+0x40[variant]`. Kind 2 is the model-viewer swap path. `animated +0x30` is the root array, not a single root pointer.
- **Iron Man slot 11:** `graph = (7, 1449601)`, `bank = 250708`, `flag = 1`. **Widow:** graph `1445920`, bank `1445921`. Shared pool graph: `1934549`. *(Synthetic mod test hero `12956133` used cloned graph `12956358` and bank `12956359`.)*
- The 16 layer-selection records per hero are 0x38 bytes; their `+0x02` byte is the layer kind (e.g. 0x04, 0x16, 0x1A, 0x1B); `+0x00` u16 is the host object id; `+0x10` u32 is a key (see §35.4, where the `0x16` layer-kind claim conflicts with the static callback trace).

### 38.2 End-to-end resolution

1. `FUN_141216f90` passes the root **context** (the inherited instance) into the machine; the effective bank = root entry override or `*(u32*)root`.
2. A leaf **Fragment** node (`type 0x503A1A1A`) stores the context at `node + 0x10` and reads `slot = *(u16*)props` (`0xFFFF` = none, 8,974/56,111 visits; loop mode `+0x10`, speed `+0x14`, etc.).
3. `FUN_14122daa0(bank, slot, 0)` → `FUN_14122cc80`: look up the bank in `DAT_14321df90`, check `slot < bank_count`, get `row = bank_entries + slot*0x20`, check `row[+0] != 0` and `clip_id = row[+4] < 150000`, then return `DAT_1432b58f0[clip_id]` (loaded clip pointer); `row+8` and `row+0x18` stay at node `+0x50/+0x58`.
4. The clip is a type-2 animation (§15), sampled by the animation system.

### 38.3 The bank-init one-shot rule (critical)

- `FUN_1415b0d30` / `FUN_1412f7560` initialise AnimLib/bank entries at load: `entry[+4] = entry[0]` **only if** `DAT_1433e0b60[clip_id] != 0` (the clip is already loaded). Otherwise `entry[+4] = -1`. `FUN_1412f7440` fills `DAT_1432b58f0[clip_id]` when the clip loads.
- **Consequence:** the type-2 clip and the bank that references it must be in the same DRM and the clip must load before the bank initialises. A bank referencing a clip in another DRM or later-loaded package freezes at A-pose (observed during early Wasp custom-mod tests). Keep clips, AnimLib/bank, graph, animated, statecontrol, and move table in the same manifest and check load order.
- You can verify the one-shot rule offline by checking that every non-empty clip ID referenced by an AnimLib bank exists as a type-2 section in the same DRM.

### 38.4 Case study: why early custom-mod states A-posed

*(Mod test case study)* A static audit compared vanilla working `light_g_combo_1` (state `st[3]`, fragment 49, clip 6888) with a failing synthetic mod move `synth_strike_1` (`st[36]`, frag 1060, clip 6888) across cloned `MeleeMove 12957934`, hero graph `12956358`, pool graph `12956357`, AnimLib `12956359`, `animated 12956133`, and the clips. The record was identical except `+0x168`. Graph counts were valid (`ns=39 < 255`, `nt=38 < 255`). Parent transitions did not require 0x1C. The failing states were fixed by the Test 2J changes (new state 38, transition target, and bank entry 1060) which then played Widow kick `15513` live — proving the resolution chain end to end (§46).

### 38.5 Retargeting and runtime bone mapping

- `FUN_1411f9400` reads the clip's global bone-ID array (`+0x60`) and the runtime remap tables (skeleton §39). `FUN_141227a30` skips bones whose mapped local index is `0xFFFF` (`FUN_14121bf00`).
- Clips may contain tracks for bones a hero does not have; they are skipped. A clip from another hero can play on a compatible rig only when IDs map (e.g. Black Widow's kick `15513` played on Iron Man's shell in the Wasp custom-mod test).
- All humanoid rigs share a 34-bone common core prefix; see §38.2–§38.3 for per-rig counts and remap caps.

## 39. Skeletons, rigs, bones, and meshes

**FACT** (executable and shipped-data evidence).

### 39.1 Skeleton DTP (`subtype 105`)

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
- The +0x30 and +0x40 id arrays are fixed build-time u16 numbers written by the c6 relocator. They are *not proven* to name the same bone across rigs: ids match widely, but the same id can sit under different parents in two rigs (Widow vs Kate at index 8: ids 246 vs 242 under parent 196). Whether they are shared name ids or per-rig numbering is **OPEN**. `id30_count` = n30; `id40_count` = n40; `swap_ranges` = number of mirror ranges.

### 39.2 The 13 rigs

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

Height is the maximum Z of the rest pose (centimetres is a HYPOTHESIS). Hulkbuster's rig is vehicle-style. Skeleton ids are bone records' kind-0x30 hex-hash-form names; in Hulk the armature object is 1184352 and the skeleton 1184439. Animated body meshes bind to the skeleton through the model/Nesh chain (§20.2), not through the skeleton DTP.

### 39.3 Cross-rig compatibility

The skeleton census has a pairwise matrix. Two classes exist:

- **`self`**: same rig.
- **`retarget`**: different rig with overlapping id arrays (e.g. Hulk↔Widow: 385 shared ids = 92.3% of the smaller rig; Hulk↔Iron Man 305/328 = 93.0%; Hulk↔Captain America 269/492 = 54.7%; Hulk↔Thor 331/407 = 81.3%). **HYPOTHESIS:** whether the `+0x30/+0x40` `u16` ids name the same bone across rigs is **OPEN** — the same id can sit under different parents in two rigs (Widow vs Kate index 8). The pairwise match is evidence of overlap, not proof of shared names.
- **Animation remap capacity:** each rig's animation remap cap is smaller than its total bone count (e.g. Hulk: 580 ids, cap 230, 571 remapped; Widow: 417 ids, cap 157, 405 remapped). A donor-rig clip works on a host rig only for bones inside the mapping; unmapped bones are skipped (`0xFFFF`).
- **Id arrays** (first values) are nearly identical across humanoids: `[2, 148, 3, 193, 194, 24, 195, 196, …]` for Hulk/Widow/Iron Man/Cap/Thor/Kamala/Kate; Hulkbuster differs (`[2, 148, 3, 193, 194, 198, 24, …]`).
- Retargeting runtime reads the two mapping tables via `FUN_1411f9400` (see §38.5).

### 39.4 Meshes and skinning

- 254 hero meshes bind across the game. Each mesh's vertex streams are matched by semantic name (MSB-first CRC32). Typical streams: position, normal, tangent, texcoords, colour, blend weights/indices (4 influences), optional bones/palette indices.
- Nesh layout and vertex formats: §20.2. Suit bodies are in `hybrid_*` DRMs; the **model header (sub 26) holds pointers to the type-12 DNA databases** (sub 126), not mesh lists; the DNA database (hub `+0xA8`, type 12 sub 126) carries the model's mesh/skeleton/facial data.
- **Blend shapes / facial:** DNADB / RigLogic (type 12, subtype 126) carries facial rig controls (`CTRL_expressions.*`) and `FACIAL_*` joint data.
- **Attachments and sockets:** weapon sockets use selector rows (§40). Beauty/suit meshes bind through the character outfit path (`charactermesh__…`), which is gated for mod archives.

## 40. Weapons, projectiles, sockets, and projectile responses

**FACT** (executable and shipped-data evidence).

### 40.1 Objects and components

- Weapons and projectiles are zone objects named `wp_*` (weapon origins) and `pr_*` (projectiles), declared in zone data (type 14 / sub-103 descriptors).
- A projectile object carries:
 - **projectile** component, key `0x190d65dd`. Type field: `1` = normal projectile, `3` = beam. Field `+0x4C` = FX id.
 - **physical** component (mass-like `+0x00`, rock-only fields `+0x60/+0x64/+0x6C`, motion parameters).
 - **projectileresponse** component: rules (0xB0 bytes) and entries (0x70 bytes) for what happens on hit (damage, despawn, bounce, stick, return, etc.).
 - **fxtarget** / FX references.
- **Runtime projectile pool:** pool stride **0x3FC0** bytes per live projectile; projectile spawning is requested through the object birth path (see §40.3).
- HYPOTHESIS fields (not live-confirmed): projectile `+0x0C/+0x10` speed/velocity-like; `+0x40` gravity/bounce-like; `+0x8C/+0x90/+0x94` damage/stun-like; `+0xC4/+0xC8` lifetime/radius-like; physical `+0x00` mass-like.

### 40.2 Weapon sockets and markers

The hero's weapon socket selector chooses which attachment/marker/weapon a move uses. Record layout: `[type, second, u16 id]`:

| Selector type | Meaning |
|---|---|
| 0 | Direct index into the weapon/attachment list |
| 1 | Direct index (alternate list/second field) |
| 2 | Bone id: use position of the bone in the `+0x30` list |
| 3 | Marker row |
| 4 | Marker id: first match |

Observed examples (Iron Man):

| Weapon zone | Origin for the selected group | Projectile |
|---|---|---|
| 3664 arc reactor | owner marker 113 | 9070 Megashot |
| 3666 and 3667 repulsors | weapon marker 47 | 9083 hand beams |
| 3669 wrist laser | owner marker 517 | 9063 laser |
| 3670 alternate wrist laser | weapon marker 47 | 9063 laser |

- Marker IDs belong to the specified source and are **distinct from bone indices**. The five wrist-laser variants and four chest/hand beam libraries each contain a beam collision receiver and two instance FX nodes.
- Face/eye beam: no eye-beam projectile or verified face marker exists in the shipped PC data (**OPEN**).

### 40.3 Projectile spawn and response behavior

- **Weapon → projectile chain:** `inventory` `c6` candidates map to type-14 zones whose hubs carry `weapon` key **`0x5bf15cda`**, which links to `projectile` key **`0x190d65dd`**. Weapon data `+0x4d0/+0x4d8` holds groups (`0x200` stride), and group `+0x40/+0x48` holds rows (`0x190` stride); the selected row (`live +0x2e8`) picks kind `1` (normal; `+0x54` motion delay, `+0x19c == 5` or `+0x1fc == 7` enables `evProjectileRetract`) or kind `3` (beam; halves `+0x54`, `+0x538/+0x53c` contact repeat).
- **Socket lookup & ActionGraph wiring:** registry key `3` installs `FUN_1413c6020` (weapon query `0x38`). Ordinary socket lookup checks `live +0x310` → enabled row `+0xda` → weapon data `+0x3d8` (type-4 IDs `< 0x8000` match `collisionmarker` in hub `+0x38/+0x40`). Weapon ActionGraphs use 24-byte nodes and 8-byte edges; `FireWeaponNode` input `0` fires and input `5` stops beams. Messages `0x479fd0c0` (impact teardown) and `0xb07404b8` (weapon/player queue) and common callback `270` (`0x14314c9b0`) complete the path.
- **Spawn path:** timeline opcode `1` triggers a spawn request (also used by the Wasp custom mod for `wasp_pym_throw`). The spawn call goes through `BirthObjectInstanceImmediately` (RVA `0x1694830`), helper `FUN_1416948a0`, cleanup `FUN_141ef4750`.
- **Runtime pool:** instances live in a runtime pool, stride **0x3FC0**, capacity **0x180**; tick `FUN_141ee6830` / `FUN_141ee63c0`, collision sweep `FUN_141eeafc0`. Animation-driven fields: record direction/velocity/acceleration/position at `+0x3e10/+0x3e20/+0x3e30/+0x3e40`; flags at `+0x3f00/+0x3f04`. Projectile component key `0x190d65dd`, projectileresponse key `0x0da3c4f4`; launch node ctor `FUN_1417e31d0` (`ProjectileLaunchNode`), `SetParamsNode` `FUN_1417e33e0`.
- **Required request setup** (matching `FUN_141e05520`):
 1. `initFn(req, zone_obj_id, flag, sourceTag)` (`0x168B4A0`)
 2. `*(u64*)(req + 0x30) = ownerHandle`
 3. `refreshFn(req + 0x10, req)` (`0x16CC070`)
 4. `setPos(req, pos4)` (`0x16CF8D0`), `setRot(req, rot4)` (`0x16CF8E0`)
 5. **Always set `req + 0x118 = 1.0f`.** `FUN_1416948a0` clamps it to ≤ 1.0 and dereferences `*(obj + 0xC8) + 0x24`; with a NULL `+0xC8` it crashes at RVA `0x169516E` (fault 0x24).
- **Thread affinity:** 9,455 / 9,455 native births ran on the main thread (`DAT_144d970d4`).
- **Post-birth scaling:** `SetUniformScaleFn` (`RVA 0x1B109C0`) safely scales finalized objects (`0.25×–5.0×` observed; used by custom mods such as Wasp's Giant Form).
- **Instance identity:** `DAT_1438E6850` table, stride `0x140`, capacity 40,000; the full 64-bit generation handle is checked against it (`+0x68 == +0x138`).
- **Teardown:** pool-return `FUN_14169f570` (RVA `0x169F570`) frees an instance back to the pool; allocator `FUN_14169ccc0` (RVA `0x169CCC0`); the manager sweep `FUN_1416c0fd0` (RVA `0x16C0FD0`) calls the slot teardown `FUN_1416c3b60` (RVA `0x16C3B60`) for each live slot (`&DAT_1438e6850 + idx*0x140`), then the handle sweep `FUN_141699200` (RVA `0x1699200`). Calling this teardown sequence directly from external runtime code has not yet been live-verified (**OPEN**).
- **Safe despawn workaround:** a practical fallback is shrinking the finalized object via `SetUniformScaleFn(obj, 0.001f)` and translating it far below the map (e.g. `z - 2000`).
- **Free vs attached props:** `11100` (`pr_unguided_quantumdeathball`, flags `0x8036c`) and `9084` (`pr_ironman_rocket`, flags `0x8436c`) fly freely when `req+0x30 = ownerHandle`. `15067` (`hellhound_fueltank01`, flags `0x88016c`) attaches to the owner and is excluded from Pym pools.
- **Custom-mod experiment — Wasp Pym size-controller clones** *(not vanilla; offline verified)*: 20 cloned resources built from 4 stock objects for shrink/grow tests:

| Role | Stock object | Components (stock) | Shrink / grow scale | Shrink clone ids (physical, projectile, response) | Grow clone ids |
|---|---|---|---|---|---|
| shield | 3611 `pr_shield` | physical 2335899, projectile 2335900 | 0.45 / 2.0 | 13111520, 13111521, — | 13111522, 13111523, — |
| rock | 8017 `pr_hulk_rock` | physical 2336505, projectile 2336506, response 2336507 | 0.35 / 2.4 | 13111524, 13111525, 13111526 | 13111527, 13111528, 13111529 |
| hammer | 9029 `pr_hammer` | physical 2336164, projectile 2336165 | 0.5 / 2.0 | 13111530, 13111531, — | 13111532, 13111533, — |
| large rock | 9058 `pr_hulk_rock_large_pinning` | physical 2336592, projectile 2336593, response 2336594 | 0.3 / 3.0 | 13111534, 13111535, 13111536 | 13111537, 13111538, 13111539 |

 Mass-like `+0x00` ranges (shrink/grow): shield −1.1/−8.5, rock −3.2/−28.0, hammer −180/−1450, large rock −22/−140. Mass-like `+0x00` scaling changes are offline-verified only; live behavior remains **OPEN**.
- **Iron Man Full Assault live trace** *(replacing moves in a mod test)*: ground moves `512/526/528` share a key, as do air moves `513/527/529`. About `1.81 s` after move start, the engine submitted projectiles `9070` (×2), `9083` (×4), `11089` (×6), and `11073` (×12) (time-correlated requests, not unique shots; trace dropped 715 events).
- **Throwing/returning weapons:** `pr_orbiting_guard_rock` graph 1 node 15 is an `AGInstanceSetUniformScale` node (RVA `0x3EC0`); `pr_guided_boulder` loads separately. Scaling follows an object transition and does not prove continuous growth. `pr_hulk_rock_large_pinning` has two damage volumes with different trait inputs; do not assume they implement sweep and impact.

## 41. FX dispatch, feedback components, and ActionGraph VFX

**FACT (partial)** (executable disassembly of `avengers.exe` and shipped bytes). Particle asset layout (`7:32`, emitter modules, 31-entry BGRA LUT) is in **§24.2**.

### 41.1 Feedback components and hub keys

| Component | Hub key | Creator / parser | Component index | Vtable |
|---|---|---|---|---|
| `fxeventhandler` | `0xbac5a9aa` | `FUN_141ea7d70` / `FUN_141ed52f0` | `DAT_143481a40` | `0x142b9f078` |
| `fxtarget` | `0xd405b931` | `FUN_141ea7e40` | `DAT_14456b9b0` | `0x142b9f488` |
| `attachment` | `0xc350680d` | `FUN_1416903b0` → `FUN_1416b1850` | — | `0x142a91c30` |
| `soundskeletal` | — | `FUN_141626800` | `DAT_143481a8c` | — |
| `materialswap` | — | `FUN_141393570` | `DAT_143481a7c` | — |

### 41.2 `fxeventhandler` binary layout

Two tables sit at the root of the component DTP:
- **Event table:** `+0x00` ptr, `+0x08` `u32` count, stride **`0x30`** (inserted into a hash map at component `+0x20`, keyed by entry `+0x00`).
- **Handler list:** `+0x10` ptr, `+0x18` `u32` count, stride **`0x28`**.

**Event entry (`0x30` bytes):** `+0x00` `u32` event ID; `+0x04/+0x08/+0x0C` entity selectors (`0` = `context[0]`, `1` = owner object, `2` = `context[1]`, else `component + 8`; `+0x08` primary, `+0x0C` secondary, `+0x04` third); `+0x10` mode byte (`0`/`1`, only reached if no handler matched); `+0x18` trigger array ptr; `+0x20` trigger count.

**Trigger record (`0x38` bytes):** `+0x00/+0x08` condition array (`0x18` B each); `+0x10/+0x18` sub-block array (`12` B each: `{key +0, value +4, flags +8}` — `flags == 0` in all `5,626` shipped corpus entries); `+0x20` mode (`0` = `FUN_141648d20` creates a `cdc::SoundOwner`, `1` = `FUN_141627410`, `3` = `FUN_1416381c0`); `+0x21` flags (bit `0` = create attach handle); `+0x22` socket mode (`1`/`2`; **skipped** on the `FUN_141f02de0` path because `param_3 = &local_378` is non-null); `+0x24` `u16` socket/bone ID; `+0x28` relocated ptr to an internal sound/effect definition record (`+0x10` → `SoundOwner +0x71`, `+0x38` `u32` ID; record layout **OPEN**).

**Condition block (`0x18` bytes, `FUN_141eb2830`):** `+0x00` invert flag; `+0x04` type (`0` = always true, `1` = subtype call, `2` = numeric compare, `3` = state count); `+0x08` subtype; `+0x0C` `s16` arg; `+0x10` arg; `+0x14` `f32`.

**Handler entry (`0x28` bytes):** `+0x00` enabled; `+0x04` `u32` event ID; `+0x08` locator (`0x00620001` on heroes); `+0x0C` required nonzero (`FUN_141ec7760`); `+0x0D` resolve mode; `+0x0E` filter enable; `+0x10` target mode (`1` = same owner, `2` = different); `+0x18/+0x20` `u32` ID filter list.

- **Corpus (`12` vanilla PC heroes + unofficial Spider-Man port mod):** `90` distinct event keys (`52` shared by all `13`; event counts range from `52` on Iron Man/Kamala/Hulkbuster to `74` on Hulk, `213–279` triggers). Every hero shares the exact same **2** handlers: **`0xae770c65` (`HeavyMeleeHit`)** and **`0x6e691977` (`LightMeleeHit`)**.
- **Weapon/projectile objects:** carry their own `fxeventhandler` tables with **0 handlers** (`1–4` events each, e.g. `wp_ironman_repulsor`, `pr_unguided_blast_repulsor`, `pr_hammer`).

### 41.3 Dispatch (`FUN_141f02de0`) and named `FxEvent` keys

1. Look up `event_id` in the component hash map (`+0x20`) and resolve primary/secondary/third entities.
2. Find an enabled handler (`FUN_141ec8480`).
3. Evaluate each trigger's conditions (`FUN_141eb2830`); if secondary entity is nonzero, call `FUN_1416a7910(trigger + 0x20, secondary, &local_378, context + 0x1c)`.
4. Match the trigger's 12-byte sub-block entry (`FUN_1415813c0`, exact `key` or fallback `key == 0`) and call **`FUN_141576bf0(entity, target, 0, entry+4)`**, which allocates a `0x180`-byte **`cdc::FXFXAPlay`** instance, loads the resource via `FUN_1415af380(id, 1)`, and starts it.

Direct callers from `FUN_141e57e20` (MeleeMove timeline executor): case `0x0E` (grab, payload `+0x24`), case `0x0F` (release, payload `+0x20`), and case `0x17` (payload `+0x1C`).

**All 16 verified `FxEvent` IDs** (`prefixed_id("FxEvent", name)`, lowercased; `DAT_144df0ea8` = `null` sentinel):

| ID | Name | ID | Name |
|---|---|---|---|
| `0x34f6f887` | `null` (sentinel) | `0x5b2f0b03` | `CounterMeleeHit` |
| `0x3f18a6df` | `MeleeHit` | `0x1bd6ed46` | `FinisherMeleeHit` |
| `0xf7d2ddbd` | `TerrainMeleeHit` | `0x8a83230d` | `GrabHeavyHit` |
| `0xae770c65` | `HeavyMeleeHit` | `0x315785d7` | `GrabLightHit` |
| `0x6e691977` | `LightMeleeHit` | `0xe51ecd11` | `LightMeleeFinisher` |
| `0x84a8cd01` | `ThrownHit` | `0x78a78f2d` | `ShieldMeleeHit` |
| `0xb48aa81d` | `BeamImpact` | `0x9856d143` | `StunMeleeHit` |
| `0x2aa25dfd` | `ChargedBeamImpact` | `0x80e677fe` | `BeamImpactPrime` (weapon only) |

The remaining `80` observed event keys are unnamed (**OPEN**).

### 41.4 Melee hit, terrain hit, and projectile impact FX

- **`evMeleeWeaponHit` (`FUN_141e37380`):** does **not** dispatch FX — it sets melee state `4` (`FUN_141e7d1e0`).
- **`evMeleeTerrainHit` (`FUN_141e370b0`):** dispatches **`move_record +0x28`** (not `+0x24`) through `FUN_141f02de0`. Almost every hero move stores `0x3f18a6df` (`MeleeHit`, absent from hero `fxeventhandler` tables) or `0xf7d2ddbd` (`TerrainMeleeHit`, present in all 13). Iron Man: `625` `MeleeHit`, `10` `TerrainMeleeHit`.
- **`projectile_exploded` (`FUN_141e40e20`):** is Scaleform UI cleanup (`"removeMovieClip"`), **not** an FX dispatcher. Real projectile impact FX reads **`projectile +0x4C`** (`FUN_141e88f80` → `FUN_141f02de0`; e.g. `pr_unguided_beam_laser +0x4C = 0xb48aa81d` `BeamImpact`). Type-1 projectiles store `0x99` at `+0x4C` (no table contains `0x99`; scanned for condition type 1/subtype 1 to set bit 0 of projectile `+0x1bc`).
- **Negative finding — Black Widow's *Widow's Bite*:** none of the 7 `widows_bite` move records (`581–582`, `586–590` in `248579`) contain opcode `0x0E`/`0x0F`/`0x17` events or any of her 56 FX event keys; they rely on opcode-1 spawn `0x3cb74` (locator `0xd00f0002`) and/or opcode-7 messages (**OPEN**).

### 41.5 FX timeline stream, cancellation, and stop messages

- **Timeline stream (`FUN_141577130` → `FUN_1416a8b30`):** walks a `0xFFFF`-terminated stream of `u16` entries with stride `(((w >> 0xC) * 4 + 4) & ~7) + 8` (`+0x00` flags: bit `2` skips, bits `4–9` group mask; `+0x02` `s16` time window). Type `w & 3`: `0` → `FUN_1416a7910`, `1` → `FUN_141576670`, `2` → `FUN_1416a7c10` (queued), `3` → `FUN_1416a6130` (queued). Loops via `+0x60` counter and stops via `FUN_1416a3760(resource, 0)` when `+0x62 > 1`.
- **Stop/cancel messages:** `FUN_141e37720` stops the FX object on **`0xde31c5cc`** or **`0x5583c287`**, clears the slot, and broadcasts **`0x4ecec10f`**; `FUN_141e26ce0` sends **`0xe33500ad`** and stops the FX object at `param_1 + 8` when `*(param_3 + 0x9f) == 0`. Semantic names and exact move-interruption triggers remain **OPEN**.

### 41.6 Supporting components: `fxtarget`, `attachment`, `soundskeletal`, `materialswap`

- **`fxtarget` (36 B):** `+0x00` count (`1`), `+0x08` ptr to entries `{u8 key, u32 count, u32 locators[count]}`. Only three variants exist across 13 heroes: `[1,100,1,3,1,118]` (most heroes), `[1,100,1,3,1,117]` (Widow, Kamala, Kate, Jane), `[1,28,1,3,1,112]` (Hulkbuster). `FUN_141ecd1c0` selects mode `0` random / `1` nearest / `2` farthest.
- **`attachment` (`0x30` B records, `11–42` per hero):** `+0x00` name string ptr, `+0x10/+0x20` ptr, `+0x28` sub-record count (`0x60` B runtime slots via `FUN_1416b1850`). Holds shared names (e.g. `Artifact_Darkhold`, `Artifact_Draupnir`, `Artifact_HankPymPortalDevice`) plus hero-specific entries.
- **`soundskeletal` (`0x68` B entries, `23` on Iron Man):** `+0x08` enable, `+0x0C` marker class (`0` `MarkerDetectEnvironment`, `1` `MarkerDetectField`, `2` `MarkerDetectHybridField`, `3` `MarkerEmitField`), `+0x10` index into `entity + 0xC0` (`0x40` stride), `+0x14/+0x18/+0x1C` vec3 position.
- **`materialswap` (`0x18` B records, `7` on Iron Man):** `+0x00/+0x08` sub-entry array (`0x10` B, sentinel `0xD00FD00F` in shipped data), `+0x10` name string (e.g. `burn`, `cine_eyes`, `wet_hair`, `invisible`, `invulnerable`, `ShootingGlove`, `Damaged_Flight_Material`). Checked by render-type selector `FUN_141691ce0` (type `0xC`).

### 41.7 Feedback ActionGraph nodes (registered in `avengers.exe`)

| Node | Registration | Type ID | Node / Instance size | Pins (in / out) |
|---|---|---:|---:|---|
| `FXTargetNode` | `FUN_1410434a0` | `0x350` | `0xC0` / `0x160` | 9 / 1 |
| `AGInstanceFXNode` | `FUN_14103c730` | `0x137` | `0x58` / — | 8 / 1 |
| `AGCameraShake` | `FUN_1410390b0` | `0x0C` | `0x50` / `0xC0` | 7 / 1 |
| `AGSFXMarker` | `FUN_14104fa30` | `0x357` | `0x30` / `0x90` | 6 / 1 |
| `FXEnableDisableGroup` | `FUN_141043420` | `0x349` | `0x30` / `0x70` | 3 / 1 |
| `AGMessageReceiveFXDestructionNode` | `FUN_141040ab0` | `0x20F` | `0x48` / `0x80` | 1 / 3 |
| `AGMessageReceiveFXDestructionShardNode` | `FUN_141040b30` | `0x210` | `0x48` / `0x70` | 1 / 1 |
| `Shake_ResourceID` | `FUN_141045f20` | `0x1B` | — | separate from `AGCameraShake` |

- `AGCameraShake` (`FUN_14174d500`) writes node floats `+0x30/+0x34/+0x38/+0x3C` to output pins `3/4/5/6` (semantic names **OPEN**).
- **Vibration is settings-only:** searching all decompiled functions for `Vibration` hits only settings/UI (`GameSettingId_Vibration`, id `10`); no gameplay FX/AG vibration consumer was found (**OPEN**).
- **Zone closure & restyling:** `fx_*` zone objects and their dependencies must live inside the manifest closure to be portable. Always clone FX/projectile objects under fresh IDs before recolouring (see §24.2).
- **EMP burst-ring negative finding:** on Iron Man's `heroic_g_emp` (move `530`, FX key `0x3f18a6df`, 33-entry timeline), retiming all 24 nonzero MeleeMove timeline entries by `frame // 4` kept the blast, electricity, and outer burst ring — proving the outer burst ring is not timed by those entries.

## 42. Intrinsics, heroics, power meter, traversal, forms, flight

### 42.1 Overview

**FACT (partial)** (executable and shipped-data evidence, with items still open).

- The **`powermeter`** component drives hero energy meters: heroic charge, intrinsic resource, revive, etc. Heroic activations are moves plus statecontrol gates plus meter spend (opcode `0x13` mode 5 pays type-4 move conditions). Heroics are generally **exclusive** (one active at a time), gated by statecontrol.
- Hulkbuster is a separate object (zone 821, own hub/skeleton), not a form of Iron Man in data terms. Kamala uses form groups in her moveset profile/statecontrol. Iron Man has flight branches (the flyer shell).
- Historically the game's "powder meter" (the intrinsic resource) was traced with hit/damage events (opcodes and meter events opcode 0x13) and `powermeter` DTP rows. Iron Man `7:250811`: 20,464 B raw = 16,928 B body + 3,536 B relocations; **33 meter entries**.
- **`PowerMeter` record layout:** `+0x00/+0x08` points to **`0xF8`-byte records**. Heroic UI kinds `0–2` at `+0x8C` use default icon `+0xC8` with ordered variants `+0xD8/+0xE0`. The intrinsic UI path reads `+0x98` for `SetCharacterUI`. Meter HUD state is driven by `AGInstancePowerMeterUINode` (type `0x16b`, `0x38` bytes, vtable `0x142aa1c60`, execute `FUN_14179e150`): bits `0–6` update the `0x24`-byte UI entry flags (`+0x1C`/`+0x1D`, including `HideBurndown` at `FUN_1422ce860`).
- **Hero name string:** `ReadHeroCharName` reads the `powermeter` DTP row 11 `+0xB8` character string (rows 12/13 `+0xB8`, row 25 `+0x98` also carry it). In stock Iron Man this string is `"Ironman"`; enemies read as `"Default"` and are rejected. This string is the canonical owner-name identifier separating playable heroes from enemies.
- **Arc Tempest example (Thor/Jane):** selector `410` reads melee `+0x175` + flag index; opcode `19` op `1` uses meter key `0x9abfbb50` on release. Runtime fields (`0x38` stride): `+0x2c0` progress, `+0x2dc` timestamp, `+0x2e4` charges, `+0x2e5` capacity, `+0x2e6` readiness. Iron Man state `482` adds slot `0x1a1` and callback `92` for `FlightEnergy`.

### 42.2 PowerMeter cloning pattern *(custom-mod example)* — FACT (offline)

Cloning stock Iron Man `7:250811` (20,464 B raw) for a custom hero demonstrates the exact owner-string layout:
- Body offsets `299..305` hold the null-terminated character name (`Ironman\0` → e.g. `Wasp\0\0\0`), keeping size, layout, and relocation table identical.
- Four pointer sites resolve to that string: body **`+0xDF8`** (row 11 `+0xB8`), **`+0xEF0`** (row 12), **`+0xFE8`** (row 13), and **`+0x1B68`** (row 25 `+0x98`). Skill strings (`Skills_IronMan_ArcExplosion`, `Skills_IronMan_ArcLaserBlast`, `Skills_Ironman_Hulkbuster`) stay separate.
- Repoint the hero hub's `powermeter` component key (`0x038630d1`) to the cloned `(7, id)` DTP.
- **Open:** live verification of every HUD/owner consumer after renaming the PowerMeter string.

### 42.3 Forms, flight, and scaling

- **Transplanting animations onto a flyer shell:** an Iron Man-based hero can transplant Black Widow's melee bank (`1,094` rows; extra rows `1060–1093` serving custom move slots `635–668`, custom key band `0x4E000000`+).
- **Uniform scaling:** `SetUniformScaleFn` (RVA `0x1B109C0`) safely scales rendered transforms from `0.25×` up to `5.0×` (and tested at larger values up to `50×` for giant-form experiments). Uniform transform scaling is **only proven for rendered transforms** — physics capsule, hurt volumes, melee reach, targeting, projectiles, camera, navigation, and replication must be checked separately (**OPEN**).
- **Camera controllers:** `ExplorationCameraController` RVA `0x1A5B9C0`; `AimCameraController` `FUN_141A68BB0`.
- **Scale system functions:** `FUN_14103e2b0`, `FUN_141757bb0`, `FUN_14179f550`, `FUN_141b109c0` (the setter), `FUN_1419420b0`.
- **Flight capabilities:** `globalenhancementdata` (`7:1444609`, 5,893 records, stride `0xC0`) defines IDs **15, 16, and 17** (`Skill_Movement_IncreasedFlightRegenRate`, `IncreaseHoverTime`, `IncreaseFlightSpeed`), which appear exclusively in the capabilities `+0x48` list of Iron Man, Thor, and Jane Foster (not Hulkbuster).

## 43. Abilities, capabilities, skills, and the skill tree

**FACT (partial)** (executable and shipped-data evidence, with items still open).

### 43.1 Abilities and capabilities

- Hero abilities (heroic moves, intrinsic abilities, traversal abilities) combine moves, statecontrol gates, and capability entries. `CapabilitiesComponent Init` (`FUN_141e2a990`) reads the component DTP: `+0x00/+0x08` traits go through `FUN_141dd64f0`, and `+0x48/+0x50` enhancement IDs go through `FUN_141dd3dc0(component, id, 4, -1)` → `Enhancement::ApplyTraits` (`FUN_141ddd840`).
- All 819 IDs across the 13 heroes' `+0x48` lists index `globalenhancementdata` (`7:1444609`, 5,893 records, stride `0xC0`). IDs **15, 16, 17** (flight regen, hover time, flight speed; category byte `+0x98 == 3`) appear only on Iron Man, Thor, and Jane Foster.

### 43.2 Skill tree layout (roster `7:1133877` row `+0x1F0/+0x1F8`)

**FACT (offline):** each `0x248`-byte roster row points to its skill category array at `+0x1F0` (count at `+0x1F8`).

| Unit | Size | Key fields |
|---|---|---|
| Category | `0x118` | `+0x00` kind (`1`), `+0x0C` category ID (`0` Primary, `2` Specialty, `6` Mastery, `7` Champion), `+0x10` `u16` name string ID, `+0x20` key ptr, `+0x28` hash, `+0x30` group count |
| Group | `0x38` (at category `+0x38`) | `+0x00` `-1`, `+0x04` group ID, `+0x08` `u16` name string ID, `+0x20` hash, `+0x28` skills ptr, `+0x30` skill count |
| Skill record | `0x820` | `+0x04` slot ID (shared across heroes), `+0x80` trait/unlock ID (into `globaltraitdata`), `+0x88` skill hash, `+0x8C`/`+0x8E` `u16` name/desc string IDs (c6), `+0x9C` shared category label string ID, `+0x108` ptr to `u32` prerequisite hash array, `+0x110` prereq count, `+0x180` tutorial media ptr, `+0x1F8`/`+0x220` icon texture IDs (c5), `+0x200`/`+0x218`/`+0x228` icon path ptrs, `+0x240` name key ptr, `+0x7B8..+0x7C3` three raw `u32` per-hero tags (`0x01B03154` = none) |
| Rank blocks | `+0x000`, `+0x268`, `+0x4D0` | `+0x80` trait ID, `+0x88` hash, `+0x8C`/`+0x8E` `u16` name/desc (rank 1/2 text at `+0x2F4`, `+0x55C`). Choice records have kind `+0x08 == 3`. |

- Stock heroes have 4 categories, 16 groups, and 129 skill records.
- **Note on relocation order:** stock `globalplayablecharacterdata` relocation lists are **not** strictly DFS-ordered (c0 has 408 inversions in vanilla); the loader does not require sorted c0 entries.

### 43.3 Native purchase costs (`globaltraitdata` `7:1140227`)

- Purchase costs are **not** stored inside the GPCD skill record. They live in `globaltraitdata` DTP `7:1140227`: **5,601 records**, stride **`0x260`** (array pointer at body `0x2CB8 + 8`).
- Record fields: `+0x00` trait hash, `+0x24` category, `+0x48` cost A (regular skill points), `+0x4C` cost B, `+0x54` requirement index (`0xFFFFFFFF` = none), `+0x58` resource amount, `+0x60` resource ptr, `+0x7C` trait gate, `+0xA0`/`+0xA8` extra traits, `+0x248` licence hash.
- Cost distribution across all 5,601 records: `5,005 × (0, 0)`, `595 × (1, 0)`, `1 × (99, 0)`. Among Iron Man's 129 stock skill nodes (also copied by the Wasp custom mod), 20 active skills (category 13) cost 1 point; the rest cost 0.
- **Open live check:** on-screen rendering and purchase/save persistence of modified skill trees are **OPEN** (one modified text+icons build reached rotating loading tips and exited with code 5; the root cause of the earlier infinite load remains unresolved).

## 44. Outfits, appearance, materials, UI, audio, localization

**FACT (partial)** (executable and shipped-data evidence, with items still open).

### 44.1 Appearance and outfits

- Hero variants live in the roster record variant array (`+0x170`, entries **0xB8**, `+0x08` u16 zone id). Each variant points into a zone/outfit setup.
- **AppearanceOutfitEntry:** stride **0x1C bytes** (outfit slot records: outfit id, mesh/material/icon refs, flags).
- **Equip vs preview:** the virtual equip function is at RVA **0x22F2070**. Roster-selection slot 52 (`RVA 0x233E820`) is **preview-only** and does not equip the outfit. Use the equip path for real outfit changes.
- **Mod outfit gate:** archive id ≥ 12 content is gated in the outfit/mesh path. It requires a `charactermesh__…` path and an active outfit entry. A new mesh must follow the `charactermesh__<hero>__<slot>__<part>__<part>__versionNN` naming pattern (example from the Wasp custom mod reusing Kate Bishop's mesh: `charactermesh__kate_bishop__bodysuit__body__body__version02`), be listed in the outfit entry, and be equipped. This gate is why a plain mesh swap sometimes shows nothing.
- **Outfit card art:** referenced through UI resource paths and texture ids. Hero list cards use the roster inline string at `+0x40/+0x48` and the card text at `+0xD8`; outfit cards use `globaloutfitdata` (DTP `1138808`), outfit records, and `catalog` nodes. There is **no `+0x218` icon field** in the roster record.
- **UI puppet identity:** the armor-display / UI preview puppet reads the character base zone at `character +0x08`. If cloned UI puppet objects keep the donor hero's base zone (e.g. `2278` Iron Man instead of the custom hero's zone), the preview puppet renders the wrong hero identity. New type-17 string IDs should avoid colliding with stock IDs (use IDs `> 32541`, or above `60000` for full isolation).
- **Material slot count:** reusing a body mesh with a different material slot count than the template truncates or mismatches slots (e.g. Iron Man MarkIVIconic has 21 material slots, Kate Bishop's suit has 24).
- **Wardrobe dependencies:** an outfit requires a complete mesh/material/texture closure, outfit entry, and skeleton/mesh binding; the body mesh donor may differ from the skeleton donor.
- **Suit content location:** hero bodies live in `hybrid_*` DRMs, not the gameplay DRM. Keep outfit package data (body, materials, textures) separate from gameplay data when designing a hero.

### 44.2 Presentation: names, strings, icons, UI, audio

- **Localization:** see §23. Roster name/real-name strings reference type-17 tables; keep custom string IDs in an unused band (e.g. `62400`–`62599+` per hero; stock stays `< 60000`) to avoid colliding with stock or other mods.
- **UI:** GFx/Flash menus and HUD (§26) — roster selection/preview, skill cards, cosmetic thumbnails, and power meter HUD.
- **Audio:** the `7:19 → 7:113 → 7:13 → type 6 FSB5` chain is **not proven** (§17.2). No typed reference to type 6 exists; only 12 statecontrol slot-5 IDs are unambiguous type-6 references. Live test 4 loaded a custom FSB5 without crashing, but the sound was not clearly audible (**OPEN**).
- **FX:** §41; private FX object copies keep changes hero-local.
- **Voices/barks:** dialogue uses subtype 74 and voice assets live in type 6; the `7:19` trigger route is not established (**OPEN**).

## 45. Saves and profiles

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
- **Profile contents:** JSON keys cover progression, unlocks, currencies, gear inventory, skill trees, outfits, campaign progress, challenge tracking, companion choice, and settings. Any save edit must decrypt, modify JSON, re-encrypt with the original 8-byte seed, and recompute the 8-byte CRC-64 trailer.
- **Offline unlocks:** roster licences/ownership flags, hero rows, and outfit entries decide what is available offline (including offline unlock of Spider-Man nameplates, emotes, outfits, and XP).
- **Custom-hero persistence:** do not use a modded character in a primary campaign save until persistence is validated. Keep backups before any save test, and keep `hero_id` (`+0x08`) stable across updates so saved selections are not orphaned.

## 46. Custom characters: verified rules and live experiments

This chapter consolidates the engine rules and live-game findings discovered while building and testing **custom-hero mods** (none of the custom IDs or mod builds below are part of vanilla *Marvel's Avengers*). All rules are stated in terms of game data and executable behavior — no external SDK or runtime tool is required to apply them.

### 46.1 Design rules

- Prefer native systems: clone stock resources and patch fields rather than fabricating binary formats from scratch.
- Give every custom hero its own copies of everything it modifies under fresh IDs (DTPs, FX objects, strings, projectiles, banks). Shared edits alter stock heroes (e.g. modifying Iron Man's uncopied projectile or Hulk's rock changes stock heroes too).
- Keep all dependencies inside the hero's manifest closure so no hero silently relies on another mod's archive.
- Test one change per game launch and record the archive set, change, and result.

### 46.2 The 25 verified engine and data rules

Status legend: **PROVEN** = observed in the running game; **EXE** = read in `avengers.exe` decompilation; **DATA** = measured in shipped archives; **UNKNOWN-CAUSE** = observed result without a full mechanistic proof; **HYPOTHESIS** = untested.

| # | Rule | Status | Evidence |
|---:|---|---|---|
| 1 | Do not strip base attacks blindly when adding moves; pruning removes group members and strands untouched air/ground chains | PROVEN | Live test comparison (121 attacks / 51 groups) |
| 2 | A new MeleeMove record, custom key (`0x4E..` band), new state in the hero's **local** graph, and appended bank entry (`>=` original count) all execute | PROVEN | Live tests 2C–2F |
| 3 | A new `0x1C` condition record appended outside the original pool A-poses; overwriting an **original** condition's key and retargeting its dedicated transition plays | PROVEN, UNKNOWN-CAUSE | Live tests 2/2B/2G/2H/2I vs 2D/2F/2J |
| 4 | Multi-block CDRM resources must be appended at EOF with no trailing zeros inside `loc.size`; rewrite both manifest location and TIGER directory row | PROVEN | Live tests 3/3B (crash) vs 3C/3E |
| 5 | Timeline sharing (copying count `+0x00`, pointer `+0x08`, and FX key `+0x24` from a shipped record in the same table) produces blast + body electricity | PROVEN | Live test 3C |
| 6 | Swapping a bank entry's `7:19` event list fires camera shake / explosion events | PROVEN | Live test 3E |
| 7 | A new type-2 clip with ID `< 150000` declared in the hero DRM plays even when its manifest index comes after the bank | PROVEN | Mod live test 1 (synthetic clip `149001`) |
| 8 | Keep `man_bubble_shield` first in Iron Man-derived DRM dependencies | PROVEN | Crash testing on dep order |
| 9 | AnimLib bank initialization is one-shot; any clip not resident when the bank initializes becomes `-1` forever | EXE | `FUN_1412f7560` / `FUN_1415b0d30` |
| 10 | Clips from another hero play through a cloned bank (retargeting works across humanoids; bone coverage example: Hulk→Cap 79/84) | PROVEN | In-game Widow→Iron Man bank transplant |
| 11 | Melee, evade, and locomotion banks line up slot-for-slot across heroes | DATA (melee PROVEN) | Cross-hero bank comparison |
| 12 | New states must live in a **local** node graph, never an external shared pool graph | OBSERVED | Chimera load crash when placed in pool graph |
| 13 | The `0xacb8a2f` projectile graph exists identically in all 9 checked heroes (entries: Iron Man `16`, Widow `45`, Hulk `17`, Thor `129`, Cap `118`, Kate `96`, Hawkeye `131`, Black Panther `115`, Winter Soldier `123`) | DATA | Type+edge hash check across hero DRMs |
| 14 | Moving Hulk slam directly onto Cap heavy via record+anim slots A-poses (`+0x3F4` is kit index, `FUN_141aa73c0`) | PROVEN (negative), UNKNOWN-CAUSE | Live test |
| 15 | Timeline `0x68`-byte entry stores opcode at `+0x10` (`0x00..0x28`; `{8,10,11,12}` dead), 30 fps frame at `+0x0C`, enabled byte at `+0x00` | EXE + DATA | `FUN_141e57e20`, `FUN_141e54040` |
| 16 | State machine loader filters `src != 0xFF`, `dst != 0xFF`, `+0x1F != 0`; per-tick selector picks lowest `+0x64` priority (`0xFF` when `+0x6C & 8`) | EXE | `FUN_141225000`, `FUN_14122a430` |
| 17 | UI portraits/cards (`SetHeroCardData`), cosmetic thumbnails (`CosmeticVendor_Type_%s_thumbnail_%s`), and skill icons (`FUN_14135c6e0`) bind through Scaleform GFx | EXE | `FUN_14221f4e0`, `FUN_1421badb0`, `FUN_14135c6e0` |
| 18 | Previous-move list `+0x248` is an array of **`u32` record indices** (4-byte stride, count `+0x250`); `+0x23C`: `0` = only after listed, `1` = not after listed; `+0x324`: `0` = no time limit | EXE + DATA | `FUN_141a97890` |
| 19 | A cloned move replacing its template must also be added to every previous-move list naming the template (lists hold indices, so pointer retargeting misses them) | DATA | Follow-up chain check |
| 20 | Recycle the move's own replaced template slot first (same machine, no vanilla move lost) | PROVEN (`heavy_g_combo_1`, slot `0x265b0`) | Live tests 2D/2F |
| 21 | Light and air moves share **one** `0x1C` condition record between gate and entry: collect transitions before rewriting keys | DATA | Prevents moves entering the old state |
| 22 | Only the body mesh and output mesh DRM affect rendered body selection; there is no separate `skeleton_drm` field consumed by the engine | DATA | Body loading trace |
| 23 | Multiple custom heroes sharing one shell can coexist in a single `globalplayablecharacterdata` table if each gets a unique object number, `hero_id`, `key4`, and free hero number (`0x05, 0x08, 0x09, 0x0A, 0x0C`) | DATA (offline merge) | 4-hero in-memory merge |
| 24 | Patching a resource requires updating manifest `body_size`, `ref_size`, and a free `decomp_offset`, plus 16-byte padding + `NEXT`; any payload longer than declared triggers "Error while reading game data" | DATA + OBSERVED | 306-byte-over build crashed on load |
| 25 | A chained hit must keep its template's previous-move list, not only the authored hit; `<template>_close` is the opener picked first near a target (Iron Man light; Cap and Winter Soldier heavy) | PROVEN | Confirmed in-game (chain restarted at hit 1 without it) |

### 46.3 Custom-mod case study: Wasp *(not vanilla)*

Concrete IDs from a **custom-hero mod** (not shipped in the game) built on Iron Man's flyer shell with transplanted Black Widow melee animations:

- **Roster identity:** `AV1_Wasp`, hero number `0x08`, `hero_id = 1599128512` (`0x5F50C3C0`), `key4 = 0x801908e3`, `+0x108 = 0`, `+0x11C = 1`, object `21984`, roster index `13` (in a 14-row table). Body mesh follows the mod-gate pattern (`charactermesh__kate_bishop__bodysuit__body__body__version02`).
- **Animation path:** `animated` `13052597` (`c2` ref at `+0x1C90` → character graph `13052822`, bank override at `+0x1C98` = `13052823`, graph `c1` refs into pool `13052821`). Private bank `13052823` carries `1,094` rows; rows `1060–1093` serve move slots `635–668`. Editing fragments `49`/`1060` alone did nothing because the active path ran through the character graph and private bank.
- **Move table:** `13054398` (642 records; `635–641` cloned from Iron Man). Key formula: `key = 1308622848 + N - 635` (slot `635` = `0x4E000000`, slot `668` = `1308622881`).
- **PowerMeter clone:** `7:13111504` (from stock `7:250811`, only body offsets `299..305` changed `Ironman\0` → `Wasp\0\0\0`; all four pointer sites `+0xDF8/+0xEF0/+0xFE8/+0x1B68` resolve to `Wasp`). Core `7:13106982` component key `0x038630d1` repointed to `7:13111504`.
- **Giant slam pilot:** Hulk `power_attack_ground_generic` (bank `250310` fragment `196`, clip `9062`) adapted as clip `149850` in bank `13052823` row `1087`, slot `662`, with timeline FX refs `250478/250479` plus camera shake (live visual result **OPEN**).
- **UI puppet pitfall:** preview puppet objects `21985–21987` retained base zone `2278` (Iron Man) instead of `21984`, and `character +0x08` controls the displayed puppet identity.
- **Audio state:** `1,716` SoundPlex IDs (only `136` private) and all `2,226` type-6 entries remained stock; custom audio remains **OPEN**.

### 46.4 Local-player identity and runtime observation notes

Game-engine paths useful when tracing a hero at runtime:

- **Local-player node:** `AGInstance1stLocalPlayerNode` vtable at RVA `0x2A9EC68`, slot 1 → `0x1797890` → calls `0x1D8F960`; data at RVA `0x4DE1E70`, pointers at `+0x620` and `+0x3490`; component index RVA `0x321D98C`; active provider via `0x13A76A0`.
- **Owner distinction:** `PowerMeter` row 11 `+0xB8` returns the hero name string (`"Ironman"`, or e.g. `"Wasp"` in a custom mod) while enemies return `"Default"`. Checking both the generation-checked local-player handle and this name prevents confusing remote/AI actors with the local hero.
- **Move dispatch:** `FUN_141e7c720(component, u16 move_index)` starts a melee move; active selector index sits at `0x1A99EB0`; hit registry sits at `0x1DD4F90`.
- **Observed live limits:** slot `454` = back evade; `505` = vault start. Scale setter `RVA 0x1B109C0` scales rendered transforms (`0.25×`–`50×` observed), while camera controllers sit at `0x1A5B9C0` (`ExplorationCameraController`) and `FUN_141A68BB0` (`AimCameraController`).

### 46.5 Mod live-experiment record

**LIVE TRACE** (custom-mod tests run against the PC game):

| Test | Change | Result |
|---|---|---|
| 2G–2I | alignment, transition order, OR-gate swaps | A-pose (ruled out those causes) |
| **2J** | `tr[4].dst: 6 → 38` plus `0x26890+0x10` → `0x4E000000` | **PASS** — plays Widow kick `15513`; proves new T0/S0/`st[38]`/entry `1060` all execute |
| 3 | MM[635] → MM[530] `heroic_g_emp` timeline, level 9 in place | crash on Chimera load |
| 3B | same with level 7 | crash on Chimera load |
| **3C** | appended cleanly at EOF + manifest record 5 + TIGER dir record 5 (no trailing zeros) | **PASS** — loads cleanly, plays Widow kick + EMP radial blast & body electricity |
| 3D | 24 non-zero `heroic_g_emp` timeline entries retimed by `frame // 4` | loads, blast/electricity still work; outer burst ring still appears (burst ring is NOT from those MeleeMove timeline entries) |
| **3E** | 3D + 4-byte patch on bank `12956359` entry `1060` `+0x08`: `7:19 2439793 → 7:19 12957874` | **PASS** — camera shake (`Camera_Ironman_Heroic_Support_Start/Stop`) + `explo_hit` fire live during Widow kick `15513` |
| 4 | custom type-6 FSB5 (0.75 s 720 Hz zap chime) on `6:971/2051/2078` | loads without crash; chime not clearly audible (vanilla `6:971` header uninspected) |

## 47. Spider-Man PS4→PC research findings

Spider-Man shipped only on PlayStation (PS4 final build `1.000.055`, `CUSA14030`), yet most of his roster slot and several structural references already exist in the PC game. This chapter documents the verified PS4→PC findings.

### 47.1 Roster row and archive facts

- Vanilla PC archive 11 already contains `AV1_SpiderMan` at record **10** (`hero_id = 0xB6525ABD`, enum `17`, licence `DLC_Hero_SpiderMan`, flags `+0x130/+0x131 = 01 00`). However, `avengers.exe`'s licence table (`PTR_s_bigfile_000_142ae6ff0`) has **no** Spider-Man licence.
- **Exact PC unlock delta (14 bytes in DTP `7:1133877`):** record 10 `+0x10C` `DLC_Hero_SpiderMan` → `DLC_Hero_KateBishop`; `+0x130/+0x131` `01 00` → `00 01`; and the two licence-type unlock conditions under record 10 `+0x188` get the same licence swap. Relocations and everything else in the DRM stay identical. **Never add a `license` line to a mod `.nfo`** — the engine hangs waiting on an entitlement that never arrives.
- Reference plaintext mod archive (`bigfile._mod.ps4_spiderman.000.000.tiger`, package `20`): ~1,179,445,632 bytes, 494 manifests, 6,257 unique sections. Hub `7:4070160`, zone `17204`, melee moves `4070106`, animated `4070079`, statecontrol `4070126`, movesetprofile `4070107`, powermeter `4070113`, character `4070086`, 51 components (full row in §29.1).
- Outfits follow the mod-archive gate (`archive id ≥ 12`, `charactermesh__` path, active outfit entry; §44.1).

### 47.2 PS4 → PC format conversion findings

- **Models:** both PS4 and PC use `Nesh`, but vertex formats, normal encodings, and LOD flags differ. PS4 splice/extra data includes 64-bit pointer views (e.g. behind `0x2d10/0x2d18`, which hold `0xCC` padding) — do not read PS4 banks as PC banks.
- **Textures:** PS4 uses GNF-tiled layouts; detile per format before writing the PC linear `type 5` layout (`0xC1CD` magic, DXGI = engine format + 3; §16).
- **Materials and shaders:** shader libraries must use PC identity and PC locations and appear **before** any material referencing them in the same manifest. Five early converted shader libs failed load because their manifest `body_size`/`ref_size` disagreed with the payload. The converted port ships 8 assembled shader libs (`323633–323640`) plus ShaderLib `293101` in archive `20`, and references update1 DTP `3106442` (`824 B`) where vanilla points at the update2 `852 B` copy.
- **Manifest locations:** every reference to a vanilla asset must use the PC location `(archive, offset, size)`, and blobs must follow ascending `decomp_offset` with 16-byte padding + `NEXT` tags.

### 47.3 Web-ribbon shader translation findings

Key IDs and verified translation results for Spider-Man's web ribbons (skinned variants remain **OPEN**):

- **Assets *(from the unofficial PS4→PC port mod)*:** web mesh `4074802`; materials `4074331` and `4073912`; 8 assembled shader libs `323633–323640` (Pass 1–4 VS/PS pairs); VS templates `292230–292239`; PS templates `290270–290273` and `296891–296898`.
- **Textures:** swirl displacement `101993` (VS `t0`, sampler `s11`); silk `191276` (`t0`/`s0`). VS template `292236` Entry 9 (Entry 10 = dual-quaternion) maps to PS4 shader `179769`.
- **Interface match:** PC shader `292238` and PS4 shader `163107` **are** the same program (an earlier claim that they differed is **RETIRED**). After deriving the attribute map from `292238` and applying the StreamDecl remap to `NORMAL0`, entries `0` and `8` match bit-for-bit in WARP stream-out checks.
- **Skinning root cause:** skin weights were being flushed to zero as denormals (`attr1` never carried `255`); fixing integer transport made weights and bone indices bit-exact.
- **Palette mapping:** `cb1` header + `t74` records; constant-buffer indexing is in dwords; bit-mask rule `>> 8u` / `>> 16u`. Cutout entry 1 uses Bayer dither discard.
- **Open:** skinned web-draw variants, Entry 10 dual-quaternion path, and full end-to-end in-game web ribbon rendering.

### 47.4 The `World::AcquireEntity(21224, true)` crash

- Selecting Spider-Man crashed at `avengers.exe+0x13B7412` (`mov rdx, [rbx+0x10]`, `rbx == 0`) inside `World::AcquireEntity` (entry `0x13B7200`, world entity map `[0x347D7B0]`, nodes `{next, id, value}`). Failing id: `0x52E8` = **`21224`**.
- **Ruled out:** removing the two type-14 records `21224` / `21225` (`wp_spiderman_animated_web_right`/`_left`) did **not** fix the crash. The PC set owns no type-14 `21224` at all (the ID exists as types 2, 5, 17, and 7 sub-109), and the fault happens **after** `0x15B1650` already returns a resource handle — the entity registry lookup returns null.
- **Observed runtime guard:** skipping completion at RVA `0x13B74C0` when the entity pointer is null avoids the crash. A pure-data root-cause fix remains **OPEN**.

### 47.5 Diagnostic engine addresses and story-movie naming

- **Read-failure diagnostics:** `ArchiveFS::Open` (`RVA 0x12CE7C0`; note the engine reads `loc+4` at `0x12D1378`, not `loc+0x10`); read-status callback (`0x15B354A`, registers `[r14]`, `[r14+4]`, `[r14+8]`, `[r14+0x10]`, `[rbx+8]`, `[rbx+0x18]`, `[rbx+0x20]`); collection walker (`RVA 0x1586F00`).
- **Story movie naming:** the story-mode movie folder under `game/bin` uses a ROT13-obfuscated name (`Cnpx_Fcvqrezna` = `Pack_SpiderMan`), and movie files inside follow the same pattern (`Fcvqrl_…` = `Spidey_…`).
- **Offline unlocks:** offline save edits can unlock Spider-Man's nameplates, emotes, outfits, and XP (keep backups; §45).

# Part V — Reference

## 48. Executable address index

Addresses are for the Steam PC build 2.8.2 (`avengers.exe`, image base `0x140000000`). "FUN_…" names are Ghidra's; "RVA" values are relative offsets from the image base. Addresses can shift on other game builds; re-verify with the PE reader and the raw decompilation before reuse. Verified against Steam PC build 2.8.2 (`avengers.exe`) and shipped data.

### 48.1 Archive, loader, and mods

| Address / RVA | Role |
|---|---|
| RVA `0x15ABEC0` | **`FUN_1415abec0`: relocation applier at load** (not `0x15A9240`) |
| RVA `0x12CE7C0` | `ArchiveFS::Open` |
| RVA `0x12D1378` | Engine location size read (`loc+4`) |
| `0x15B354A` | Read status callback (log `[r14], [r14+4], [r14+8], [r14+0x10], [rbx+8], [rbx+0x18], [rbx+0x20]`) |
| `0x15B1650` | Resource request → handle |
| `0x15AD610` | Request callback/arg used by the request path |
| `0x13B7200` | `World::AcquireEntity` entry |
| `0x13B74C0` | Entity completion call (null-entity guard target for `21224`) |
| `0x13B7412` | Crash site in `AcquireEntity` when registry result is null |
| RVA `0x1586F00` | Collection walker |
| `0x347D7B0` | World entity map object (buckets, count, bucket count) |
| `0x142A58040` | Wrapped key material (default0/default1) |
| `0x142A58150` | Key set for archive id 10 |
| `0x142A58BB0` | Master key state |
| `DAT_142A58410` | Permutation table for cipher variant 1 swaps |

### 48.2 Input and statecontrol

| Address | Role |
|---|---|
| `FUN_141f99bf0` | Logical-action provider entry |
| `FUN_14167610` | Action remaps |
| `FUN_14139bb50` | Action arbitration |
| `FUN_1413cfcb0`, `FUN_1413cfe70` | Virtual action buffer writes (`+0x18` write, `+0x20` read) |
| `FUN_1413a76a0` | Active input provider choice/resolution |
| `FUN_141e0a870` | Action filter |
| `FUN_142004450`, `FUN_141ffe5c0`, `FUN_141ffe490`, `FUN_141ffe340`, `FUN_142001080`, `FUN_141fff630` | Statecontrol transition evaluation loop |
| `FUN_1420014b0`, `FUN_142000dd0`, `FUN_1420047f0` | Condition factories |
| `FUN_141899080`, `FUN_14209b560` | Condition type `0x1C` evaluation |
| `FUN_14121cec0` | Read a graph variable (`DAT_144d97b00` for 0x1C) |
| `FUN_141dc4300` | Moveset profile reader |
| `FUN_1410422a0` | Character class reader |
| `FUN_14175f2d0` | Player data reader |
| `FUN_142077c20` | Move eligibility check |
| `FUN_142060390`, `FUN_142077e60` | Move selection |

### 48.3 Animation, state graph, and banks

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

### 48.4 Moves, damage, scale, spawn, FX, camera, local player

| Address | Role |
|---|---|
| `FUN_141e57e20` | MeleeMove timeline executor |
| `FUN_141de0cc0`, `FUN_141e83170`, `FUN_141e54040`, `FUN_141e52f40`, `FUN_141e7d3a0` | Timeline/event and combo-state readers |
| `FUN_141a95730` | DamageInfo consumer |
| `FUN_14103e2b0`, `FUN_141757bb0`, `FUN_14179f550`, `FUN_141b109c0`, `FUN_1419420b0` | Uniform scale system |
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
| `0x1A99EB0` | Active selector index |
| `0x1E7C720` | Move-start function (`FUN_141e7c720(component, u16 move_index)`) |
| `0x1DD4F90` | Hit registry |

### 48.5 Important data globals

| Global | Meaning |
|---|---|
| `DAT_14321df90` | Loaded animation bank registry |
| `DAT_1432b58f0` | Loaded clip pointer array indexed by clip id |
| `DAT_1433e0b60` | Clip residency indicators (bank-init one-shot check) |
| `DAT_144d97b00` | State-graph variable compared by condition 0x1C |
| `DAT_144d96e18` | Runtime roster table (`+0x08` records, stride 0x248, `+0x10` u8 count) |
| `DAT_144d970d4` | Main thread id (birth affinity check) |
| `DAT_1438e6850` | Object instance identity table (stride 0x140, capacity 40,000) |

## 49. Hash, key, and constant reference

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
| LocalString decode cipher | `^0xC9, +0x21, rotr 3, -0x7D, ^0x1F, -0x7B` (mod 256) | Type-17 strings (`FUN_14173c880`) |
| FX event id | `prefixed_id("FxEvent", name)` | FX names |
| DLC licence id | `prefixed_id("dlc", "DLC_Hero_<Name>")` | Roster licence |
| Locale bits | English 0 … Czech 15; ultra `0x20000000`; neutral `0xFFFFFFFF` | Locale masks |
| Move timeline event | `0x68` bytes; frame = 1/30 s | MeleeMove timelines |
| Clip ms/frame | `100` in vanilla; engine clock 3000 ticks/s | Type-2 clip timing |
| Damage classes | light `0x0b2fa647`, heavy `0xec34a476`, power `0x337a5108` | 7:80 `+0x8C` |
| Fragment node type | `0x503A1A1A` = `"Fragment"` | 7:106 node |
| Condition types seen | `0x02, 0x03, 0x04, 0x1C, 0x26` | Graph conditions |
| Component keys (hashes) | `fxeventhandler 0xbac5a9aa`, `fxtarget 0xd405b931`, `projectile 0x190d65dd`, `powermeter 0x038630d1` | Hub components |
| Roster record | `0x248` bytes; 13 vanilla rows | GPCD `7:1133877` |
| Variant entry | `0xB8` bytes; zone id u16 at `+0x08` | Roster variants |
| AppearanceOutfitEntry | `0x1C` bytes | Wardrobe |
| Skeleton bone | `0x60` bytes: offset `+0x00`, matrix `+0x10`, rest pos `+0x40`, parent `+0x50`; header maps `+0x88/+0x90`, id arrays `+0x30/+0x40` | Subtype 105 |
| State graph machine | `0x20`; state `0x88`; transition `0x70`; cond group `0x10`; cond `0x30`; edge `0x0A` | 7:106 |
| AnimLib | header `0x28`; entry `0x20` | Type 15 |
| Animated layer slot | `0x10`; bank id at `+0x08`; eager flag `+0x0C` | Animated comp |
| Layer selection record | `0x38`; host id u16 `+0x00`; kind `+0x02`; key `+0x10` | Animated comp `+0x70` |
| Bank entry | stride `0x20`: clip id `+0x00`, runtime id `+0x04` (`−1` on disk; resolved or `0xFFFFFFFF`), event list `+0x08`, flags `+0x18` | AnimLib/bank |
| MeleeMove record | `0x428` bytes; event ptr `+0x08`; parent `+0x10`; `+0x24` (copied with timeline) / **`+0x28`** (`evMeleeTerrainHit` `FxEvent` ID); damage ref `+0x3C`; condition-0x1C key `+0x168`; name `+0x180`; previous list `+0x248`; group `+0x3DC` | 7:109 |
| DamageInfo | body 800–884 B; fields `+0x08, +0x0C, +0x1C, +0x78, +0x8C` (`+0x110` element is a guess); 10 slot-6 fixups at `+0x178+0x1C·k` | Subtype 80 |
| FSB5 offset | `+0x14` in type 6 | FSB5 wrapper |
| Nesh | magic `Nesh`; see §20.2 for header/chunk layout (corrected: header `0x130`; mesh header `0x78`; part `0x70`) | Subtype 27 |
| Texture header | magic `0xC1CD`; header `0x28`; DXGI = engine format + 3 | Type 5 |
| PCD UI texture | magic `0x0003C1CD`; 40-byte header; BC1 `0x45`, BC3 `0x4A` | UI textures |
| Material | `DtaM` at `+0x94`; passes `+0x118`; texture entry `0x18` (24 B) | Type 10 |
| Save | AES-128; salt `25 E2 E3 53 51 54 76 9D` + 8-byte seed; `CryptDeriveKey 0x6801`; CRC-64 trailer (8 B); `0xDEADBEEF`; max `0x1000000` | Saves |
| Hero numbers free | `0x05, 0x08, 0x09, 0x0A, 0x0C`; `0x0E` hangs | Roster |
| Archive package IDs | `1` base, `10` update1, `11` update2, `≥12` mods (`20` Spider-Man port example) | Archives |
| Key DTP IDs | Roster `7:1133877`; `globaltraitdata` `7:1140227`; `globalcharacterstatdefines` `7:1140222`; `globalenhancementdata` `7:1444609`; `globaloutfitdata` `7:1138808`; `globalsuitcase` `7:76632`; `globalgeardata` (`DAT_144d96e80`); input `7:1127155`; localization `7:91385`; Iron Man PowerMeter `7:250811` | Global tables |

## 50. Per-hero data reference

Measured from Steam PC update 2 (archive `11`), plus `AV1_SpiderMan` from the **unofficial PS4→PC port mod** (archive `20`; **not** vanilla PC assets). Component-level IDs (meleemove, animated, statecontrol, movesetprofile, powermeter, character) are in §29.1.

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
| AV1_SpiderMan *(unofficial port mod)* | `0xB6525ABD` | 10 | 17204 | 4070160 | 4070690 | 502 | 502 / 0 / 30 | 4074726 | 581 |
| AV1_Jane_Foster | `0xE043F72F` | 11 | 21714 | 3895981 | 3899422 | 409 | 409 / 0 / 39 | 3899425 | 553 |
| AV1_WinterSoldier | `0x2242DC4F` | 12 | 9005 | 2720252 | 2718943 | 424 | 424 / 0 / 29 | 2718946 | 601 |

Rest-pose heights (max Z): Hulk 283.46, Widow 168.47, Iron Man 180.00, Captain America 182.72, Thor 183.15, Kamala 169.21, Hulkbuster 353.69, Kate 167.86, Hawkeye 181.62, Black Panther 182.00, Spider-Man *(port mod)* 181.18, Jane Foster 167.18, Winter Soldier 181.85. `Model ref` lists the **type-12 DNA database IDs**, not meshes. Spider-Man's roster row (`index 10`) already exists in vanilla PC (locked with no PC licence) and only becomes playable through the unofficial port's 14-byte patch.

- **Move counts by type:** every hero table has 4 switches; category breakdown (records, groups, templates, moves, with damage) is in §34.3.
- **Spider-Man**'s roster row (`10`, `0xB6525ABD`) is locked in vanilla PC (no licence). The zone, hub, skeleton, model, and move numbers above come from the **unofficial PS4→PC port mod** (archive `20`, `spiderman.drm`); full component IDs are in §29.1.

## 51. Open questions and retired claims

### 51.1 Open questions

**Input and state**

- Full physical source → logical action table (119 distinct action arguments; action `198` unnamed as a button). Held/press/release/repeat and same-tick semantics; user remapping.
- `584` unlinked rows of `4,815` candidate statecontrol transitions; cache invalidation; target selection; complete routes for ground/air/dodge/counter/ranged/heroic per hero.
- Moveset-profile modifier ordering, activation, removal; role of live fields `+0x120` and `+0x870`; contrast cases Kamala forms, Winter Soldier intrinsic, Iron Man flight.
- MeleeMove `+0x60` operation types `1`, `9`, and `10` (no traced reader yet); `+0x258` array contents; per-hero empty/populated counts for `+0x1C0`/`+0x248`/`+0x318` consumers.
- Full runtime meaning of timeline opcodes `0x16` (callback vs host-layer conflict, §35.4), `0x22/0x23` trait/IK use, `0x24/0x25`, `0x27`, `0x28`; exact live confirmation of merged-list tie order beyond 32.

**Animation and rigs**

- Route-0 skipped 4-byte word at `+0x78`; route-0 value selectors 2 and 3 (unverified against shipped assets); additive layers, masks, blends, nested/indirect tracks, event sync.
- Fragment properties beyond slot/loop/speed (root alignment, sync id, tri-state); why 7 hosted-root slots in Widow/Kate/Spider-Man resolve out of range, and why 19 Spider-Man clip IDs have no type-2 section; live effect of the 8,974 empty (`0xFFFF`) corpus fragments.
- Whether skeleton `+0x30/+0x40` `u16` IDs name the same bone across rigs.
- Facial RigLogic (subtype `126`) and blend-shape authoring details; Enlighten (type `13`) layout.

**Systems**

- Complete aimed shot, returning thrown weapon, and sustained beam traces (Black Widow, Thor, Iron Man); projectile component field meanings (`speed/gravity/damage/lifetime` are HYPOTHESIS); calling the native destructor (`FUN_1416c3b60` / `FUN_14169f570`) directly at runtime.
- Full melee/ranged event → FX/sound/camera/vibration/hit-reaction chain; cancellation on interruption.
- Complete DamageInfo → result trace (overrides, hit volumes, team filters, target acquisition, scaling, status, stagger, armor, invulnerability, crits, repeated-hit suppression).
- Full intrinsic/heroic/traversal lifecycle; Hulkbuster separate object; Kamala form changes.
- Full progression/persistence trace: skill tree, upgrades, gear, perks, stats, inventory, challenge tracking, unlocks, save serialization.
- Uniform scale effects beyond rendered transforms (physics capsule, hurt volumes, melee reach, targeting, projectiles, camera, navigation, replication).

**Archive, data, UI, and sound**

- TIGER header `+0x34` (`0xFFFF`); launch ID `57f1e349`; subtype-40 lists `1965052`, `1965113`, `1964760` (whether custom hero IDs must be added); `FUN_141ac8a30` and `DAT_144d970b4` zonelist loading.
- Unnamed hub component keys: `5d8eab4c`, `85f20169`, `6a8eda39`, `a254906e`, `672feed8`, Hulk-specific `f4b9876c`, `0cab14f1` (`dae0765f` = `buff`).
- Event list `7:19` per-type payloads (beyond types 0, 1, 2, 5 and the 32-byte sound header); DTP subtypes `113`, `121`, `124`; section types `3`, `4`, `16`.
- UI: on-screen rendering and purchase/save persistence of modified skill trees; earlier loading-tips infinite-load root cause; full PCD UI texture tail.
- Sound: the `7:19 → 7:113 → 7:13 → type 6` chain is not established (§17.2); meaning of the 12 statecontrol-only type-6 IDs; meaning of `7:13` kinds `0/6/7/8/9/13`; audible confirmation for custom FSB5 banks.
- Custom hero live checks: PowerMeter owner-name gate across HUD/UI; `u64` roster mask cap of 64; live behavior of `+0x130/+0x131/+0x134` and session `key4` list for mod rows; save persistence.

**Spider-Man PS4→PC**

- Skinned web-ribbon shader variants, Entry 10 dual-quaternion path, and full end-to-end in-game web ribbon rendering.
- Data-level root cause of the `World::AcquireEntity(21224)` null registry lookup (currently avoided only by guarding `0x13B74C0`).
- Read-status diagnostic at `0x15B354A`; story-mode movie integration; material slot limit on the classic body.

### 51.2 Retired claims (do not use)

| Retired claim | Correct position |
|---|---|
| "PC shader 292238 is not the interface PS4 163107 was compiled against" | Same program; after deriving the attribute map from `292238` and remapping `NORMAL0` streams, entries `0` and `8` match exactly |
| "e1 near-miss is caused by blend association" | Refuted: two real decode defects. "Waterfall theory" for e2 outputs refuted; "palette path is inert" too broad |
| "Shader skinning mismatch is a layout/permutation problem" | Root cause: skin weights flushed to zero as denormals (`attr1` never 255); integer transport fixed; palette mapping solved (cb1 header + t74) |
| "Removing the two type-14 21224/21225 records fixes the Spider-Man crash" | Wrong: crash happens after the resource handle exists; registry lookup fails. Guarding `0x13B74C0` avoids the null dereference |
| "Each roster row must be 16-byte aligned" | Only the `REC + 8` tail block is 16-aligned; row 0 starts at body `+0x18`, and a 14-row table places the next row 8 bytes off |
| "`ref_size` must equal the exact sum of relocation entries (no dead padding)" | Dead 8-byte entries of `0xCC` inside the ref region are harmless; shrinking `ref_size` shifts body offsets |
| "New states A-pose because of `DTP.clone(align=8)` alignment" / "because of T0 transition ordering" / "because of OR-gate position" | Ruled out by tests 2G, 2H, 2I (all still A-posed). The fix was the Test 2J state/transition/entry change |
| "The outer burst ring is driven by MeleeMove timeline timing" | Retiming all 24 non-zero `heroic_g_emp` entries kept blast/electricity and the ring; it is not from those entries |
| "Add a `license` line to the `.nfo`" | Never: the game waits forever on a DLC entitlement |
| "Multiple custom-hero mods can each ship their own partial roster table" | `globalplayablecharacterdata` (`7:1133877`) is a single global override; the highest-priority mounted package wins, so heroes must be combined into one table |
| "A resource blob can be appended to the archive end" | The stream requires 16-byte padding + `NEXT` tag and ascending `decomp_offset`; appending raw bytes gives "Error while reading game data." |
| "Shared effects are fine to edit for one hero" | Shared edits change stock heroes (Iron Man shots, Hulk rock). Use private copies under the hero's own ids |
| Incorrect hero IDs from early PS4 notes (Spider-Man `0x51E2E44D`, Kate `0x75935F92`, Kamala `0x651BE799`, Hawkeye `0xDF4B43CE`, Black Panther `0xA0061A2A`, Jane `0x3BF2F5AC`, Winter Soldier `0x656E63F2`, Widow `0x642DC381`, Thor `0x2320EFE9`, Hulk `0xE626572D`) | Wrong for PC. Correct PC ids are in §28.2; only Iron Man, Captain America, and Hulkbuster matched |
| Roster record has an ownership mask at `+0x210?` and icon refs at `+0x218`, `+0x220..` | No such record fields. The ownership mask is a separate **u64 indexed by roster index** (owner `+0x340`, build `FUN_141dae330`, max 64 heroes). UI uses `+0x18` name SID, `+0xD8` card text, `+0x40/+0x48` card art |
| Vanilla PC roster has no Hulkbuster row; Wasp is at "native roster number 10" | Vanilla PC has **13 records**: indices 0–12 with Hulkbuster at 6 and the locked `AV1_SpiderMan` row at 10 (Wasp is a custom mod, **not** in vanilla PC) |
| `MeleeMove +0x168` is a name hash / default state-graph id | The stored record's `+0x168` is a u32 **condition-0x1C / animation key** (no `str_hash32` match; 227/257 used by a 0x1C condition); the live component's `+0x168` is a u16 index |
| The skeleton has a global bone id at bone `+0x30`; `id40` is a secondary id space | No such bone field. Bone record `+0x30` is not a global id; `+0x30`/`+0x40` in the skeleton **header** are pointers to `u16` id arrays (`n30`, `n40`). Whether ids name the same bone across rigs is **OPEN** |
| Type 13 is a collision mesh | Type 13 is **Enlighten**; there is no collision-mesh section type |
| Sound chain `7:19 → 7:113 → 7:13 → type 6 FSB5` is proven | Not proven: no type-7 resource has a typed reference to type 6; earlier matches were id collisions; only 12 statecontrol slot-5 ids are unambiguous type-6 references |
| Opcodes 4 and 5 are both time windows; opcode `0x16` is a settled custom host layer | `4` opens a window, `5` closes it; `0x16` is traced as a callback in `FUN_141E57E20`, conflicting with the earlier host-layer claim (**OPEN**) |
| Fragment node reads `bank_id` at node `+0x10` and `frag_idx` at props `+0`; machine `+0x18` is the initial state; root `+0x08` is always the machine | Node `+0x10` stores the **context**; bank = root entry override or `*(u32*)root`; slot is `u16` at props `+0`. Machine `+0x18` is unknown; root `+0x08` is a machine in only 15/34 Iron Man graphs |
| State graph fragment edit alone changes the animation; 7:19 lists are sorted by frame | Editing fragments 49/1060 alone did nothing in the Wasp custom-mod test (real path ran through `animated` → character graph `13052822` → bank `13052823`). `7:19` events are not sorted by frame in 1,274 lists |
| Relocation applier is RVA `0x15A9240` | The applier is `FUN_1415abec0`, RVA `0x15ABEC0` |
| LocalString decode step 2 subtracts `0x21` | `FUN_14172dba0` **adds** `0x21` (mod 256); verified across 99/99 distinct encoded bytes |
| Definition 0 and 1 selector 31 share the `ActionRequested` factory; Iron Man def 0 transition `1519` is "true while LB+RB is not held" | Every hero's definition 0 is kind `0`, which registers **no** `ActionRequested` factory — missing factories fall back to constant-TRUE `FUN_142005510`, so inverted factory-31 descriptors permanently block |
| Route-1 animation factor table `DAT_1432267c0` has no known initializer | `0x141023180` populates `factor[k] = float32(1 / (2^width[k] - 1))` |

## 52. How to verify and reproduce

Every byte layout in this document can be verified independently against a PC install of *Marvel's Avengers* (Steam build 2.8.2) using standard tools (Python and Ghidra).

1. **Inspect the archives.** Parse `.nfo` descriptors in the game root, decrypt stock `0x800`-byte TIGER sectors with the key table and Pearson-hash cipher (§7), decompress CDRM blocks (§8), read DRM v22 manifests (§9), and apply the 7-kind relocation blob (§10) to read any section body.
2. **Check the executable.** Load `avengers.exe` in Ghidra at image base `0x140000000`. §48 lists the functions and RVAs referenced here. Re-verify addresses if examining a different build. Confirm each field claim by tracing its reader and writer and following one concrete hero example to its consumer.
3. **Patch carefully.** Follow the 25 rules in §46.2: keep relocation fixups, same-manifest references, 16-byte stream padding + `NEXT` order, and the bank-init one-shot rule (§38.3). Allocate fresh IDs for every cloned DTP, FX object, and string section.
4. **Validate offline.** Check relocation round-trips, manifest `body_size`/`ref_size`/`decomp_offset`, bank-init clip residency, previous-move indices (`u32`, stride 4), and non-shared condition records before launching.
5. **Test in-game.** Make one change per launch. Record the archive set, change, and result; verify with a controller, hero switching, and restarts.
6. **Label evidence honestly.** Use FACT, FACT (offline), LIVE TRACE, PLAYER CONFIRMED, HYPOTHESIS, OPEN, and RETIRED. When a claim is disproved, move it to §51.2 with the correction.

### 52.1 Contributing notes

1. Do not commit proprietary game archives, executables, saves, or personal data. Share IDs, hashes, offsets, and schemas as documentation.
2. Document negative results and retired claims — they prevent others from repeating dead ends.
3. Never assume an offline parse proves runtime behavior; mark static deductions separately from live-tested findings.

## 53. Glossary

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
| **Wardrobe gate** | Mod archive rule: id ≥ 12 content needs a `charactermesh__` path and an equipped outfit entry |

---

*End of compendium. Status labels are part of the content: do not read an OPEN or HYPOTHESIS item as a fact. When a summary and the executable or shipped bytes disagree, the executable and shipped bytes win.*