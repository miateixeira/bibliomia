# Bibliomia Home Assistant add-on

Bibliomia runs inside Home Assistant OS as an add-on. The full UI is available in the HA sidebar (ingress).

## Install

1. Add this repository to Home Assistant: **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add the repo URL.
2. Install **Bibliomia**.
3. Start the add-on and open **Bibliomia** from the sidebar.

Data is stored in `/data/bibliomia.db` inside the add-on and is included in Home Assistant backups.

## Options

- `default_owner_name`: default owner for new copies (default `Mia`).
- `google_books_api_key`: optional Google Books API key used as metadata fallback.
- `metadata_timeout_seconds`: metadata lookup timeout.
- `guest_access`: `checkout_only` (recommended) or `full`. Applies to direct (non-ingress) access when a guest port is exposed.

## Guest checkout (home Wi-Fi, no HA login)

Non-household guests can't use the HA app/panel (HA has no guest mode). To let guests check out/return books:

1. In the add-on **Configuration**, set a host port mapping for `8000/tcp` (e.g. `8000`). This exposes the service on your HA LAN IP only on your network.
2. Keep `guest_access` set to `checkout_only` (recommended). This limits direct access to `/checkout`, `/return`, and the API endpoints those flows need; the add/browse/admin UI remains HA-only.
3. Print a QR code that points to: `http://<YOUR-HA-LAN-IP>:<PORT>/checkout` (example: `http://192.168.1.50:8000/checkout`).
4. Guests scan the QR on their own phone and use **manual ISBN entry**.

**Camera scanning note:** phone browsers only allow camera barcode scanning in a secure context (HTTPS or localhost). Because guest access is plain LAN HTTP, guests should use manual entry. The household HA panel can use the camera when Home Assistant is accessed in a secure context; manual entry is always available as a fallback.

## Migration from the old standalone deployment

If you used the previous separate-VM/Docker deployment:

1. Stop the old service.
2. Copy the SQLite database into the add-on data folder as `/data/bibliomia.db`. If WAL files exist (`bibliomia.db-wal`, `bibliomia.db-shm`), copy them too (best: copy while stopped so WAL is checkpointed).
3. Start the add-on. Migrations run automatically on start.

## Notes

- The add-on is intended for trusted home-LAN use.
- Direct guest access is limited by `guest_access` and should only be exposed on your home network.
