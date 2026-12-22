# Shelf

The NAS side of the e-reader. It gives you a web page to add books from your phone, converts them
into a small, clean EPUB the ESP32 can handle, keeps the library and your reading progress, and
builds the dashboard data (clock, weather, calendar, NAS status) and the daily news brief.

```
phone ──upload──> Shelf (Docker on TrueNAS) ──books / news / dashboard──> e-reader
GitHub news branch ──briefs──┘
ESPN ──Villa result + table──┘
                   │  Calibre converts MOBI, AZW3, PDF, DOCX, TXT...
                   │  simplifier strips CSS/fonts, dithers images to 1-bit 680x920
                   └─ SQLite library + progress
```

## What it does with a book

1. Anything that isn't EPUB goes through Calibre's `ebook-convert` (DRM-free only).
2. A pasted link is fetched, the article text pulled out, and packaged as an EPUB.
3. Every EPUB is simplified: CSS, fonts and scripts removed; chapters cut down to `p`, `h1`–`h6`,
   `em/i`, `strong/b`, lists, `blockquote`, `img`, `br`, `hr`; images dithered to 1-bit PNGs that fit
   the 680x920 portrait screen (or greyscale JPEGs with `SHELF_IMAGE_MODE=gray`); cover thumbnails saved.
   Links inside the text go; the table of contents keeps its links to each chapter.

Tested on Project Gutenberg's illustrated *Pride and Prejudice*: 24.9 MB in, 8.0 MB out, 164 images.

## News brief

A scheduled Claude task writes `briefs/YYYY-MM-DD.json` to the `news` branch of this repo each
morning, in the format described in [`news-brief/FORMAT.md`](../news-brief/FORMAT.md). Shelf pulls new
briefs every 30 minutes with a read-only GitHub token and serves them to the reader as a book with
the id `news`, always first in the library:

- If you read the brief yesterday or today, it's just the latest brief, grouped by topic.
- If you've been away, it opens with **Since you last read**: only the importance 4–5 stories from
  the briefs you missed (a story that ran several days appears once, newest write-up), capped at 12,
  then the latest brief.
- Opening it on the reader counts as reading it. `GET /news` shows the same brief in a browser
  without marking it read.

Nothing on your home network is exposed: the cloud task only writes to GitHub, and Shelf only reads
from it.

## Football (Aston Villa)

Shelf fetches the team's last competitive result (score, opponent, competition and round, home or
away, scorers) and league position from ESPN's public JSON, no key needed. It checks once an hour,
plus about 2 and 2.5 hours after each kick-off so the score appears soon after full time. Friendlies
are skipped. The result shows on the dashboard (`football` in `GET /api/dashboard`), at the top of
the News book, and on the web page. The morning brief only covers club news (signings, manager,
injuries); scores always come from here.

Set `SHELF_FOOTBALL_TEAM_ID` to another ESPN team id to follow a different club, or to empty to
turn it off.

## Setting it up on TrueNAS

You need to be on the home network. Takes about 20 minutes.

**1. Make a dataset.** Datasets → select your apps pool → Add Dataset → name `shelf` under `apps`,
Dataset Preset **Apps**. Inside it create two folders, `data` and `src` (from the shell:
`sudo mkdir -p /mnt/POOL/apps/shelf/{data,src}` then
`sudo chown -R 568:568 /mnt/POOL/apps/shelf/data`). 568 is the TrueNAS apps user the container runs as.

**2. Get the code onto the NAS.** Either push this repo to GitHub and
`git clone <your repo> /mnt/POOL/apps/shelf/src` from the TrueNAS shell, or copy the `shelf`
folder over an SMB share into `src`.

**3. Build the image** (System → Shell):

```sh
sudo docker build -t shelf:latest /mnt/POOL/apps/shelf/src/shelf
```

The first build downloads Calibre and takes a few minutes. The image is about 1 GB.

**4. Install the app.** Apps → Discover Apps → three-dot menu → **Install via YAML**. Name it
`shelf` and paste in `compose.yaml`, with `POOL` and the CHANGE values filled in.

Make the device token with `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`. The
reader firmware will need the same string.

**5. Open it on your phone:** `http://<nas-ip>:8420`. In Safari, Share → Add to Home Screen makes it
feel like an app.

### Optional: calendar and NAS status on the dashboard

- **Calendar:** Google Calendar on a computer → Settings → click your calendar → *Integrate calendar*
  → copy **Secret address in iCal format** into `SHELF_ICAL_URL`. Keep it private, anyone with the
  link can read your calendar.
- **NAS status:** Credentials → Users → **Add**. Username e.g. `shelf-api`, tick **TrueNAS Access**
  and pick **Readonly Admin**, no sudo, Save. Then select that user's row → **View API Keys** →
  **Add API Key**, and copy the key straight away (it's only shown once). Put the NAS's LAN IP in
  `SHELF_TRUENAS_HOST` and the key in `SHELF_TRUENAS_API_KEY`. If the NAS section comes back empty,
  `GET /api/dashboard` lists the reason under `errors`; some people report read-only keys
  needing extra roles, so try the key on your own admin user to rule that out.
  Shelf talks to TrueNAS's WebSocket API (`wss://<host>/api/current`); the old REST API is being
  removed in TrueNAS 26. TrueNAS's self-signed certificate is accepted by default
  (`SHELF_TRUENAS_VERIFY_TLS=false`).

- **News brief:** on GitHub go to Settings → Developer settings → Personal access tokens →
  **Fine-grained tokens** → Generate new token. Name it `shelf-news`, pick an expiry, set
  Repository access to **Only select repositories → e-reader**, and under Permissions give
  **Contents: Read-only** and nothing else. Put `AndrewM8520/e-reader` in `SHELF_NEWS_REPO` and the
  token in `SHELF_GITHUB_TOKEN`. The News card on the page shows the last check and any error.

Then edit the app and save, so it restarts with the new settings.

### Updating

```sh
cd /mnt/POOL/apps/shelf/src && sudo git pull
sudo docker build -t shelf:latest /mnt/POOL/apps/shelf/src/shelf
```

Then Apps → shelf → Stop, then Start.

## API for the reader

All `/api/*` calls need `Authorization: Bearer <SHELF_DEVICE_TOKEN>`.

| Call | Returns |
| --- | --- |
| `GET /api/library` | `{books: [{id, title, author, size, sha256, updated_at, has_cover, progress}]}`; the news book comes first with `id: "news"`, `kind: "news"`, `catchup_stories` |
| `GET /api/books/{id}.epub` | the simplified EPUB (`news.epub` for the brief) |
| `GET /api/books/{id}/cover.png` | 120x180 1-bit dithered cover |
| `POST /api/progress` | body `{book_id, percent, position}`; `position` is any string the reader wants back. For `news`, marks the brief as read |
| `GET /api/dashboard` | `{time, weather, calendar, nas, football, errors}`. `calendar` and `nas` are missing when not set up, `football` is null when off. Weather etc. cached 5 min; `time` always fresh |
| `GET /api/firmware` | `{version, size, sha256, url}` if `data/firmware/firmware.bin` + `version.txt` exist |

Example dashboard response:

```json
{
  "time": {"epoch": 1793268480, "utc_offset_min": 660, "clock": "9:08", "date": "Thursday 29 October"},
  "weather": {"now_c": 18, "text": "clear", "max_c": 22, "min_c": 11, "rain_chance": 2},
  "calendar": {"today": [{"time": "10:00", "title": "Lecture"}]},
  "nas": {"pools": [{"name": "tank", "healthy": true, "status": "ONLINE", "used_pct": 38}],
          "apps": [{"name": "jellyfin", "running": true}], "disk_temp_c": {"min": 34, "max": 37},
          "uptime_days": 12.4},
  "football": {"team": "Aston Villa", "result": "Beat Brentford 2–1 at home",
               "context": "Premier League · Sat 24 Oct", "score": "2–1", "outcome": "W",
               "table": "5th in the Premier League · 16 pts from 9 (W5 D1 L3, GD +4) · 2 pts off 4th",
               "checked_at": "2026-10-28T21:40:00+00:00"},
  "errors": []
}
```

## Running the tests

```sh
pip install -r requirements-dev.txt
python -m pytest
```

122 tests: the EPUB simplifier against a deliberately messy publisher-style book, the upload → convert
→ library → download flow, token checks, size limits, path tricks in filenames, the dashboard
parsers (weather, recurring calendar events, a fake TrueNAS WebSocket), the news catch-up logic
and GitHub sync, and the football parsing against real ESPN responses. Calibre is stubbed in the
tests; the real conversion was checked inside the Docker image.

## Settings

| Variable | Default | |
| --- | --- | --- |
| `SHELF_DATA_DIR` | `/data` | library, database, firmware |
| `SHELF_DEVICE_TOKEN` | empty | empty = API open on the LAN (the page warns you) |
| `SHELF_MAX_UPLOAD_MB` | 200 | per file |
| `SHELF_TIMEZONE` | Australia/Sydney | |
| `SHELF_LATITUDE` / `SHELF_LONGITUDE` | Sydney CBD | for Open-Meteo (free, no key) |
| `SHELF_ICAL_URL` | empty | calendar off when empty |
| `SHELF_TRUENAS_HOST` / `SHELF_TRUENAS_API_KEY` | empty | NAS status off when empty |
| `SHELF_TRUENAS_VERIFY_TLS` | false | set true if you've given TrueNAS a real certificate |
| `SHELF_DASHBOARD_CACHE_SECONDS` | 300 | |
| `SHELF_IMAGE_MODE` | `bw` | `bw` = dithered 1-bit PNG, `gray` = greyscale JPEG |
| `SHELF_IMAGE_MAX_W` / `SHELF_IMAGE_MAX_H` | 680 / 920 | screen size in portrait |
| `SHELF_NEWS_REPO` | empty | e.g. `AndrewM8520/e-reader`; news off when empty |
| `SHELF_GITHUB_TOKEN` | empty | fine-grained token, Contents read-only, this repo only |
| `SHELF_NEWS_BRANCH` | `news` | |
| `SHELF_NEWS_SYNC_MINUTES` | 30 | how often to check GitHub |
| `SHELF_NEWS_CATCHUP_MIN_IMPORTANCE` | 4 | lowest importance shown in the catch-up |
| `SHELF_NEWS_CATCHUP_MAX` | 12 | most stories in the catch-up |
| `SHELF_FOOTBALL_TEAM_ID` | `362` | ESPN team id (Aston Villa); empty turns football off |
| `SHELF_FOOTBALL_LEAGUE` | `eng.1` | league for the table |
| `SHELF_FOOTBALL_POLL_MINUTES` | 60 | regular check; minimum 15 |

Keep it on the home network: there's no login on the web page.
