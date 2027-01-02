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

### F-024: Kate's strand points are also stored twice, but a mismatch did not stretch them
- Where: F-005
- Finding: The storage in F-005 holds for a second hero: Kate's long hair keeps its 414 strand points in physics DTP `7:3725019` and again in skeleton DTP `7:3725016`, and they match exactly. An add-on ponytail moved only the physics copy, by 3 to 20 cm, and swung without zigzags. So a mismatch of that size may be harmless, and the stretching in F-005 may need a larger one or other coefficients.
- Label: HYPOTHESIS
- Evidence: Shipped bytes for the match. For the ponytail, one hero and one clip of 2026-12-30: about 37 cm long by eye, against 38 cm in the file.
- Build: Steam 2.8.2
- Date: 2026-12-31
- Disproved by: The same ponytail stretching in a longer test
