# Takedowns

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. The compendium has no takedown section.

### F-015: A hero's takedowns are a fixed list of 20 in the profile's hero record
- Where: not covered
- Finding: Hero records are `0x27EB0` bytes with the hero id at `+0x08`. The takedown list starts at `+0x27AC8`: 20 entries of `{u32 item id, u32 flags}`, then a u16 count at `+0x27B68`. Flag bit 0 is unlocked, `0x100` is selected. Old entries stay when an item leaves the hero's catalogue, so a full list blocks new ones even though the menu lets you tick them. Find the record by its hero id; its place in the save moves.
- Label: LIVE TRACE
- Evidence: Memory dumps of hero records from the running game, checked against decoded saves, December 2026: Kate 14 entries, Jane 19, one add-on hero stuck at 20. After its old entries were removed, 20 new ones were stored, all selected, and were still there after a restart.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A hero record that stores a 21st takedown

### F-016: Each takedown belongs to one hero, so a shared item id takes it away from the first owner
- Where: not covered
- Finding: Takedowns are 504-byte rows in the item catalogue DTP `7:1957241`: item id at `+0x10` and owning hero id at `+0x190` (`0x8330E679` means shared by everyone). Copying a row for a new hero and keeping the item id moves the takedown to the new hero. Give every copied row its own unused item id.
- Label: PLAYER CONFIRMED
- Evidence: With Kate's 14 rows copied under the same item ids, the user reported: "hmm, kate no longer has any of her own?" With new item ids, both heroes kept theirs.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: Two heroes both listing a takedown that has one item id
