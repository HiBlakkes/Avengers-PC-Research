# Corrections to the compendium

Read this before using `AVENGERS_COMPLETE_RESEARCH.md`. These entries override it. Entry format and labels: [CLAUDE.md](CLAUDE.md).

This is not a full review: only the points below were checked. A section missing here has not been confirmed.

### C-001: The two animation clip decoders are swapped
- Where: §15.2, §48.3
- Compendium says: | 0 | Keyframe | `FUN_141209030` → `FUN_1412266a0` | `FUN_1412095c0` |
- Compendium says: | nonzero (1) | Batch | `FUN_1411ff1f0` → `FUN_1411fe950` + `FUN_1412285a0` → `FUN_141227a30` | `FUN_1411ff740` |
- Finding: Clips with `+0xB3 == 0` (keyframe) go to `0x1411ff1f0`, or `0x1411ff740` for a single frame. Clips with a nonzero `+0xB3` (batch) go to `0x141209030`, or `0x1412095c0` for a single frame. §15.3 has this right. The format names and pointer lists in the §15.2 table are right; only its decoder columns are swapped.
- Label: FACT
- Evidence: Disassembly: `0x141205ff0` tests `+0xB3` at `0x1412060c5` and calls `0x1411ff1f0` when it is 0, else `0x141209030`; `0x1411f88c0` jumps to `0x1411ff740` when it is 0, else `0x1412095c0`. Bytes: in 6,000 clips (3,000 each from `captain_america.drm` and `ironman.drm`), all 1,939 with 0 have keyframe pointers (`+0x68..+0x78`) and all 4,061 others have batch pointers (`+0xB8..+0xE0`).
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A call path that reaches these decoders with the opposite `+0xB3` value

### C-002: Two functions apply relocations, not one
- Where: §48.1, §51.2, §10.2
- Compendium says: **`FUN_1415abec0`: relocation applier at load** (not `0x15A9240`)
- Compendium says: | Relocation applier is RVA `0x15A9240` | The applier is `FUN_1415abec0`, RVA `0x15ABEC0` |
- Finding: RVA `0x15A9240` applies relocations too: all seven kinds, in the same order. Three kinds differ. For c6 it writes a plain u16, where `0x15ABEC0` clears the u16 and ORs into the u32. For c3 and c4 it writes the id itself (all ones if the id is 0, 0 if the type has no handler), where `0x15ABEC0` looks up an index as §10.2 says. When each function is used is OPEN.
- Label: FACT (offline)
- Evidence: Disassembly of both functions. Each has one direct call in the exe: `0x1415b4c26` calls `0x1415abec0`, and `0x1415b5038` calls `0x1415a9240`. The conditions around those calls were not read.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: Proof that the call at `0x1415b5038` can never run

### C-003: Material passes are 0x118 bytes long; they are not at offset 0x118
- Where: §49, §53
- Compendium says: | Material | `DtaM` at `+0x94`; passes `+0x118`; texture entry `0x18` (24 B) | Type 10 |
- Compendium says: (`DtaM` at `+0x94`, passes at `+0x118`, 24-byte texture entries)
- Finding: `0x118` is the size of one pass record. The passes are found through the eight pointers at `+0x98 + 8k`, as §19.1 says.
- Label: FACT (offline)
- Evidence: 2,995 vanilla materials in four DRMs (`captain_america`, `ironman`, one Captain America body, one Kate Bishop body). All have pass pointers at `+0x98..+0xD0`; none has a pass or a pointer field at `+0x118`; all 987 gaps between neighbouring passes are exactly `0x118`.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A vanilla material whose pass record starts at `+0x118`

### C-004: Model records point to mesh data, not to the face database
- Where: §39.4
- Compendium says: the **model header (sub 26) holds pointers to the type-12 DNA databases** (sub 126), not mesh lists
- Finding: A model record (type 12, subtype 26) refers to its mesh data (type 12, subtype 27), as §20.2 says.
- Label: FACT (offline)
- Evidence: All 1,266 type-12 references from model records in the four DRMs of C-003 point to subtype 27; none point to subtype 126.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A vanilla model record with a reference to a subtype 126 resource

### C-005: Appending a resource to an archive is allowed only when done completely
- Where: §8.3, §46.2 rule 4, §51.2
- Compendium says: If you append data at the end, or reorder blobs, the reader loses sync.
- Compendium says: | 4 | Multi-block CDRM resources must be appended at EOF with no trailing zeros inside `loc.size`;
- Compendium says: | "A resource blob can be appended to the archive end" | The stream requires 16-byte padding + `NEXT` tag
- Finding: These read as opposites. The likely meaning: raw appended bytes fail, while a complete CDRM resource at the end works if both the manifest location and the TIGER directory row are updated. Whether the `NEXT` tag is needed in that case is OPEN.
- Label: HYPOTHESIS
- Evidence: Reading §46.5 tests 3, 3B and 3C together. We have not repeated those tests.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A complete, correctly listed appended resource that fails to load

### C-006: The length unit is not proven
- Where: How to read this document, §2.3
- Compendium says: Coordinates are Z-up, centimetres.
- Compendium says: Skeleton and world space: Z up, centimetres.
- Finding: Centimetres is a plausible reading, but §39.1 and §39.2 of the same document call it a hypothesis. Do not treat it as proven.
- Label: HYPOTHESIS
- Evidence: Rest-pose heights are plausible in centimetres (Captain America 182.72, Iron Man 180.00, §39.2). No unit was found in the exe or files.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A length with a known real-world size that does not fit centimetres

### C-007: The size in a section entry does not count the relocation table
- Where: §9.2
- Compendium says: Section size (raw resource payload size, body + refs)
- Finding: `+0x00` of a section entry is the size of the body alone. The relocation table's size is kept apart in `+0x10`, as the text below the table says. Writing the sum into `+0x00` makes the loader wait for bytes that never come; our game then crashed when the waiting part was cancelled.
- Label: FACT
- Evidence: Shipped bytes: for 663 sections of types 7, 10 and 12 that have a relocation table, in four main menu DRMs, `+0x00` plus the size from `+0x10` equals the unpacked length every time. Crash logs of 2026-12-30: the cancelled part was a model header with the wrong sum in three of three dumps, and the crash was gone with the sizes corrected.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A shipped section with a relocation table whose `+0x00` equals the full unpacked length
