# Changelog

## 0.1.5

- Capability-based access split: guests can browse/checkout/return; add-copy and location management are admin (HA ingress) only.
- UI renders nav/actions from access capabilities (layout can change without reworking permissions).

## 0.1.4

- Add dark/light theme with toggle; default to dark and auto-detect HA theme when embedded in ingress.

## 0.1.3

- Restyle web UI to be more visually consistent with Home Assistant (colors, typography, cards, tabs, mobile spacing).

## 0.1.2

- Single scan button: uses live camera stream on HTTPS, falls back to photo-capture barcode decode on plain HTTP (no HTTPS required).

## 0.1.1

- Add Locations management UI (add/deactivate locations from the sidebar app).
- Improve camera-scan messaging when HTTPS secure context is unavailable.

## 0.1.0

- Initial Home Assistant add-on packaging.
- Ingress sidebar panel.
- Optional LAN guest checkout/return port with manual entry.
