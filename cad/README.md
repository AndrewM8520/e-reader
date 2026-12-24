# Case

The 3D-printed PETG case, built entirely by `build_case.py` in Fusion (via the Fusion MCP, or
Utilities → Scripts and Add-Ins). The sizes live in the `LAYOUT` dict at the top: change a
number, re-run, and the printed parts, the reference parts and the joints are rebuilt. The support
legs (`legs`) are plain coordinates, so check them if you move a part.

Outside: 114.0 × 142.7 × 13.6 mm, 6 mm corner radius. Portrait, USB-C centred on the bottom edge,
next/previous buttons on the upper right edge, menu button on the top edge.

| Part | STL | Print | PETG |
| --- | --- | --- | --- |
| Fit strip (test piece, print it first) | `stl/FitStrip.stl` | flat | ~4 g |
| Front shell (face, walls, switch holders) | `stl/FrontShell.stl` | face down | ~27 g |
| Chassis (holds the panel and electronics) | `stl/Chassis.stl` | flat side down, legs up | ~24 g |
| Back plate (with steel weight pocket) | `stl/BackPlate.stl` | outer face down | ~48 g |
| Button cap, **print three** | `stl/ButtonCap.stl` | wide flange down | ~0.3 g each |

Nothing needs supports. The STLs are saved in their assembled position, so turn each one over in the
slicer as the table says. The only bridges are the 0.2 mm skins across the screw holes, 3.7 mm wide,
which the screws push through.

## Stack, front to back (z from the back face)

| z (mm) | Layer |
| --- | --- |
| 12.4–13.6 | face (1.2 mm), 88 × 119 mm window, 0.8 mm chamfer |
| 11.9–12.4 | 0.5 mm foam tape |
| 11.0–11.9 | 5.76" panel (glass 125.4 × 99.5 × 0.9) |
| 9.8–11.0 | chassis plate |
| 3.2–9.8 | electronics: battery, XIAO ESP32S3 Plus, DESPI-C02, microSD board, switches, capacitor |
| 0–3.2 | back plate: 97 × 60 × 2 mm pocket for the steel, recesses for the battery and antenna |

## Why it's 114 × 143 and not 106 × 135

The panel's glass has a 9.9 mm border on the ribbon side and 2.6 mm on the other. To keep the
window centred with even bezels (the slab look in the drawing), the case grows to give both sides
the wide border. The spare 8.5 mm on the right is where the button switches sit.

## Parts the model is fitted to

| Part | Size used (mm) | Held by |
| --- | --- | --- |
| Good Display GDEH0576T81 | 125.4 × 99.5 × 0.9 | ring in the front shell, chassis on top |
| DESPI-C02 adapter, logo side towards the back plate, header pins clipped to ~3 mm | 41 × 22 × 1.6 | rim on the chassis, raised 1.8 mm, open on the ribbon side |
| Seeed XIAO ESP32S3 Plus, metal can towards the back plate | 21 × 17.8, USB-C 3.2 high | rails, corner guides and an end stop on the chassis; back-plate post through 0.5 mm foam |
| Little Bird LB-00238 LiPo, 1200 mAh | 52 × 34 × 6.2 | rim on the chassis, open at the bottom for the leads |
| Pololu 2597 microSD breakout | 20.3 × 17.8 × 3 | rim on the chassis, open at the card end |
| Adafruit 367 tactile switches (6 × 6, 5 high) | 6 × 6 × 5 | pockets behind the caps, held in by the back plate |
| Jaycar RE6194 470 µF, lying down | 8 Ø × 12 | two low walls on the chassis |
| Carinya 97 × 20 × 2 mm mending plates × 3 | 97 × 60 × 2 together | pocket in the back plate, taped over |
| Adafruit 2308 Wi-Fi antenna, 100 mm cable | 40 × 8 | its own adhesive, in a shallow recess in the back plate |

The XIAO's component side faces the back plate, so the antenna socket is in reach with the back off
and two pinholes in the back plate line up with RESET and BOOT. Its battery pads face the screen, so
solder those wires before the board goes on the chassis; a window there leaves room for the joints.

The panel's ribbon leaves the middle of the glass's left edge, folds round the chassis and plugs into
the adapter. The adapter's socket is on its logo side, which is why that side faces the back plate.

## Buttons

Each button is a loose cap in a slot in the wall, resting on a 6 × 6 mm tactile switch. The slots and
switch pockets are open towards the back plate: drop in the cap, slide the switch in behind it with
its legs in the two grooves, and the back plate keeps both from coming out. A flange stops the cap
falling out of the front. If a cap sticks, raise `cap_play`; if it rattles, lower it.

The first version used flex tabs cut into the wall. They would have started printing in mid-air, the
switches' legs didn't fit their holders, and by calculation they took about 8–11 N to press.

## Assembly

The full steps, wiring table and a diagram of where everything sits are in the [build plan](../docs/build-plan.md)
(sections "Where each part sits", "Wiring" and "Putting it together"). In short:

1. Four heat-set inserts into the front shell's corner bosses (iron at about 230–240 °C). Try them in
   the fit strip first.
2. Fit and solder everything on the chassis on the bench, with the switches on their wires; test
   before closing.
3. Foam strips round the window, panel face down, then lower the whole chassis onto it. Fold the
   ribbon round the left edge into the adapter.
4. Caps into their slots, then slide the wired switches in behind them.
5. Steel plates into the back plate's pocket, one layer of insulation tape over them, foam square on
   the XIAO post, antenna in its recess with its cable end at the bottom. Plug the antenna in.
6. Four M2 × 6 button-head screws. The insert holes are 5 mm deep, so longer screws bottom out, and
   socket heads stand proud of the 1.4 mm counterbores.

## Weight

| | g |
| --- | --- |
| Printed parts (solid estimate) | ~99 |
| Panel glass + adapter | ~32 |
| Battery | 23 |
| XIAO, microSD board, switches, capacitor, resistors, wire, antenna | ~10 |
| Screws, inserts, foam, tape | ~5 |
| Steel: 3 mending plates (~29 g each, with their holes) | ~87 |
| **Total** | **~255** |

## Measure before printing

The model mixes datasheet sizes, sizes read off product photos and rough measurements. Check these
with calipers:

- XIAO: height of the USB-C shell (`usb_h`), how far it sticks out past the board (`usb_out`), and
  where RESET and BOOT sit (`xiao_btn_y`, `xiao_reset_x`, `xiao_boot_x`).
- DESPI-C02: height of the parts on the side without the logo. There is 1.8 mm for most of them
  (`adapter_gap`) and 3 mm for the coil, which has its own window (`adapter_coil`).
- Panel ribbon: its middle should be about 62.7 mm from the bottom corner of the glass (`fpc_y`), and
  it should reach about 24 mm past the glass (`fpc_len`).
- Tactile switches: total height to the top of the plunger (`sw_depth`) and width across the legs
  (`sw_legs`).
- Battery (`batt`) and 470 µF capacitor (`cap_d`, `cap_l`).

Then print the small pieces before the full case:

1. **Fit strip.** Its holes are 2.8, 3.0, 3.2 and 3.4 mm, marked with one to four notches. Melt a
   spare insert into each and keep the size that goes in straight without the plastic bulging. Set
   `insert_d` to it (3.2 now, for 3.5 mm wide inserts).
2. **One button cap and a slice of the front shell round the two side buttons**, to check that the cap
   slides and the switch fits.
3. **A slice of the bottom edge**, to check the USB-C opening against a real cable.
