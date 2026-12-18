# 0003 — br0 with a static IP and fixed MAC

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

The owner's server containers sit on Unraid's br0 macvlan with their own LAN IPs and
fixed MACs, so each shows as one named client in UniFi.

## Decision

Attach to br0 with `ipv4_address` and `mac_address` on the br0 endpoint, from `TC_IP` and
`TC_MAC` in `.env`. The page is at `http://<TC_IP>:8080`.

## Consequences

- One stable, named LAN client; no port clashes.
- The Unraid host itself can't reach the container (macvlan); nothing on the host needs to.
- The IP must be outside the DHCP pool; chosen per deployment and never committed.
