# Media stack

qBittorrent → Prowlarr → Sonarr/Radarr → Bazarr → Jellyfin, plus Jellyseerr as
the request front-end and Calibre-Web Automated for books.

```bash
cp .env.example .env   # set MEDIA_ROOT, PUID/PGID, TZ
docker compose up -d
```

| Service | Port | Job |
|---|---|---|
| qBittorrent | 8080 | torrent client |
| Prowlarr | 9696 | indexer manager, feeds Sonarr/Radarr |
| Sonarr | 8989 | TV |
| Radarr | 7878 | movies |
| Bazarr | 6767 | subtitles |
| Jellyfin | 8096 | playback |
| Jellyseerr | 5055 | requests + webhooks |
| FlareSolverr | 8191 | Cloudflare-gated indexers |
| Calibre-Web Automated | 8083 | ebook library |

## Directory layout

One mount, one filesystem. Everything else is a subdirectory:

```
${MEDIA_ROOT}/
  torrents/       # qBittorrent download dir
  ingest/books/   # CWA watches this and DELETES what it imports
  Series/
  Movies/
  Books/          # Calibre library
```

## Things that cost me an evening

**Hardlinks need one mount.** Mounting `torrents/` and `Series/` as two separate
binds makes Sonarr/Radarr copy instead of link — double disk, and the torrent
seed dies when the source is removed. One bind, subdirectories under it.

**Calibre-Web Automated eats its ingest folder.** It imports and deletes. Point
it at the qBittorrent download dir and you lose the file mid-seed. Use a
dedicated `ingest/books/` and have the download client copy into it.

**Pin the docker subnet** if anything outside the compose network (a bot, a
script) receives webhooks on the bridge gateway. Recreating an unpinned network
changes the gateway IP and webhooks stop with no error on either side.

**No transcode budget.** On an AMD E-350 (or any CPU without a hardware
encoder) Jellyfin transcoding is unusable. Every quality profile must produce
something the clients Direct Play — otherwise playback just stalls. Jellyfin
gets `:ro` on the media mount for the same reason it gets nothing else: it is a
reader, not a writer.

**Bazarr `minimum_score`.** Left at the default 90 it discards usable subtitles
without logging anything you'd notice. If subtitles "just never show up",
lower it before debugging anything else.

**Media library is excluded from backup.** See
[`../../backup/`](../../backup/) — the library is re-downloadable, the
object-storage bill for it is not worth paying.
