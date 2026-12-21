# Case

The 3D-printed PETG case, built entirely by `build_case.py` in Fusion (via the Fusion MCP, or
Utilities → Scripts and Add-Ins). The sizes live in the `LAYOUT` dict at the top: change a
number, re-run, and all three parts, the reference parts and the joints are rebuilt. A few
positions are fixed numbers in the code (the press posts, the XIAO post, the antenna), so move
those by hand if the outline changes.

Outside: 114.0 × 142.7 × 13.6 mm, 6 mm corner radius. Portrait, USB-C centred on the bottom edge,
next/previous buttons on the upper right edge, menu button on the top edge.

| Part | STL | Print | PETG |
| --- | --- | --- | --- |
| Front shell (face + walls + buttons) | `stl/FrontShell.stl` | face down, no supports | ~27 g |
| Chassis (holds the panel, battery, SD, adapter, XIAO) | `stl/Chassis.stl` | flat, no supports | ~22 g |
| Back plate (with steel weight pocket) | `stl/BackPlate.stl` | outer face down, no supports | ~47 g |

## Stack, front to back (z from the back face)

| z (mm) | Layer |
| --- | --- |
| 12.4–13.6 | face (1.2 mm), 88 × 119 mm window, 0.8 mm chamfer |
| 11.9–12.4 | 0.5 mm foam tape |
| 11.0–11.9 | 5.76" panel (glass 125.4 × 99.5 × 0.9) |
| 9.8–11.0 | chassis plate |
| 3.2–9.8 | electronics: battery, XIAO ESP32S3 Plus, DESPI-C02, microSD board, switches |
| 0–3.2 | back plate: 97 × 80 × 2 mm pocket for the steel, cradle for the 470 µF capacitor |

## Why it's 114 × 143 and not 106 × 135

The panel's glass has a 9.9 mm border on the ribbon side and 2.6 mm on the other. To keep the
window centred with even bezels (the slab look in the drawing), the case grows to give both sides
the wide border. The spare 8.5 mm on the right is where the button switches sit.

## Parts the model is fitted to

| Part | Size used (mm) | Held by |
| --- | --- | --- |
| Good Display GDEH0576T81 | 125.4 × 99.5 × 0.9 | ring in the front shell, chassis on top |
| DESPI-C02 adapter (header pins clipped to ~1.5 mm) | 41 × 22 × 1.6 | rim on the chassis, open on the ribbon side |
| Seeed XIAO ESP32S3 Plus, shield side towards the screen | 21 × 17.8, USB-C 3.2 high | USB-C opening + end stop; back-plate post through 0.5 mm foam |
| Little Bird LB-00238 LiPo, 1200 mAh | 52 × 34 × 6.2 | rim on the chassis, open at the bottom for the leads |
| Pololu 2597 microSD breakout | 20.3 × 17.8 × 3 | rim on the chassis, open at the card end |
| Adafruit 367 tactile switches (6 × 6, 5 high) | 6 × 6 × 5 | pockets behind the flex tabs |
| Jaycar RE6194 470 µF, lying down | up to 8.5 Ø × 13 | cradle in the back plate |
| Carinya 97 × 20 × 2 mm mending plates × 4 | 97 × 80 × 2 together | pocket in the back plate, taped over |

The XIAO is mounted upside down (shield and USB-C towards the screen) so its back, with the
battery pads, the extra half-pads and the B2B connector, faces the back plate and stays reachable.

## Buttons

The three buttons are flex tabs printed as part of the wall: a 0.6 mm U-shaped slot frees a 13 mm
tab, 1.4 mm thick, with a raised pad outside and a nub inside that presses a 6 × 6 mm tactile
switch. No loose caps. If they feel too stiff, raise `tab_len` or lower `tab_t`; too soft, the
opposite.

## Assembly

The full steps, wiring table and a diagram of where everything sits are in the [build plan](../docs/build-plan.md)
(sections "Where each part sits", "Wiring" and "Putting it together"). In short:

1. Four M2 × 4 × 3.5 heat-set inserts into the front shell's corner bosses (3.2 mm holes, iron at
   about 230–240 °C).
2. Solder everything with the parts laid out on the printed chassis; test before closing.
3. Foam strips round the window, panel face down, chassis on top, ribbon folded round the left edge
   into the adapter.
4. Battery, microSD board and XIAO into their rims; switches into their pockets; antenna sticker on
   the inside of the top wall.
5. Steel plates into the back plate's pocket, insulation tape across them, foam square on the XIAO
   post, capacitor in its cradle.
6. Four M2 × 6 button-head screws. The insert holes are 5 mm deep, so longer screws bottom out, and
   socket heads stand proud of the 1.4 mm counterbores.

## Weight

| | g |
| --- | --- |
| Printed parts (solid estimate) | 90–95 |
| Panel glass + adapter | ~32 |
| Battery | 23 |
| XIAO, microSD board, switches, capacitor, resistors, wire | ~10 |
| Screws, inserts, foam, tape | ~5 |
| Steel: 4 mending plates (~29 g each, with their holes) | ~116 |
| **Total** | **~275** (3 plates: ~245) |

## Measure before printing

The model uses datasheet sizes. When the parts arrive, check with calipers:

- XIAO USB-C: height of the shell (`usb_h`) so the bottom cutout lines up.
- Tactile switches: total height to the top of the plunger (`sw_depth`).
- 470 µF capacitor: diameter (`cap_d`, cradle fits up to 8.5 mm).
- Panel ribbon: where it leaves the glass and its width.
- DESPI-C02: which side its connector is on (`adapter_xy`).
- Battery: actual size (`batt`).

Print a 10 mm slice of the bottom edge first to test the USB-C fit.
