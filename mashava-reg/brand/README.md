# Mashava Ultra icon

The approved app icon: "MU" standing on the seal's black Bible, on the portal
teal (`#233E4D`). The M is white; the U is the header's orange (`#FE862A`),
the colour "Mashava Ultra" is set in, and the church seal sits in its bowl.

The seal in the U is the real one, cropped to its circle and with its ring
redrawn (the original ring runs into its Bible): `seal-round.jpg`, made from
`public/img/logo.png`. From about 48 px down it reads as a blue-ringed dot,
and the letters MU carry the icon. The full seal, Bible included, stays in the
portal header and on printed material.

| File | Use |
| --- | --- |
| `icon.svg` | The master: rounded tile. Also served as `public/favicon.svg`. |
| `icon-maskable.svg` | Full bleed, mark inside the central 80% circle, for Android's masks. |
| `icon-apple.svg` | Opaque square for iPhones, which round the corners themselves. |
| `icon-light.svg` | Teal M and orange U on white, for letterheads, badges and printed lists. |
| `mark.svg` | The mark alone, no tile. |
| `seal-round.jpg` | The cropped seal embedded in all of the above. |

Colours: teal `#233E4D`, white `#FFFFFF`, orange `#FE862A`, seal red
`#D7262E`, Bible black `#0B0B0B`.

The PNGs and `favicon.ico` in `public/` are rendered from these files:
`icon-192.png`, `icon-512.png`, `icon-maskable-512.png` and
`apple-touch-icon.png` (180), plus `favicon.ico` with 16, 32 and 48 px images.
Change the SVGs first, then render the PNGs again from them, so every size
stays the same drawing.
