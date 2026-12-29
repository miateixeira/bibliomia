# Bibliomia brand assets

The Bibliomia identity is the **Bookmark House** mark: a warm cream
house-shaped bookmark, brass roof and chimney, and open-book arcs in parchment,
on a deep pine background. Dark mode is the default presentation.

## Palette

| Role | Color |
| --- | --- |
| Deep pine | `#214E43` |
| Warm brass | `#D99A4E` |
| Warm cream | `#F7F0DF` |
| Muted parchment | `#CFC3AA` |
| Accent terracotta | `#B9654A` |
| Dark ink | `#1E2A28` |

## Master files

- `icon-master.png` — 1024×1024 square app icon master
- `logo-master.png` — 1493×640 wide horizontal logo master

## Exported assets

- `docs/branding/social-preview.png` — 1280×640 GitHub social preview image
  (upload manually under repository **Settings → General → Social preview**)
- `bibliomia-addon/icon.png` — 250×250 Home Assistant add-on icon with rounded transparent corners
- `bibliomia-addon/logo.png` — 250×100 Home Assistant add-on logo with rounded transparent corners
- `app/web/static/favicon.png` — 64×64 favicon derived from the icon master
- `app/web/static/apple-touch-icon.png` — 180×180 opaque touch icon derived from the icon master

The PNG exports are generated from the masters with ImageMagick/`rsvg-convert`
for resizing and rounded-corner masking.
