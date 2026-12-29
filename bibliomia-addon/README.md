<p align="center">
  <img src="https://raw.githubusercontent.com/miateixeira/bibliomia/main/bibliomia-addon/logo.png" alt="Bibliomia" width="250">
</p>

# Bibliomia add-on

Home Assistant add-on for Bibliomia — a household physical-library catalog and
lending app.

- Full UI inside Home Assistant via ingress (sidebar panel).
- Catalog books by ISBN/barcode (with local OCR fallback for non-ISBN
  barcodes) or manually, with title/author metadata lookup, multi-provider
  metadata, covers, locations, owners, and series.
- Check out and return books, with loan history, due dates, and admin Active
  loans view.
- Optional LAN guest checkout/return page via a mapped port.
- SQLite data stored in `/data` and included in Home Assistant backups.

See [DOCS.md](DOCS.md) for setup, options, guest QR instructions, and
troubleshooting.
