# Models that vanish, and what a new hero needs

Entry format and labels: [CLAUDE.md](../CLAUDE.md). By KMHTech. Faults that cost us time, so that they do not cost you any.

### F-034: The distance pairs in a mesh's LOD bands are near and far view distance
- Where: §20 (the LOD band row)
- Finding: In a `0x48`-byte LOD band the near distance is the float at `+0x14` and the far distance the float at `+0x18`. A group is drawn only inside the band it names at `+0x28`. A body usually has a group for every band, but a part can be in the closest one only, and then it is gone as soon as the camera is farther away. That is how an imported face or body can look right up close and be missing on the main menu. Give the group a band that starts at 0 and reaches far enough.
- Label: FACT
- Evidence: Shipped bytes: three civilian meshes all have bands 0 to 200, 200 to 700, 700 to 1400, 1400 to 2500, 2500 and up, and 0 to 2500. In the game: an add-on hero's face was in a band that ended at 258 and was missing on the menu; with only the group's band changed to one that ends at 8273 it was there (screen recordings, 2026-12-30).
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A group that is drawn outside the distances of its band

### F-035: Model headers are stored in two blocks, and joining them makes the model invisible
- Where: §8.1
- Finding: The header of a model (type 12, subtype 26) is stored as two CDRM blocks whose sub field is not 0. The root DTP of a character mesh is split the same way. If a tool unpacks such a resource and packs it again as one plain block, the game loads it without an error and never draws the model. Keep the number of blocks, their sizes and their type and sub values, or copy the resource as it is.
- Label: LIVE TRACE
- Evidence: Shipped bytes: all 14 model headers checked have two blocks, type byte `0x71` and then `0x41`; the root DTPs have `0x31` on the second. In the game, 2026-12-16: a stock Kate body repacked flat was invisible, and the same body left alone was drawn. Our later packages keep the blocks and are drawn.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A model header in one plain block that is drawn

### F-036: A hero has rows in seven global tables, not only in the roster
- Where: §28.3, §46
- Finding: Besides the roster `7:1133877`, a hero's rows are in outfits `7:1138808`, nameplates `7:1444401`, the item catalogue `7:1957241`, the enhancement data `7:1444609`, and two more tables, `7:1140224` and `7:1138274`. `7:1444609` has no hero id in it: its rows are found by position, so rows added in the middle move everything after them. In `7:1444401` the CRC32 of the card's name at row `+0x08` has to be different for every card. Which of the seven a new hero needs just to load is not settled; without rows of its own in the others, it has no nameplates, takedowns or items of its own.
- Label: FACT (offline)
- Evidence: Comparison of the shipped tables with a package that adds a hero. Our own add-on hero has rows in all seven and has loaded and been played since 2026-12-15.
- Build: Steam 2.8.2
- Date: 2026-12-15
- Disproved by: A shipped hero without rows in one of these tables

### F-037: Some of Ms. Marvel's animations change the size of bones
- Where: §15
- Finding: Clips made for her stretching carry scale tracks, for example `2:65799`, which makes a fist four times as large, and `2:12826` and `2:12829`, twice. Played on another hero they do the same there. Check a borrowed clip for scale tracks first.
- Label: LIVE TRACE
- Evidence: The clips' scale tracks, and a screen recording of 2026-12-30 with a giant hand on another hero. It was gone after the clip was replaced.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: One of these clips playing on another hero with hands of normal size
