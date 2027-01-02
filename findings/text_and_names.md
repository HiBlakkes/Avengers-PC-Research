# Reading the game's text, and a hero's name

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. The runtime side of §13 and §23.

### F-026: Loaded text sits in one hash table, keyed by the text's number
- Where: §23
- Finding: `[0x3115A28]` points to the slots, `0x3115A38` holds how many texts are loaded and `0x3115A40` how many slots there are, both 8 bytes. The slot is number modulo slots. A node has the next node at `+0x00`, the text number at `+0x08`, the text at `+0x10` and a state at `+0x20`, 1 once it is loaded. The text starts with a byte for the number of languages; at `+8 + language * 8` is a pointer to a 4-byte length followed by the letters. Length 0 means the letters can be read as they are. Any other length means they are still scrambled with the cipher of §13. The language in use is at `0x3138A60`; if that is -1, take `0x45D9ED8`. To read from a plugin, copy the letters and unscramble the copy. The game's own getter `0x173B5B0` unscrambles in place, so do not call it from another thread.
- Label: LIVE TRACE
- Evidence: Exe code: `0x173B5B0`, `0x173C950`, `0x15AFA80` and `0x173C880`. Our reader and the game's own code, run side by side on a copy, gave the same result for 64 names. In the running game it is the source of the names in F-027.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A text shown on screen whose number is missing from this table while it is shown

### F-027: A hero's displayed name can be read for any roster row, add-on heroes included
- Where: §28.1
- Finding: The u16 at `+0x18` of a roster row is a text number for F-026. Find the row by hero id in `[0x4D96E18]`, then read that text. A plugin can then show an add-on hero by the name its maker gave it, in the player's language, without keeping a list of ids. A skin that replaces a hero has no row, so it reads as that hero.
- Label: LIVE TRACE
- Evidence: Plugin logs and menus, 2027-01-01: three add-on heroes in rows of their own were listed by their own names 16 seconds after launch.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A hero select screen that shows a different name from the text at `+0x18`
