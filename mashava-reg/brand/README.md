# Mashava Ultra icon

The approved app icon: "MU", with the church seal's red globe resting in the
bowl of the U, standing on the seal's black Bible, on the portal teal
(`#233E4D`). The full seal stays in the portal header and on printed
material; its ring of words cannot be read at icon size.

| File | Use |
| --- | --- |
| `icon.svg` | The master: rounded tile. Also served as `public/favicon.svg`. |
| `icon-maskable.svg` | Full bleed, mark inside the central 80% circle, for Android's masks. |
| `icon-apple.svg` | Opaque square for iPhones, which round the corners themselves. |
| `icon-light.svg` | Teal letters on white, for letterheads, badges and printed lists. |
| `mark.svg` | The mark alone, no tile. |

Colours: teal `#233E4D`, white `#FFFFFF`, seal red `#D7262E`, Bible black
`#0B0B0B`.

The PNGs and `favicon.ico` in `public/` are rendered from these files:
`icon-192.png`, `icon-512.png`, `icon-maskable-512.png` and
`apple-touch-icon.png` (180), plus `favicon.ico` with 16, 32 and 48 px images.
Change the SVGs first, then render the PNGs again from them, so every size
stays the same drawing.
