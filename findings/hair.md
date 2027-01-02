# Hair: a missing table and strand positions

Entry format and labels: [CLAUDE.md](../CLAUDE.md). Addresses are RVAs. By KMHTech. 

### F-023: Hair materials need a type 7 table that a material copy can leave behind
- Where: §19
- Finding: Kate's hair material `10:3745458` names DTP `7:3756866`, 27 floats of hair shading, among them the highlight and see-through colours. If a mod package brings the material, shaders and textures but not this table, the hair flips between black and pink. Check that every resource a copied material names is in the same DRM.
- Label: FACT (offline)
- Evidence: Name check of the packages: shipped hair DRMs have 0 missing names; the flickering build had exactly 1, this table. The next build only added the table and drew each hair card once, and the flicker is not in the screenshots of 2026-12-30.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: A build with the table present that still flips between black and pink

### F-024: Kate's strand points are stored twice as well, and moving one copy alone bends the tips
- Where: F-005
- Finding: F-005 holds for a second hero. Kate's long hair keeps its 414 strand points in physics DTP `7:3725019` and again in skeleton DTP `7:3725016`, and they match exactly. Braids on an add-on hero with only the physics copy moved had their tips kicked about 17 units to one side. With the skeleton records moved too, they hang straight. A ponytail with a mismatch of 3 to 20 units did not zigzag, but it came out longer than designed. So move both copies, also when the change is small.
- Label: LIVE TRACE
- Evidence: Shipped bytes for the match. Screenshots of 2026-12-30: the kick was where a calculation from the old skeleton points puts it, and it was gone with both copies moved, seen from the front. One hero.
- Build: Steam 2.8.2
- Date: 2026-12-30
- Disproved by: Braids with only the physics copy moved that hang straight
