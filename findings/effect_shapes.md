# Effect shapes and weapon points

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. Fills in two unnamed modules of §24.2 and the record behind §40.2.

### F-020: The module at emitter slot +0x30 is the spawn box
- Where: §24.2
- Finding: In this 120-byte module, three floats at `+0x10` are half the box's size and three floats at `+0x40` are its centre, both x, y, z relative to the marker the emitter is attached to.
- Label: FACT (offline)
- Evidence: Kate's sword effects, `7:3106148`: the blade flames, emitters 20 and 21, have half sizes 5, 8, 50 and centre 0, 5, 50. Emitters of `7:2652001` on the same sword carry fitting values there, such as 5, 5, 20 and 50, 0, 0. That the unit is a centimetre is inferred from the sword's 114-unit model.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: Changing these six floats and seeing no change in where the particles appear

### F-021: The module at emitter slot +0x70 holds a trail's width at +0x24
- Where: §24.2
- Finding: For ribbon emitters, such as weapon swing trails, the float at `+0x24` of this 56-byte module is the width across the ribbon.
- Label: FACT (offline)
- Evidence: Kate's four blade ribbons have 120 or 125 there, for a 114-unit sword. The ribbons in `7:2652001` that are attached to the same marker have 45, 60, 85, 100, 120 or 125, except one with 1. A build with these scaled down has been seen in game, but not measured.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: Changing the float and seeing the same trail width

### F-022: A weapon's markers are 0x70-byte records with their place at +0x30
- Where: §40.2
- Finding: Layout: three rotation rows at `+0x00`, position (x, y, z) at `+0x30`, own id at `+0x44`, pointer to the kind at `+0x60`. If the kind has `0x80100` at `+0x08`, it is a marker, and its number is at `+0x38` of the block its `+0x10` points to. Other kinds in the same array are hit boxes. Kate's sword, `7:3106335`, has markers 318, 319, 320 and 321 at 8.7, 35.1, 60.7 and 86.4 along the blade, and 331 at the tip, 117.1. Marker 317, used by the trails, is at 65. The kind pointer closes the record; it does not start the next one.
- Label: FACT (offline)
- Evidence: Shipped bytes of `7:3106335`. Reading the pointer as the start of the next record gives an uneven order; read this way, the four flame markers are evenly spaced. In a test build that used the wrong reading, the flames of 320 and 321 stayed out where the sword's blade had been, as this layout predicts.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: Moving marker 320 or 321 and seeing the flame stay in place
