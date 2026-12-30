# Marvel's Avengers PC Research

Complete reference for Marvel's Avengers PC data: archive encryption, file types, byte layouts, character structure, state graphs, moves, and modding recipes.

**Read the compendium:** https://hiblakkes.github.io/Avengers-PC-Research/

## Contents

- `index.html` — the published site (single page, built from the Markdown below).
- `AVENGERS_COMPLETE_RESEARCH.md` — the same compendium as Markdown, one chapter per section (62 chapters in six parts).
- `scripts/build_site.py` — rebuilds `index.html` from the Markdown:

```bash
python3 scripts/build_site.py
```

## Topics

- Archive stack: `.nfo` descriptors, TIGER archives (TAFS v8), the TIGER sector cipher, CDRM blocks, DRM v22 manifests, relocation tables, DTP data tables.
- File types: animation clips, textures, sound, shaders, materials, models and DNADB, zones, AnimLib, localized strings, event lists, FX, cameras, UI.
- Characters: roster (`7:1133877`), hubs and components, statecontrol, state graphs (`7:106`), MeleeMove tables (`7:109`), timeline events, DamageInfo (`7:80`), skeletons, projectiles, heroics, skills, outfits, saves.
- Custom characters: rules, the Wasp case study, the Spider-Man PS4→PC port, and how the HERO ROSTER screen picks heroes.
- Reference: executable address index, constants, per-hero data, open questions, retired claims, glossary.

## Related

- **VISION** — asset browser, extractor, and modding toolkit for the PC game: https://github.com/HiBlakkes/VISION

Not affiliated with Crystal Dynamics or Marvel.
