# Artisan broker

The reference deployment runs the tabletop-session broker as its own project on
the workload node.

- Listens on port `9420` on the mesh-VPN interface only
- Persists SQLite data below `./data` (including WAL/SHM files while active)
- Is backed up from that host path
- Uses a permissive browser-origin setting only because the mesh VPN is the
  perimeter; do not expose it on a LAN or public interface

The broker source and build context belong to its application repository, so
this infrastructure repository intentionally carries deployment notes rather
than a Compose file that cannot build on its own. Its live Compose contract is:

```yaml
services:
  broker:
    build: .
    image: artisan-broker-go:latest
    restart: unless-stopped
    ports:
      - "${TAILSCALE_BIND_IP}:9420:9420"
    environment:
      PORT: "9420"
      DATA_DIR: /data
      MAX_ACCOUNTS: "20"
    volumes:
      - ./data:/data
```

Set `TAILSCALE_BIND_IP` to the workload node's mesh address in a local `.env`.
Never commit that address, user data, or SQLite files.