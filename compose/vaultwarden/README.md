# Vaultwarden

Self-hosted Bitwarden server, reachable only over the tailnet.

```bash
mkdir -p data certs
tailscale cert --cert-file certs/cert.pem --key-file certs/key.pem <host>.<tailnet>.ts.net
docker compose up -d
```

Then `https://<host>.<tailnet>.ts.net:8443`. Create your account, set
`SIGNUPS_ALLOWED=false` in `.env`, `docker compose up -d` again.

## Notes

- TLS is terminated by Rocket inside the container. Bitwarden clients reject
  plain HTTP for any host that isn't localhost, so this is not optional.
- The Tailscale cert expires; renew with the same `tailscale cert` command and
  restart the container.
- Own compose project on purpose — `docker compose down` in the media stack
  must not be able to take the vault with it.
- The `bw` CLI is slow: sync + TLS handshake takes ~40 s on low-end hardware.
  Any automation calling it needs a timeout well above the usual 20 s default,
  or it kills the process mid-sync and reports a false failure.
- `bw logout` drops the session key: anything scripted against the CLI has to
  log in again interactively. Avoid it in automation.
- `data/` holds the SQLite vault and the attachments — this is the one
  directory here that genuinely must be in the backup set.
