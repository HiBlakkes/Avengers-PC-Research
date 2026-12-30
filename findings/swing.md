# Swinging and the grapple rope

Entry format and labels: [CLAUDE.md](../CLAUDE.md). `rope` = physics component data + `0x3610`. Addresses are RVAs unless they start with `0x14`.

### F-001: Swing activity 0x5d fills the swing pivot every update, and parameter 0x1bb decides from where
- Where: not covered
- Finding: The update function of activity 0x5d, `0x142022540`, sets the pivot object `rope+8`. If the entry chosen by state parameter 0x1bb (0x34-byte entries at hero data `+0xd40`) has mode 1 and `rope+0x200` (the open-air anchor) is not 0, it copies `rope+0x200` to `rope+8`. Otherwise it takes the result of `0x141a58080` (the hero's current grapple target; 0 when there is none). `0x142022ac0`, same activity, clears `rope+8`. The pendulum reads its pivot from `rope+8` through `0x141aa34f0` and gets zero when it is empty.
- Label: FACT (offline)
- Evidence: Disassembly of those functions; the copy is at `0x1420225dc`. Static activity row 0x5d at RVA `0x3155670` holds `0x142022ac0` at `+0x18` and `0x142022540` at `+0x20`; the `+0x20` column is the per-update one for activity 0x61. The anchor commit `0x141a9d270` writes `rope+0x200` and not `rope+8`.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: Another function that sets `rope+8` during Spider-Man's open-air swing

### F-002: Winter Soldier's forced open-air swing has an anchor but no pivot
- Where: not covered
- Finding: With the anchor builder `0x142022b40` run for Winter Soldier, `rope+0x200` is set but `rope+8` stays 0. His own parameter 0x1bb entry is mode 0; Spider-Man's (port mod) is mode 1.
- Label: LIVE TRACE
- Evidence: GrappleGoop v13 probe log, 2026-12-27, first swing (after the 0x61 entry and at update 1); parameter lines in the v4 and v10-v13 logs. The plugin changed the parameter only during the builder call.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A log of the same setup with `rope+8` set

### F-003: Keeping parameter 0x1bb on a mode 1 entry for the whole swing should give Winter Soldier a real pivot
- Where: not covered
- Finding: Follows from F-001 and F-002. Built as GrappleGoop v15 (lends the mode 1 entry to every call of `0x142022540` until the release); not tested in game. The pendulum may need more than the pivot.
- Label: HYPOTHESIS
- Evidence: Reading of `0x142022540` only
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: A run with the parameter held where `rope+8` stays 0, or is set and he still does not swing
