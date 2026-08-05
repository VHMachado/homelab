# DNS — Pi-hole + Unbound

```
clients ──► Pi-hole :53 ──► Unbound 127.0.0.1:5335 ──► root servers
            (blocking)      (recursion + DNSSEC)
```

No public upstream resolver. Unbound walks the root zone itself, so no third
party sees the query stream.

## Install

```bash
sudo apt install unbound dns-root-data
sudo cp unbound/pi-hole.conf /etc/unbound/unbound.conf.d/pi-hole.conf
sudo systemctl restart unbound
dig @127.0.0.1 -p 5335 example.com          # must answer
```

Then in Pi-hole: **Settings → DNS → Custom upstream** `127.0.0.1#5335`, and
uncheck every public upstream.

## DNSSEC goes in exactly one place

Validate in **Unbound** (it is the recursive resolver, and `dns-root-data`
supplies the trust anchor). Leave Pi-hole's DNSSEC checkbox **off**. Enabling
both makes Pi-hole re-validate answers an already-validating resolver returned,
and the double check produces intermittent SERVFAILs that look like network
flakiness.

Verify validation actually works:

```bash
dig @127.0.0.1 -p 5335 sigfail.verteiltesysteme.net   # expect SERVFAIL
dig @127.0.0.1 -p 5335 sigok.verteiltesysteme.net     # expect NOERROR
```

## Notes

- Unbound binds `127.0.0.1` only — nothing outside the box should reach :5335.
- `do-ip6: no` because this network has no working IPv6 path; leaving it on
  costs a timeout on every lookup that tries AAAA transport first.
- First queries after a restart are slow (cold cache, full recursion from the
  roots). `prefetch: yes` keeps hot names warm afterwards.
