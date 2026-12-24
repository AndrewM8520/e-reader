# DIY E-Reader

[![CI](https://github.com/AndrewM8520/e-reader/actions/workflows/ci.yml/badge.svg)](https://github.com/AndrewM8520/e-reader/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

A 5.76" e-ink reader I'm building from parts (an ESP32-S3 board, three buttons, a weighted
3D-printed case) that gets its books, a daily news brief and a dashboard from a service on my NAS.

![Concept views of the case: 114 x 143 x 13.6 mm, page buttons on the right edge, menu button on top, USB-C on the bottom](docs/images/case-concept.png)

<!-- TODO: photos of the assembly and the finished reader once the parts arrive -->

## Why

I started reading on my phone before bed to get off it, but I kept getting distracted and the
screen's light kept me awake anyway. I wanted something with no backlight that I'd enjoy picking
up, without spending Kindle money or buying into Amazon's ecosystem. Then I saw
[Karen X. Cheng's printer](https://www.tiktok.com/@karenxcheng/video/7686174627483143438) by her
bed that prints a morning newspaper of her own updates, and wanted the same thing on e-ink without
the paper. On top of that I wanted an embedded project where my own hardware and software have to
work together.

## How it works

The reader does as little as possible. Shelf, a Python service in Docker on my TrueNAS box, turns
books into small, simplified EPUBs, keeps the library and reading progress, and assembles the news
book and the dashboard. The reader will wake, download what it needs over Wi-Fi and go back to sleep.

```mermaid
flowchart LR
    phone["Phone<br/>upload page"] -->|books, links| shelf
    task["Scheduled Claude task"] -->|daily brief JSON| gh["GitHub<br/>news branch"]
    gh -->|pulled every 30 min| shelf
    feeds["Open-Meteo, iCal,<br/>ESPN, TrueNAS API"] --> shelf
    shelf["Shelf on the NAS<br/>FastAPI, Calibre, SQLite"] -->|EPUBs, news, dashboard| reader["E-reader<br/>XIAO ESP32-S3"]
```

The news task only writes to GitHub and Shelf only reads from it, so nothing on my home network is
open to the internet.

| Folder | What | Status |
| --- | --- | --- |
| [`shelf/`](shelf/) | NAS service: upload page, conversion, library API, news, dashboard feed | Built and tested, not deployed yet |
| [`cad/`](cad/) | Fusion script that builds the case, and its STLs | Second version, not printed yet |
| [`news-brief/`](news-brief/) | Format of the daily brief the scheduled task writes | Task paused until Shelf is running |
| [`docs/`](docs/) | The [build plan](docs/build-plan.md): decisions, parts, wiring, build order | |
| `firmware/` | Reader firmware (PlatformIO, Arduino-ESP32) | Not started, waiting on parts |

## Hardware

| Part | Notes |
| --- | --- |
| Good Display GDEH0576T81 | 5.76", 920 x 680, black and white, SPI, about 200 PPI |
| DESPI-C02 adapter | Connects the panel's ribbon to the XIAO |
| Seeed XIAO ESP32S3 Plus | 8 MB PSRAM, 16 MB flash, LiPo charger on board |
| 1200 mAh LiPo, microSD breakout | Battery and book storage |
| 3 tactile switches | Under separate printed caps that the back plate holds in |
| 3 steel mending plates | Weight, in a pocket in the back plate |
| PETG case, 114 x 143 x 13.6 mm | Three main printed parts and three button caps, M2 screws into heat-set inserts |

The parts came to about AUD 160, plus AUD 25 postage and the hardware-store parts. The full list, wiring
table and assembly steps are in the [build plan](docs/build-plan.md), and the case layout is in
[cad/README.md](cad/README.md). The panel, adapter and capacitor choices follow Muon Sortes'
[$40 Wi-Fi e-reader build](https://muonsortes.com/build-a-wifi-ereader).

## Getting started

Shelf is the part that runs today. It needs Python 3.13 (the Docker image's version).

```sh
git clone https://github.com/AndrewM8520/e-reader.git
cd e-reader/shelf
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
SHELF_DATA_DIR=data uvicorn app.main:create_app --factory --port 8420
```

Open http://localhost:8420 and upload an EPUB or paste a link to an article. Other formats (MOBI,
AZW3, PDF, DOCX) need Calibre's `ebook-convert` on the PATH, which the Docker image includes. In
PowerShell, run `$env:SHELF_DATA_DIR = "data"` first and then the last command without the prefix.

Deploying on TrueNAS and every setting are covered in [shelf/README.md](shelf/README.md). To change
the case, run `cad/build_case.py` in Fusion (Utilities > Scripts and Add-Ins), or print the STLs in
[`cad/stl/`](cad/stl/).

## Design decisions

**Books are converted on the NAS, not on the reader.** The alternative was parsing EPUBs on the
reader itself. The ESP32-S3 has enough memory for one clean book but not for messy publisher EPUBs
or PDFs, so Shelf strips out CSS, fonts and scripts, cuts chapters down to a short list of basic
tags and dithers every image to 1-bit at the screen's size. The firmware then only has to handle a
small, predictable subset of HTML. The cost is that new books need the NAS running.

**A bigger page instead of touch.** I first planned a cheap reader with a touchscreen (a LilyGo
4.7" board), then found that touch and a frontlight at this size cost far more than I expected.
Dropping both let me use the 5.76" panel: about 1.7 times the page area, with three buttons
doing everything. Having no light suits the reason I'm building it, since I read with a lamp.

**Steel in the back.** Kindles I've held feel light and fragile. Three zinc-plated steel mending
plates from a hardware store sit in a pocket in the back plate, taped over so they can't short
anything, and bring the reader to an estimated 255 g. A fourth would have sat under the battery and
left it no room to swell, so it stays out. The steel stops 15 mm short of the Wi-Fi antenna.

## Results

Nothing is assembled yet, so the numbers so far come from Shelf and the CAD model:

- Project Gutenberg's illustrated *Pride and Prejudice*: 24.9 MB in, 8.0 MB out, 164 images
  converted.
- 122 tests for Shelf, run by CI on every push along with a secret scan of the full history.
- The case: about 99 g of PETG. Slicing the first version layer by layer showed its flex buttons
  starting in mid-air, so the second has separate caps and prints without supports. Every part was
  also moved along its assembly path in software to check that it goes in.

## Limitations and next steps

- I'm waiting for the last parts to arrive. Some sizes in the model come from datasheets, photos or
  rough measurements, so I'll check them and print test pieces before the full case.
- The firmware isn't started. I'll write it from scratch, panel driver included, with
  [AllanBinder/ereader](https://github.com/AllanBinder/ereader) (Apache-2.0) as a reference for
  this panel.
- Shelf isn't deployed on the NAS yet, and the news task stays paused until it is.
- The panel has no greys, so covers and pictures are dithered. The XIAO charges at 100 mA, which
  means overnight charging.

## How I built it

Claude (Anthropic's AI assistant, through Claude Code) wrote most of the code. The early commits
carry a Co-Authored-By line for it; the cleanup commits that got the repo ready to publish don't,
but Claude wrote those too. I researched what already existed, did the brainstorming and made the
decisions, tested everything, and edited the case in Fusion myself. The
[build plan](docs/build-plan.md) is the Claude Doc we worked from. The soldering and assembly will
be mine, and the daily news brief is written by a scheduled Claude task.

## Licence

MIT. See [LICENSE](LICENSE).
