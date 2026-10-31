# Case

The 3D-printed PETG case, built entirely by `build_case.py` in Fusion (via the Fusion MCP, or
Utilities → Scripts and Add-Ins). Every size lives in the `LAYOUT` dict at the top: change a
number, re-run, and all three parts, the reference parts and the joints are rebuilt.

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
| 3.2–9.8 | electronics: battery, XIAO ESP32S3, DESPI-C02, micro-SD, switches |
| 0–3.2 | back plate with a 97 × 80 × 2 mm pocket for steel plates |

## Why it's 114 × 143 and not 106 × 135

The panel's glass has a 9.9 mm border on the ribbon side and 2.6 mm on the other. To keep the
window centred with even bezels (the slab look in the drawing), the case grows to give both sides
the wide border. The spare 8.5 mm on the right is where the button switches sit.

## Buttons

The three buttons are flex tabs printed as part of the wall: a 0.6 mm U-shaped slot frees a 13 mm
tab, 1.4 mm thick, with a raised pad outside and a nub inside that presses a 6 × 6 mm tactile
switch. No loose caps. If they feel too stiff, raise `tab_len` or lower `tab_t`; too soft, the
opposite.

## Assembly

1. Four M2 heat-set inserts into the corner bosses of the front shell (3.2 mm holes).
2. Panel face down into the front shell on 0.5 mm foam tape; ribbon folds round the left edge.
3. Chassis on top; battery, SD board, DESPI-C02 and XIAO drop into their rims.
4. Switches into the holders beside the panel, solder leads to the XIAO.
5. Steel plates into the back plate pocket (glue or tape), then four M2 × 6 screws (the insert
   holes are 5 mm deep, so anything longer than 6 mm bottoms out).

## Weight

| | g |
| --- | --- |
| Plastic | 95.5 |
| Panel glass | 28 |
| Electronics, battery, screws | ~38 |
| Steel plates, 4 × 97 × 20 × 2 mm | 121.5 |
| **Total** | **~283** (3 plates: ~253) |

The target was 220–280 g, so start with one 97 × 80 mm plate of 1.5 mm steel (~91 g, ~253 g
total) or three of the 2 mm strips. The pocket is 2 mm deep; pack a thinner plate with foam tape.

## Measure before printing

The model uses datasheet sizes. When the parts arrive, check with calipers:

- XIAO USB-C: height of the socket above the board (`xiao_usb`) so the bottom cutout lines up.
- Tactile switches: body and plunger height (`sw`, `sw_depth`).
- Panel ribbon: where it leaves the glass and its width.
- DESPI-C02: which side its connector is on (`adapter_xy`).
- Battery: actual size (`batt`).

Print a 10 mm slice of the bottom edge first to test the USB-C fit.
