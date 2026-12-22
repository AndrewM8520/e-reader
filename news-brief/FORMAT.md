# News brief format

A scheduled Claude task researches the news each morning and commits one JSON file to the
`news` branch of this repo. Shelf pulls those files (see `shelf/app/news.py`) and turns them
into the News book on the reader. The task's own instructions (topics, tone, sources) live in
the task's prompt, not in this repo; this file is the contract between the two sides.

## Where it goes

`briefs/YYYY-MM-DD.json` on the `news` branch, named by the Sydney date. A rerun on the same day
overwrites that day's file. Nothing is ever committed to `main`.

## Shape

```json
{
  "date": "2026-10-30",
  "generated_at": "2026-10-30T06:20:00+11:00",
  "items": [
    {
      "key": "example-story-slug",
      "topic": "tech",
      "headline": "Example: a headline that says what happened",
      "summary": "Two to four factual sentences.",
      "why": "One sentence on why it matters.",
      "importance": 5,
      "sources": [{"name": "Reuters", "url": "https://www.reuters.com/..."}]
    }
  ]
}
```

| Field | Rule |
| --- | --- |
| `key` | Lowercase slug. The same story keeps the same key across days, which is how the catch-up de-duplicates it. |
| `topic` | One of the keys below. |
| `headline` | Says what happened, under 90 characters. |
| `summary` | 2 to 4 sentences. |
| `why` | One sentence, or empty. |
| `importance` | Integer 1 to 5. The catch-up only shows stories at `SHELF_NEWS_CATCHUP_MIN_IMPORTANCE` (default 4) or above. |
| `sources` | At least one `{name, url}`. |

## Topics

Shelf prints them in this order, under these headings (`TOPICS` in `shelf/app/news.py`):

| `topic` | Heading |
| --- | --- |
| `tech` | Engineering, tech & AI |
| `cars` | JDM & cars |
| `world` | Australia & world |
| `sydney` | Sydney |
| `fight` | UFC & Muay Thai |
| `villa` | Aston Villa news |

## What Shelf does with bad input

The task validates the file before committing, but Shelf doesn't trust it either:

- an item with no headline is skipped, and a file that isn't valid JSON, isn't an object with a list
  of `items`, or is named with a date that doesn't exist is never downloaded
- an unknown `topic` is filed under `world`
- `importance` is clamped to 1 to 5, and a missing or non-numeric value counts as 3
- a missing `key` is made from the headline
- text is cut to 200 characters (headline), 1200 (summary) and 300 (why), and at most 4 sources
  are kept
- briefs older than 60 days are deleted from the NAS
