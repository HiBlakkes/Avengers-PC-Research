# Hero logos and shared tables

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. For add-on heroes that have to live in the same global tables.

### F-017: The menu library has spare hero logos, HC014 to HC017
- Where: §28.1
- Finding: Roster row `+0xD8`, `+0xE0` and `+0xE8` hold the names of three logos: colour, white and large. They are frame labels in the GFx movie in DTP `7:2639459` (`global_menus`), such as `Character_HC012`, `white_HC012` and `Character_HC012_Vector`. Labels up to HC017 already exist with blank pictures, so a new hero only needs a free label and a new texture. The `_Vector` labels are blank from HC013 on; use a normal `Character_` label for the large one there. Add-on heroes should agree on who uses which number. Used so far that we know of: HC013, HC014 and the colour label of HC015.
- Label: FACT (offline)
- Evidence: Labels and picture links read from the shipped DTP. An add-on hero with HC014 and HC015 filled in shows its own logo on the Skills card and the nameplate badge in screenshots of 2026-12-31.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A menu that ignores these fields and takes the logo from somewhere else

### F-018: A table's relocation list cannot pass 4,194,300 bytes
- Where: §9.2
- Finding: The size field described in §9.2, `(v >> 10) & 0x3FFFFC`, has room for 4,194,300 bytes. Global tables that gain rows for several heroes can reach it. When a builder grows an array by copying it to the end, drop the relocation entries of the old copy, or they stay in the list and use up the room.
- Label: FACT (offline)
- Evidence: From the width of the field. The item catalogue `7:1957241` had reached 3,760,992 bytes in our build after a few additions made that way, and the next one would have gone over.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A shipped table with a longer list that loads

### F-019: A copied object must also be named in the DRM's linked names
- Where: §9, §12.1
- Finding: The names after the section headers of a DRM say which other DRMs load with it. When a hero's tables point at a copied object, add the copy's name next to the original's in every DRM that lists the original. Objects found this way are not loaded on demand, so the game crashes the first time one is spawned.
- Label: LIVE TRACE
- Evidence: Crash log, 2026-12-31: `0x13A1389` reads address 8, called from the spawn function `0x1694820`; the request's object id at `+0x108` was a copied arrow effect that no DRM named. With 38 copies added to the lists of 15 DRMs, the same ability worked in the next session.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A copied effect that spawns without being listed anywhere
