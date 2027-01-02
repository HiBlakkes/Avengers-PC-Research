# Discord Rich Presence, and reading the hero, level, mission and players

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech, from MA Discord Rich Presence 1.6.1.

### F-006: Mods can share one Discord application, so every modded session shows as the same game
- Where: not covered
- Finding: The application "Marvel's Avengers", ID `1559748902226370682`, is registered and owned by KMHTech and is free for any mod to use. A plugin opens `\\.\pipe\discord-ipc-0` to `-9`, sends opcode 0 `{"v":1,"client_id":"1559748902226370682"}`, waits for `READY`, then sends opcode 1 `SET_ACTIVITY` with its process id. The ID is public. No client secret or bot token is needed, and neither belongs in a mod. Only the owner can change the name, icon or pictures. There is a picture for each of the heroes that shipped on PC, keyed by name, such as `iron_man` and `black_widow`; `marvelsavengers` is the game's own.
- Label: LIVE TRACE
- Evidence: Log of version 1.4.2, 2026-12-30: "connected to Discord (\\.\pipe\discord-ipc-0)", then "presence: Modded | In menus". Discord's public application record returns this name for the ID, and its public list returns the picture keys. The portraits come from MODMASTER's Avengers Server Browser.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: Discord refusing the handshake for this ID, or the application being renamed or removed

### F-007: The name of the loaded level is a plain string at 0x313E024
- Where: not covered
- Finding: `0x313E024` holds the current level name as a zero-terminated string, for example `av1_main_menu_wakanda`. It changes when a load starts, not when it ends. Hubs: `hc_helicarrier` is the Helicarrier, `ah_ant_hill` the Ant Hill, `sc_shield_cave` Substation Zero and `rp_royal_palace` Birnin Zana (the last three matched by name, not each visited). The main menu loads a `_cine_` level as its backdrop, so `_cine_` alone does not mean a cutscene is playing.
- Label: LIVE TRACE
- Evidence: 36 instructions in the exe refer to the address. Presence log, 2026-11-28: Helicarrier, Quinjet and Wakanda in the order they were visited. Log of 2026-12-30: `av1_cine_wdiltd_boardroom` while the game sat at the main menu.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: The string not changing when another level loads

### F-008: The player record holds the hero's roster position, which tells an add-on hero from its donor
- Where: not covered
- Finding: `me = [0x4DE1E70]` is this PC's own player record (class `NetPlayerInfo`). The byte at `[me+0x5A0]+0x30` is the hero's position in the roster table `[0x4D96E18]` (rows at `+0x08`, count byte at `+0x10`, stride `0x248`, hero id at row `+0x08`). When it is `0xFF`, the last pick is the byte at `[me+0x608]+0x10A62A`. The player object that holds the character is `[me+0x620]`; it does not have these fields. An add-on hero has its own row and id, so it is not mistaken for the hero it was built from.
- Label: LIVE TRACE
- Evidence: The constructor `0x1D742E0` sets the `NetPlayerInfo` vtable, fills `+0x5A0`, `+0x608` and `+0x620`, and stores the record in `0x4DE1E70` when it is local. The hero change `0x1DA86B0` writes both bytes. `0x1D8E370` turns a position into the hero id with this table. Plugin logs of December 2026 show `profile+0x10A62A` at 14 while the 15th hero, an add-on, was picked. Presence log, 2027-01-01: the add-on hero's own id on the Helicarrier, in the Quinjet, in the HARM Room and in a mission, never the donor's.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A hero in play whose id differs from the row at that position

### F-009: Two component fields that seem to hold the hero's name are not a reliable source
- Where: not covered
- Finding: On the player, the component with vtable `0x2A56E50` (`+0x1C0`, then `+0x10`) and the one with vtable `0x2A91F98` (`+0x330`, then `+0x60`) can show a hero key right after the character is built. Later they hold unrelated text. By their type names these are the collision and drawing components. Use F-008 instead.
- Label: LIVE TRACE
- Evidence: Type names in the exe: `CollideComponent@cdc` and `DrawableComponent@cdc`. Plugin logs, 2026-12-19: the fields read "infinity", "m_aHitboxes" and "instance129" during missions. That the memory is reused is inferred.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A mission where both fields keep the right hero key from start to finish

### F-010: The running War Zone mission, its title and its difficulty
- Where: not covered
- Finding: `W = [0x4E04D40]`, `D = [W+0xB98]`. `D+0x164` is the kind (-1 none, 1 or 2 by id), `D+0x120` the mission id as text, `D+0x110` the chosen difficulty from 0. The mission's row (stride `0xB8`) has the id at `+0x08`, the title at `+0x10` and a difficulty type at `+0x50`. The type is looked up in the table at `[0x4E04D08]+0x190` (count `+0x198`, stride `0x80`): byte `+0x32` means no choice, byte `+0x33` picks the names Easy, Normal, Hard, Brutal, otherwise Challenge I to IV. A finished mission can stay in `D` back on the Helicarrier, so check the level too.
- Label: LIVE TRACE
- Evidence: Exe code: `0x2111140` builds the mission from `D`, `0x21121E0` finds the row, `0x20CA380` copies id and title, `0x20F7140` picks the difficulty name. One live check, 2026-12-03: `D+0x110` was 1 while the game's launch screen said "Challenge II". Presence log, 2027-01-01: title "...And We're Back!" and Challenge II, read during that mission. Only the value for Challenge II has been compared with the game's screen; value 4 exists and its label was not checked.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A mission whose launch screen shows another title or difficulty than these fields

### F-011: The player records count people, not AI teammates
- Where: not covered
- Finding: `[0x4DE1E88]` holds the player records: count at `+0x168`, pointers at `+0x170`, and each record's network owner at `+0xB0`. AI companions are kept in a list of their own. Counting different owners gives the number of people in the session.
- Label: FACT (offline)
- Evidence: Exe code: `0x1D90D40` returns the count, `0x1370370` the owner. The companion request at `0x1DA8A40` checks a companion against the heroes of these records, which would make no sense if companions were in them.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A solo session with AI teammates that has more than one owner in the records
