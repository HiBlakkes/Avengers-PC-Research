# The main menu lineup: who stands there and where

Entry format and labels: [CLAUDE.md](../CLAUDE.md). By KMHTech. Offsets are into the DTP's data, after its relocation table. Our install also has other hero mods; see F-031 for what that leaves open.

### F-031: The heroes on the main menu stand in one table, and each place can be moved
- Where: not covered
- Finding: The lineup is DTP `7:3884268` in `pcx64-w\av1_main_menu_characters_wakanda_sony.drm` (file hash `8fbcb551384a016e`). The hero group at `36248` has the count at `+4` (12) and a pointer at `+8` to the places at `40320`. A place is `0x70` bytes: a 4x4 matrix at `+0x00` with the position x, y, z at `+0x30`, two hashes at `+0x58` and `+0x5C`, and a pointer at `+0x60` to the hero's record. The places are sorted by the second hash. A record is `0x140` bytes with the puppet object id as a c5 reference at `+0x40`. x runs to the right on screen, y away from the camera, z up. Places (x, y, z, puppet): Hawkeye -213.3, 15.9, -21, 19782; Winter Soldier -166.5, -49.8, -21, 21943; Black Widow -137.6, -18.6, -19, 12190; Captain America -101, 31.4, -17, 12260; Black Panther -37.1, -69.2, -21, 20992; Hulk -20.3, 192, -22, 12254; Ms. Marvel 18.4, -43.6, -20, 12153; Thor 90.7, 1.5, -19, 12261; Mighty Thor 126.8, 44.9, 42, 21826; Kate 151, -52.8, -21, 18094; Iron Man 221.5, 32.1, -21, 12246. The twelfth is the hero who is not in the PC roster. Other kits with six places each ship too (`av1_main_menu_characters` and its variants), with one small DRM per place. Which kit an install without mods shows was not checked.
- Label: FACT
- Evidence: Shipped bytes, read again on 2027-01-01. In the game, moving Black Widow's x by -30 moved her next to Hawkeye, and changing Ms. Marvel's puppet id put an add-on hero in her place (screenshot, 2026-12-19). Editing the six-place Wakanda kit changed nothing on our screen.
- Build: Steam 2.8.2
- Date: 2027-01-01
- Disproved by: A menu on which these places are changed and nobody moves

### F-032: The main menu takes more than twelve heroes
- Where: not covered
- Finding: Append a longer place array and one new record for each added hero, then point `36248 + 8` at it and raise the count in both spots, `36252` and `36220`. Keep the array sorted by the second hash and give every added place hashes of its own. The c5 value at `+0x44` of a place can be copied from another place. A roster preview puppet works as the puppet id, so an add-on hero does not need a special main menu puppet. The scale in the matrix works too. Each copy of a puppet plays its own idle animations.
- Label: LIVE TRACE
- Evidence: Our menu package has been run with 14, 23 and 27 heroes, at about 120 frames a second in the last two (screen recordings, 2026-12-30). Nobody has looked for the upper limit.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A lineup built this way that loads with only the first twelve

### F-033: Move the lineup, not the menu camera
- Where: not covered
- Finding: The camera's place is in DTP `7:3846386` of `av1_main_menu_wakanda.drm`, position at `38704 + 0x30`. Moved 340 units back to fit more heroes, it gave black bars on the left and right; probably it stood outside the room and the game drew only what the opening shows. Moving the heroes 180 units back, and the lineup's 35 lights with them, gave the full picture. The lights are the group at `36264` in F-031's DTP: same place layout, array at `36400`, count also at `36228`. Two lights we added behind the lineup had no visible effect.
- Label: LIVE TRACE
- Evidence: Two screen recordings of 2026-12-30, before and after. The cause of the bars is inferred.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: The camera moved back by the same amount without black bars
