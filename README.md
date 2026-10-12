# homelab

Every config file that makes two laptop-grade boxes work as a small homelab:
a control node for DNS, backup, secrets and monitoring, plus a workload node for
photos, media and collaboration services.

Debian 12, **AMD E-350 (2 Bobcat cores), 5.5 GB RAM, 456 GB**. That hardware
budget is the reason behind most decisions in here — no transcoding, no
Kubernetes, no observability stack, no reverse proxy. Plain systemd units,
Docker Compose, cron and shell.

Remote access is Tailscale only. Nothing is published to the internet, no
ports are forwarded, and there is no ingress controller to misconfigure.

<p align="center"><em>Ugly, cheap, and it has not lost a byte yet.</em></p>

## What runs here

| Layer | Software | Where |
|---|---|---|
| DNS filtering | Pi-hole (`:53`) | control node · [`dns/`](dns/) |
| DNS recursion | Unbound (`127.0.0.1:5335`, DNSSEC) | control node · [`dns/`](dns/) |
| Media | qBittorrent · Prowlarr · Sonarr · Radarr · Bazarr · Jellyfin · Jellyseerr · FlareSolverr · Calibre-Web | workload node · [`compose/media-stack/`](compose/media-stack/) |
| Passwords | Vaultwarden (HTTPS over tailnet) | control node · [`compose/vaultwarden/`](compose/vaultwarden/) |
| Photos | Immich (`:2283`, external library, no ML) | workload node · [`compose/immich/`](compose/immich/) |
| Calendars / contacts | Radicale (tailnet only) | workload node · [`compose/radicale/`](compose/radicale/) |
| Tabletop sessions | Artisan broker (tailnet only) | workload node · [`compose/artisan-broker/`](compose/artisan-broker/) |
| File shares | Samba (`/storage`, `/mnt/external`) | control node · [`samba/`](samba/) |
| Phone sync | Syncthing + hardlink photo archiver | workload node · [`scripts/`](scripts/) |
| Backup | restic → Backblaze B2, daily | control node · [`backup/`](backup/) |
| Mesh VPN | Tailscale | both nodes |
| Monitoring & chat control | separate repo → [**VHMachado/edgar**](https://github.com/VHMachado/edgar) | control node · [`cron/`](cron/) |

Monitoring lives in its own repo because it is a project in its own right: a
WhatsApp bot with no LLM that answers `status`, reports failed cron jobs, and
can start or stop the media stack. This repo is the machine underneath it.

## Layout

```
compose/
  media-stack/     docker-compose.yml + .env.example + the hardlink rules
  vaultwarden/     own compose project on purpose
  immich/          override + .env only; upstream ships its own compose file
  radicale/        CalDAV/CardDAV, bound only to the mesh interface
  artisan-broker/  tabletop broker notes; source/build live in its own project
dns/               Unbound config, Pi-hole wiring, DNSSEC placement
samba/             smb.conf deltas from Debian's stock file
scripts/           organize_photos.py (hardlink archiver) + self-test
backup/            restic exclude set + restore runbook
cron/              the crontab, with the staggering rules
```

## Setup order

Dependencies run downhill; installing out of order mostly means debugging DNS.

1. **Debian 12 minimal**, then Tailscale — everything after this is reachable
   without touching the router.
2. **Unbound**, verify recursion works, *then* Pi-hole pointing at it.
3. **Samba**, so `/storage` is writable from a desktop before there is anything
   to put in it.
4. **Docker + media stack** — create `${MEDIA_ROOT}` first, one filesystem.
5. **Vaultwarden** with a Tailscale cert.
6. **Syncthing**, receive-only folders, then the photo job.
7. **restic**: set the B2 cap, `restic init`, first backup, then the cron entry.
8. **Immich**, after the photo job — it indexes what the archiver produced.
9. **Monitoring** ([edgar](https://github.com/VHMachado/edgar)) last — it checks
   everything above and needs it to exist.

## Things this box taught me

**Hardlinks need one mount.** Every media container shares a single bind mount.
Split downloads from the library and the *arr apps copy instead of link:
double disk, dead seeds.

**DNSSEC belongs in exactly one place.** Validating in both Unbound and Pi-hole
produces intermittent SERVFAILs that look like a flaky network.

**Never `*/N` for a cron job that sends a message.** `*/30` and `*/10` collide
on `:00` and `:30` and deliver two notifications in the same second. The
heartbeat runs at `:08` and `:38`; offsets are deliberate. A timeout must cover
the loaded case: the remote resource probe that takes a few seconds at idle can
take materially longer when backup or Docker I/O is contending.

**Backups exclude the media library.** It is re-downloadable; the object
storage bill for it is not. And set the B2 daily cap *before* the first run —
the default `$0` cap blocks large uploads and reports it as a transfer error.

**Check the CPU's microarchitecture level, not its age.** This 2011 chip is
x86-64-v1 — no SSE4.2, no AVX. Immich's machine-learning container needs v2 and
exits 132 (SIGILL) with an empty log rather than saying so. The Postgres vector
extension, which looked like the bigger risk, runs fine. Test in a throwaway
container before believing either guess.

**No GUI on a 2-core box.** Xorg off, `vm.swappiness=15`. The desktop
environment was costing more RAM than Jellyfin.

**Never move files out of a receive-only Syncthing folder.** It reads as a
local deletion, the phone offers Override, and Override starts a duplication
loop that does not end. Hardlink instead — see [`scripts/`](scripts/).

## Secrets

Nothing sensitive is committed. Configs ship as `.example` files; real values
live in `.env` files (git-ignored) and in the vault. Certificates are issued by
`tailscale cert` and are excluded from backups because reissuing takes one
command.

## License

MIT — see [LICENSE](LICENSE).
