# Photo pipeline — Syncthing → hardlinked archive

Phone camera roll syncs to the server; a daily job files each photo into
`Photos <year>/<month>/`. The archive is built out of **hardlinks**, never
moves.

```
phone ──Syncthing──► /storage/Photos/Syncthing/…   (mirror of the phone)
                              │ hardlink
                              ▼
                     /storage/Photos/Photos 2026/04 - April/…
```

## Why hardlinks

Moving a file out of a receive-only Syncthing folder registers as a **local
deletion**. The phone then reports "Out of Sync". Tapping **Override** on the
phone re-downloads everything, the job files the new copies, and each round
adds `_1`, `_2`, `_3` duplicates. The loop does not stop on its own.

A hardlink gives the file a second name in the archive while leaving the
Syncthing folder byte-identical to the phone. Same inode, no extra disk, no
divergence. **Never tap Override on the phone** — it restarts the loop even
with the current script.

## Running it

```bash
python3 -m venv .venv && .venv/bin/pip install pillow hachoir
PHOTOS_ROOT=/storage/Photos .venv/bin/python organize_photos.py --dry-run
.venv/bin/python organize_photos.py --self-test
```

Then from cron — see [`../cron/crontab`](../cron/crontab). Wrap it in
`cron-wrapper.sh` so a failure is reported instead of dying in a log file.

| Env | Default | Meaning |
|---|---|---|
| `PHOTOS_ROOT` | `/storage/Photos` | archive root |
| `PHOTOS_SOURCE` | `Syncthing` | subfolder Syncthing writes into |

## How the date is chosen

Filename first (cheap, no I/O), metadata second:

1. `YYYY-MM-DD` / `YYYY_MM_DD` — `Screenshot_2024-04-25-22-54-45.jpg`
2. contiguous `YYYYMMDD` — `IMG-20221231-WA0004.jpg`
3. 10- or 13-digit Unix timestamp — `FB_IMG_1705698598410.jpg`
4. EXIF `DateTimeOriginal` (Pillow), then container `creation_date` (hachoir)

Nothing matches → `00 - No Date/`, which lives **outside** the synced folder,
because inside it even a rename counts as a local change.

## Rules the script encodes

- **One archive directory per Syncthing folder.** Pointing two source folders
  at one archive is fine only because the collision handling below exists.
- Same inode already present → no-op. The job is idempotent by design; it runs
  daily over the whole tree.
- Identical content on a *separate* inode with `nlink == 1` → relinked (leftover
  from the old move-based flow).
- Identical content that already has hardlinks → left alone. Relinking would
  make the target flip between two identical sources (the same photo arrives as
  both `WhatsApp-Downloads` and `WhatsApp-Images`) and the run would never
  converge.
- Different content, same name → `_1`, `_2`, … Existing files are never
  overwritten.

`--self-test` asserts all of that against a temp directory, including three
consecutive runs staying stable. Run it after touching `archive()`.
