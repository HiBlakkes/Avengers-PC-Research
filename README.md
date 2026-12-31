# Marvel's Avengers PC Research

Complete, self-contained technical reference for *Marvel's Avengers* PC data: archive encryption, file types, byte layouts, character structure, state graphs, moves, verified engine rules, and open questions.

**Read the compendium:** https://hiblakkes.github.io/Avengers-PC-Research/

**Browse the swatch gallery:** https://hiblakkes.github.io/Avengers-PC-Research/swatches/

## Contents

- `index.html` — the published site (single page, built from the Markdown below).
- `AVENGERS_COMPLETE_RESEARCH.md` — the same compendium as Markdown (53 chapters in five parts).
- `swatches/` — gallery of 868 shared suit textures ("swatches") with preview renders, ids and tiling; how to use them is in chapter 19. `scripts/build_swatches.py` rebuilds its page from `swatches.json`.
- `scripts/build_site.py` — rebuilds `index.html` from the Markdown:

```bash
python3 scripts/build_site.py
```

## Topics

- Archive stack: `.nfo` descriptors, TIGER archives (TAFS v8), the TIGER sector cipher, CDRM blocks, DRM v22 manifests, relocation tables, DTP data tables, LocalString and save ciphers.
- File types: animation clips (route 0 & 1 channels), textures (DXGI mapping & PCD UI header), sound (FSB5 & SoundPlex), shaders, materials, models and DNADB, zones, AnimLib, localized strings, event lists, FX, cameras, UI.
- Characters: roster (`7:1133877`), hubs and components, statecontrol, state graphs (`7:106`), MeleeMove tables (`7:109`), timeline events, DamageInfo (`7:80`), skeletons, projectiles, heroics, skill trees (`7:1140227`), outfits, saves.
- Custom characters & ports: 25 verified engine/data rules, live-test findings, and Spider-Man PS4→PC research findings.
- Reference: executable address index, constants, per-hero data, open questions, retired claims, glossary.

## Related

- **VISION** — asset browser, extractor, and modding toolkit for the PC game: https://github.com/HiBlakkes/VISION

Not affiliated with Crystal Dynamics or Marvel.
