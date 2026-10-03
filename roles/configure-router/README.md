# configure-router

OpenWrt DynDNS, nginx reverse proxy, and ACME certificates (Let's Encrypt
or a lab Pebble CA). Tag-gated (`never` + `--tags`). No Kubernetes, Authelia,
or WireGuard.

## Tags

| Tag | Purpose |
|---|---|
| `validate` | Inventory shape |
| `prepare` | Python runtime, disk grow, WAN 80/443, lab ACME/DynDNS |
| `configure` | Packages, DynDNS, nginx, ACME issue/renew |
| `lab_acme` | Pebble + HTTP DynDNS on the controller, HTTP backend VM |

## Lab vs production ACME

Production: set `openwrt_dyndns_domain` to a public hostname (no-ip or
another `ddns-scripts` provider), optionally `openwrt_public_dns_domain`
for `*.zone` at the registrar, leave `openwrt_acme_server` empty, and
point DNS at the WAN IP. HTTP-01 needs port 80 reachable from the internet
and cannot issue wildcard certificates.

Lab: `openwrt_lab_acme: true` starts Pebble (Let's Encrypt's ACME test CA)
and a no-ip-style updater on the controller. The updater also answers DNS
on UDP and TCP (Pebble's `-dnsserver` client uses TCP) and returns NODATA
for AAAA so HTTP-01 uses the WAN A record. OpenWrt `ddns-scripts` bind wget
to `lan` in that mode (WAN bind cannot reach `172.16.10.2`). The OpenWrt
ACME client uses the same webroot HTTP-01 path as production Let's Encrypt.

```bash
ansible-playbook playbooks/configure-routers.yml --tags prepare,configure \
  -i inventory/demo/controllers.yml \
  -i inventory/demo/hypervisors.yml \
  -i inventory/demo/guests.yml \
  -i inventory/demo/routers.yml \
  --limit openwrt01
```
