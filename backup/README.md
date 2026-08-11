# Backup — restic → Backblaze B2

Daily, 12:30, one repository. The backup script itself lives in the monitoring
repo ([`scripts/restic-backup.sh`](https://github.com/VHMachado/edgar)) because
that is where the chat notification helper lives; this directory holds the
exclude set and the restore runbook.

Cost with the media library excluded: cents per month. Cost with it included:
not cents per month. See [`restic-excludes.txt`](restic-excludes.txt).

## What gets backed up

Configuration and irreplaceable data only:

- `/opt/*` — service configs, compose files, scripts
- `/home/<user>` — dotfiles, scripts, Vaultwarden `data/`
- `/etc` — the parts you edited
- `/storage/Photos` — the one media set that is *not* re-downloadable

Immich's `thumbs/` and `encoded-video/` are excluded; its nightly database dump
under `backups/` is not. Restoring a copy of a live Postgres data directory
gets you nothing, so that directory is left out and the dump is the restore
path.

List directories, not files. A nominal list of individual scripts falls behind
the first time you add one, and the miss is silent — restic simply never sees
the file. Ten scripts had been outside the backup here for exactly that reason.

## Setup

```bash
export RESTIC_REPOSITORY="b2:<bucket>:/"
export RESTIC_PASSWORD="..."          # keep this in the vault, not in git
export B2_ACCOUNT_ID="..." B2_ACCOUNT_KEY="..."
restic init
```

**Set the B2 daily cap before the first run.** The default `$0` cap silently
blocks uploads past the free 10 GB tier, and restic reports it as a transfer
error rather than a quota error. A $1 cap is enough for a config-only
repository.

## Restore

```bash
restic snapshots                                  # find the one you want
restic restore latest --target /tmp/restore       # everything
restic restore latest --target /tmp/restore \
       --include /home/<user>/vaultwarden/data    # just the vault
```

Restore to a scratch directory first, always. Restoring straight over `/`
overwrites live config with whatever the snapshot believed, including files a
later fix already corrected.

Vault restore: stop the container, swap `data/`, start it. The SQLite file is
consistent per snapshot as long as restic ran while the container was up —
Vaultwarden's writes are transactional.

## A root-owned file inside a backed-up path disappears quietly

restic runs as the service user. One file it cannot read gives
`permission denied`, `Warning: at least one source file could not be read`, and
**exit code 3** — which a sane backup script treats as success, because a
single unreadable junk file should not fail the whole run. The file is then
simply never backed up, and nothing ever says so again.

Editing a config with `sudo` is enough to create one. Audit with:

```bash
find <your backup paths> ! -readable
```

## Notes

- Locks go stale if a run is killed. `restic unlock` before assuming corruption.
- `restic check --read-data-subset=5%` monthly is enough to notice bit rot
  without paying to download the whole repository.
- The job writes its result through the chat notifier, so a silent failure is
  visible the same day rather than the next time you need a restore.
