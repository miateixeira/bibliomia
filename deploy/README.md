# Legacy/optional: standalone Docker deployment

> **Not the default.** The recommended way to run Bibliomia is the **Home Assistant OS add-on** (see the repo root `README.md` and `bibliomia-addon/DOCS.md`). This folder documents the older "separate VM + Docker Compose + Caddy HTTPS" path, kept as an optional reference (e.g. if you want a standalone guest-HTTPS page outside HA).

Target: a Docker host on your Proxmox hypervisor, beside the Home Assistant VM. Guests borrow
on their own phones by scanning a printed QR — no app, no certificates to install.

How HTTPS works here (read once, then follow the checklist):

- A public DNS record points `library.example.com` at the Bibliomia VM's **private LAN IP**.
  Phones on your home Wi-Fi resolve it to the VM and get a normal padlock HTTPS page from
  Let's Encrypt. Off your network the address can't be routed, so **nothing is exposed**.
- Certificates are issued/auto-renewed by Caddy using **DNS-01** validation through the
  Cloudflare API — no ports are opened at Proxmox, no router changes are required.

## One-time setup checklist

1. **Domain** — buy a cheap domain at Namecheap (~$10/yr), enable auto-renewal.
   WHOIS privacy is included free.

2. **DNS hosting** — create a free Cloudflare account and add the domain ("Add site").
   Cloudflare will give you two nameservers like `abc.ns.cloudflare.com`. In Namecheap,
   set the domain's Custom DNS to those two. Delete any leftover default records on the
   Cloudflare site (marketing: skip the promo records).

3. **API token** — Cloudflare dashboard → *My Profile* → *API Tokens* → *Create Token*:
   Template "Edit zone DNS", scope it to this zone only. Put it in `deploy/.env`:

   ```env
   CF_DNS_API_TOKEN=...
   ```

   (`deploy/.env` is git-ignored and excluded from the Docker build.)

4. **A record** — in Cloudflare DNS, create:
   - Type `A`, name `library`, content = the Bibliomia VM's fixed private LAN IP
     (e.g. `192.168.1.50`), proxy status **DNS only** (grey cloud), TTL `60s`.

5. **VM** — on Proxmox create an Ubuntu server VM (24.04), installed Docker Engine +
   the compose plugin. **Give the VM a fixed IP and note it down.** Setting a static
   address inside the guest OS (e.g. `/etc/netplan/`) works without touching the router.

6. **Deploy** — copy the repo into the VM (e.g. `/srv/bibliomia`), then:

   ```sh
   cd /srv/bibliomia/deploy
   cp .env.example .env        # fill in the Cloudflare token
   ```

   The Caddyfile hostname `library.example.com` must match your real domain —
   edit `deploy/Caddyfile` before starting.

   ```sh
   docker compose up -d --build
   docker compose ps            # both services should show "healthy"/"running"
   ```

   The app database lives in the named volume `bibliomia-data` (`/data/bibliomia.db`,
   WAL mode). Migrations run automatically on container start.

   > The Caddyfile is mounted read-only from `deploy/Caddyfile`, so you can edit/restart
   > the caddy container without rebuilding: `docker compose restart caddy`.

7. **Smoke test**
   - On the VM: `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`.
   - From a phone on your Wi-Fi: open `https://library.example.com/checkout` —
     expect a padlock + the checkout page. Camera scanning works because the page is HTTPS.

## Notes / gotchas

- This standalone path serves the full web UI. If you expose it, protect it appropriately (VPN/reverse-proxy auth) and consider `BIBLIOMIA_GUEST_ACCESS=checkout_only` for guest-only exposure.
- Works **on the home Wi-Fi only** when using a private LAN A record. Borrowers are physically in the house, which is the intended use case.
- A small number of ISP DNS resolvers block private-address DNS answers (rebinding protection). If a phone fails at "can't find server", switch to the split-horizon fallback later (LAN DNS via router DHCP) — everything else stays the same.
- The certificate is public (Let's Encrypt transparency logs) but reveals only the name, nothing about your location or network.
- **Backups**: take Proxmox VM snapshots (`vzdump`/PBS) of the VM; the whole app + database are in one VM.
- Home Assistant integration can talk to the service over plain LAN HTTP (`http://<vm-ip>:8000`); HTTPS is only for guests.
