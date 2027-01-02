# Voice lines and volume

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. Two gaps in the sound chapters.

### F-012: Spoken lines are streams that the game opens by name
- Where: §17.2, §44.2
- Finding: `0x1633100` starts a streamed sound. For voice it is called from `0x162BF8E` with the line's name as text, for example `vo\systemic\vocalizations\v110_voc_player_vocalizations\v110_voc_310_breath_medium\v110_voc_310_030_kate`. The file is `pcx64-w\audio\streams\` + name + `.mul`. The speaker is the last part of the name. A plugin at that call can log every line spoken, or answer with another name. No type 6 id is involved in this step. What picks the name before this call is not known.
- Label: LIVE TRACE
- Evidence: The call at `0x162BF8E` was read in the exe with the SHA-256 in CLAUDE.md. Plugin log, 2026-12-31: agents' chatter and Kate's breaths listed by name as they were asked for. Two breaths ending `_kate` were answered with shipped files of the same number that end in another speaker's name, and both opened.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A spoken line that is heard but never passes `0x162BF8E`

### F-013: A name with no file fails to open, and that has to be handled line by line
- Where: not covered
- Finding: Not every number exists for every speaker. `v110_voc_400_020_kate` exists, for example, but the same number is missing for at least one other speaker. Check that the file exists before answering with another name. Playing brand new `.mul` files from a mod package through this route is still OPEN; we have not heard one in game yet.
- Label: LIVE TRACE
- Evidence: Plugin log, 2026-12-31, three sessions: the first jump sound asked for under another speaker's name was not opened.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: The same name opening on an unmodified install

### F-014: Four volume buses sit next to each other at 0x367E3E0
- Where: §17
- Finding: Each address holds a pointer to a bus; the float at its start is the volume, 0 to 1. `0x367E3E0` is Master, `0x367E3E8` Music and `0x367E3F8` Voice. `0x367E3F0` is Sound effects by elimination. The setters take 0 to 128 and multiply by 1/128: `0x1648B80`, `0x1648BD0`, `0x1648C70`, `0x1648C20`, in that order.
- Label: FACT (offline)
- Evidence: Exe code: each setter reads its own bus address, and the engine setup at `0x1647E70` fills them. A plugin has read and lowered `0x367E3E8` during play; its log of 2026-12-31 shows 1.000 at startup.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A volume slider in the settings menu changing a different bus from the one listed
