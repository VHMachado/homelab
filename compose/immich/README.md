# Immich — photo library

Port `2283`. Runs as a viewer over the archive the [photo
archiver](../../scripts/) already builds; it does not own or move a single
original file.

## The upstream compose file is not in this repo

Immich ships a new `docker-compose.yml` with every release and expects you to
replace yours wholesale. Anything edited into it is gone at the next upgrade,
so this directory carries only the deltas:

```bash
mkdir -p /opt/immich && cd /opt/immich
wget -O docker-compose.yml \
  https://github.com/immich-app/immich/releases/latest/download/docker-compose.yml
cp <this-repo>/compose/immich/docker-compose.override.yml .
cp <this-repo>/compose/immich/.env.example .env   # then fill DB_PASSWORD
docker compose up -d
```

Upgrading is re-downloading `docker-compose.yml` and nothing else. The override
survives.

## No machine learning on this box

The CPU is an AMD E-350: `popcnt sse4a ssse3` and nothing more — **x86-64-v1**.
Immich requires **x86-64-v2** for the ML container.

It does not fail politely. The container exits **132 (SIGILL)** with an empty
log, dying before the runtime prints its first line. Check your own CPU before
assuming otherwise:

```bash
grep -m1 ^flags /proc/cpuinfo | tr ' ' '\n' | grep -E '^(sse4_2|avx)$'
```

Empty output means no face recognition, no CLIP search, no similarity-based
duplicate detection. Dates, EXIF, albums, map, sharing and the mobile app all
work. Pinning the entire stack to v2.7.5 is the only way to keep ML on such a
CPU; not worth it here.

**What did work, unexpectedly:** the VectorChord Postgres image runs fine on
x86-64-v1. That was the bigger risk and it did not materialise. Worth testing
in a throwaway container before concluding the whole thing is impossible:

```bash
docker run -d --name pgtest -e POSTGRES_PASSWORD=t -e POSTGRES_USER=t \
    -e POSTGRES_DB=t ghcr.io/immich-app/postgres:<tag>
docker exec pgtest psql -U t -d t -c "CREATE EXTENSION vchord CASCADE;"
```

## Turn video transcoding off

The first library scan queued **1448 videos** for transcode. This GPU is
TeraScale 2: UVD3 decode, no VCE encode, so it is software x264 on two Bobcat
cores — measured **0.68 videos/min, about 35 hours**, with load average above
20 and thumbnail generation starved behind it.

`Administration → Settings → Video Transcoding → Transcoding Policy → Don't
transcode any videos`. Load dropped to 6.5 and thumbnails went from 7.7 to
~45 assets/min. Phone and WhatsApp video is already h264+aac; browser and app
play it directly. Same Direct Play reasoning as
[`../media-stack/`](../media-stack/).

## External library, not upload

The archive is indexed where it lies, mounted read-only. Two rules:

**Exclude the Syncthing folders.** The archiver keeps each file in its
receive-only Syncthing folder *and* hardlinks it into the dated archive. Both
paths are real, so without an exclusion pattern every photo is imported twice:

```
Import path:        /mnt/photos
Exclusion pattern:  **/Syncthing/**
```

**Keep periodic scanning on, even with the watcher on.** They are not
alternatives. The watcher is the fast path; the scan is the safety net. With
scanning off, inotify becomes the only way a file can ever enter — nothing
reconciles afterwards, and one missed event is a photo that never appears and
nobody notices. The archiver creates hundreds of hardlinks in one burst at
noon, which is exactly when an event gets dropped.

```
Periodic scanning: on, 0 13 * * *     # an hour after the archiver runs
Watching:          on
```

The watcher is cheap here regardless: 99 directories against an
`fs.inotify.max_user_watches` of 42535.

## Backups

`thumbs/` and `encoded-video/` under `UPLOAD_LOCATION` are excluded — both are
regenerable from the originals, and thumbnails alone reached 891 MB for ~6300
assets. `library/`, `upload/`, `profile/` and `backups/` (the nightly database
dump) are kept. The Postgres data directory is deliberately not backed up: a
copy of a live datadir restores to nothing useful, and the dump is what you
would restore from anyway. See [`../../backup/`](../../backup/).

## First boot looks like a hang

Migrations plus a 227901-record geodata import take about five minutes on a
spinning disk, and the container reports `unhealthy` for part of it. It is not
stuck. Do not restart it — the geodata import does not resume cleanly.
