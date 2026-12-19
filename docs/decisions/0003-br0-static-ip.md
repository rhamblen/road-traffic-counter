# 0003 — br0 with a static IP and fixed MAC

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

The owner's other server containers (the comfyui-mcp stack, Ollama, ComfyUI,
klipper-cam-recorder) sit on Unraid's br0 macvlan network with their own LAN IPs and fixed
MACs, so each shows as one named client in UniFi. The alternative is a bridge network with
a published host port.

## Decision

Attach to br0 with `ipv4_address` and `mac_address` both set on the br0 endpoint, from
`TC_IP` and `TC_MAC` in `.env`. The web page is at `http://<TC_IP>:8080`.

The MAC follows the servers' scheme `02:<server>:<GPU count>:<3-byte ASCII name>`: this
container uses one GPU, and the last three bytes are the first three letters of the
container name in hex. The value itself lives only in the server's `.env`.

## Consequences

- One stable, named LAN client; no port clashes with other containers on the host.
- Docker isolates macvlan from the host itself: the Unraid host can't reach the container
  directly. Nothing on the host needs to.
- Needs Compose ≥ 2.27 for the endpoint `mac_address` key.
- The IP must be outside the DHCP pool. It's chosen per deployment and never committed.
