# DIY E-Reader

A 5.76" black-and-white e-ink reader built from parts (Good Display GDEH0576T81 panel, Seeed XIAO
ESP32S3 Plus, three buttons) in a 3D-printed PETG case, with books, a daily news brief and a
dashboard synced from the home NAS.

| Folder | What | Status |
| --- | --- | --- |
| `shelf/` | NAS service: upload page, conversion, library API, news brief, dashboard feed | Built and tested, waiting to deploy on the NAS |
| `news-brief/` | Format of the daily brief a scheduled Claude task writes to the `news` branch | Task paused, no briefs yet |
| `firmware/` | Reader firmware (PlatformIO, Arduino-ESP32) | Phase 4, after the parts arrive |
| `cad/` | Fusion case design and print settings | Phase 3, after the parts are measured |

The full plan (decisions, parts list, drawings, build order) is in [docs/build-plan.md](docs/build-plan.md).
