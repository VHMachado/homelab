# Radicale

The reference deployment runs Radicale as a separate Compose project on the
workload node. It provides CalDAV/CardDAV to tailnet peers only.

- Image: `ghcr.io/kozea/radicale:stable`
- Port: `5232`, bound to the host's **mesh-VPN address**, never `0.0.0.0` and
  never the LAN address
- Persistent paths: `./data` and `./config`
- Backups: include both paths in the host backup set

The live configuration is deliberately not copied here: authentication policy
and users are deployment-specific. Start from Radicale's upstream configuration,
store passwords or hashes outside Git, and restrict the listener to the VPN
interface before launching it.

```yaml
services:
  radicale:
    image: ghcr.io/kozea/radicale:stable
    restart: unless-stopped
    ports:
      - "${TAILSCALE_BIND_IP}:5232:5232"
    command: ["--config", "/config/config"]
    volumes:
      - ./data:/data
      - ./config:/config:ro
```

A browser or DAV client should connect through the node's mesh DNS name. No
router port-forward or reverse proxy is required.