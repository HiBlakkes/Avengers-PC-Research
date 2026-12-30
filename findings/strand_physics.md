# Strand physics (hair-type parts)

Entry format and labels: [CLAUDE.md](../CLAUDE.md).

### F-004: A new part skinned to a relocated strand run of the hero's own hair object swings on that hero
- Where: not covered
- Finding: A private copy of Hulk's One Million BC hair object (`dbi_hulk_onemillbc_hair` 21895 and its `charactermesh__` DRM) can carry another mesh as a dangling part. One eight-point run (output slots 671-678) was moved to the new anchor, with segment lengths kept and the mesh skinned to the head bone and that run.
- Label: PLAYER CONFIRMED
- Evidence: User, on the installed tongue v4: "the tongue swings naturally". One part, one hero, one run tested.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: The motion turning out to come from another installed mod

### F-005: Strand point positions are stored twice, in the subtype 119 DTP and in the skeleton DTP
- Where: not covered
- Finding: In `dbi_hulk_onemillbc_hair`, skeleton DTP 3905396 declares 580 base bones but holds records up to 712; records 583-712 are the strand points of physics DTP 3905399. To move a run, change the point offsets in 3905399 and also the local and bind translations of the same records in 3905396.
- Label: FACT (offline)
- Evidence: Shipped bytes: for records 671-678 the bind position equals the head position plus the 3905399 offset within 0.001 cm. In a test build that moved only 3905399, those records stayed 43-87 cm away and the user saw the mesh stretch into zigzags; a later build with both moved (and softer coefficients) swings naturally. That the mismatch caused the zigzags is inferred.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A build with only the 3905399 offsets moved that does not stretch
