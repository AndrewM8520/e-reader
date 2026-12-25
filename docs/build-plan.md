# DIY E-Reader Build Plan

> The plan I worked from, written with Claude as a Claude Doc (started 29 October 2026, last
> updated 25 December) and exported here with personal details removed. It talks to me as "you".
> Where Shelf or the case script have moved on, their code and READMEs are the up-to-date version.

A 5.76" e-ink reader built from separate parts: a Good Display 920x680 panel, a Seeed XIAO ESP32S3 Plus and three buttons, in a weighted teal PETG slab case. It pulls books, a daily news brief and a dashboard (clock, weather, calendar, NAS status) from your NAS. The code, case files and STLs are in this repo.

## Where it's up to

Most parts are here and the case is ready for test prints. The XIAO is the part everything else waits on: Pakronics reopens on 11 January.

| Part of the project | Status |
| --- | --- |
| Parts | Screen, adapter, battery and small parts are here. The XIAO ships from 11 January. The Core order was held up by backordered solder, which is being swapped for store credit so the rest can ship |
| Case | Second version finished on 24 December, STLs ready. Nothing printed yet |
| Shelf, the NAS service | Built and tested. Not on the NAS yet |
| News brief | Built. Paused until Shelf is running |
| Firmware | Not started |

### Next steps

- [ ] Buy the last parts (see Still to buy)
- [ ] Print the fit strip and one button cap, and try the inserts and a cap
- [ ] Measure the parts on the side of the adapter without the logo
- [ ] Put Shelf on the NAS, then turn the news task back on
- [ ] When the XIAO arrives, measure its USB-C height and where RESET and BOOT sit, then print the case

## Decisions so far

Revised 29 October: we dropped touch and the frontlight to get a bigger page from separate parts, which also means more hands-on electronics. The earlier LilyGo 4.7" plan is in the doc's version history.

| Decision | Choice | Why |
| --- | --- | --- |
| Screen | Good Display GDEH0576T81, 5.76", 920x680, black and white | About 1.7x the LilyGo's page area, roughly 200 PPI, 0.3 s page turns. No greys, so pictures are dithered |
| Brain | Seeed XIAO ESP32S3 Plus | AUD 18 in Australia. 8 MB PSRAM, 16 MB flash, LiPo charger built in, 11 standard pins plus small extra pads; we use the 11 pins and, optionally, one pad |
| Touch and frontlight | None | Not available at this size for a sensible price. You read with a lamp |
| Controls | 3 buttons: next (upper) and previous on the right edge, menu on the top edge | Buttons do everything now, so the menu needs its own button |
| Case | Even slab, teal PETG, 114 x 143 x 13.6 mm (modelled in Fusion) | Thinner than the LilyGo version, because the panel is under 1 mm thick |
| Heft | 220–280 g | Three steel mending plates in the back plate do most of the work: about 255 g |
| Charging | USB-C on the XIAO | It charges at 100 mA, so plug it in overnight |
| Firmware | Written from scratch, including the panel driver | You want to write it yourself. The panel is a simple SPI display, so its driver is a few hundred lines |
| Books | Auto-sync from the NAS + upload page on your phone | Shelf is built and on GitHub |
| News | Daily brief written by a scheduled Claude task; a catch-up of only the big stories if you've been away | Topics: tech (robotics, AI, chips first), JDM and cars (new models, AU pricing, industry and EVs), Australia and world, plus Sydney, UFC & Muay Thai and Villa club news when there's something big. About 5 minutes. Task paused until Shelf is running |
| Dashboard | Clock, weather, calendar, NAS status, as a sleep screen and as a mode, toggle in settings | The NAS gathers it all, so the reader makes one request and goes back to sleep |

## How it fits together

Four pieces: your phone adds books, a scheduled Claude task writes the news brief to GitHub each morning, the NAS converts, stores and assembles everything, and the reader downloads only what it needs before going back to sleep.

![System diagram: phone, Claude task and outside data feed the Shelf container on the NAS, which serves the e-reader](images/architecture.png)

Keeping conversion on the NAS is what makes a from-scratch reader realistic. The ESP32-S3 has 8 MB of PSRAM, plenty for one simplified book, but not for parsing messy publisher EPUBs or PDFs.

## Parts list

The parts came to AUD 158.91, plus AUD 25.24 postage and the hardware-store parts. The tools you're keeping add AUD 57.45, not counting solder. Prices are from the order confirmations, GST included.

### Here already

| Part | Qty | From | Price | What it's for |
| --- | --- | --- | --- | --- |
| [5.76" e-paper GDEH0576T81](https://www.aliexpress.com/item/1005008647298918.html) with the DESPI-C02 adapter | 1 | AliExpress, Goodisplay store | $71.99 | The screen, and the board that connects it |
| [Lithium battery 3.7 V 1200 mAh, LB-00238](https://littlebirdelectronics.com.au/products/lithium-ion-polymer-battery-3-7v-1200mah-c4cf766f-b2b7-48ac-b1f7-3ad1f3a1ecc2) | 1 | Little Bird | $19.55 + $8.00 postage | Power. 52 × 34 × 6.2 mm; the case is modelled around it |
| M2 heat-set inserts, 4 mm long × 3.5 mm wide | 4, from a mixed set | AliExpress | $4.17 | Threads for the screws. The set isn't labelled, so use the fit strip to pick a size |
| M2 × 6 mm button-head or pan-head screws | 4, from a pack | AliExpress | $2.15 | Hold the back plate on |
| 0.5 mm double-sided foam tape, 10 mm wide | about 50 cm | AliExpress | $3.86 | Cushions the glass, and the XIAO |
| [470 µF 16 V capacitor, RE6194](https://jaycar.com.au/p/RE6194) | 1 | Jaycar | $0.60 | Steadies the 3.3 V supply when the screen refreshes |
| [100 nF ceramic capacitors, RC5360](https://jaycar.com.au/p/RC5360) | 1 pack | Jaycar | $0.55 | One across the adapter's power pins; a second steadies the battery reading |
| [100 kΩ resistors, RR0620](https://jaycar.com.au/p/RR0620) | 1 pack | Jaycar | $0.85 | Two make the battery-level divider |
| [Carinya 97 × 20 × 2 mm zinc mending plates](https://www.bunnings.com.au/carinya-97-x-20-x-2mm-zinc-plated-mending-plate-4-pack-97-x-20-x-2mm_p0137862) | 4-pack | Bunnings |  | The weight. Three are used; the fourth is a spare |
| DETA black insulation tape, 18 mm × 20 m | 1 | Bunnings |  | Covers the plates so they can't short anything |

### On the way

| Part | Qty | From | Price | What it's for |
| --- | --- | --- | --- | --- |
| [Seeed XIAO ESP32S3 Plus](https://www.pakronics.com.au/products/seeed-studio-xiao-esp32s3-plus-20-gpios-2-4ghz-wifi-ble-5-0-8mb-psram-16mb-flash-esp32-s3-dual-core-battery-charge-supported-ss102010671) | 1 | Pakronics | $18.11 + $10.99 postage | The brain |
| [Pololu microSD breakout, 2597](https://core-electronics.com.au/breakout-board-for-microsd-card.html) | 1 | Core | $8.35 | Holds the card. Its pins come loose, so it fits the 6.6 mm gap behind the screen |
| [Tactile buttons 6 × 6 mm, ADA367](https://core-electronics.com.au/catalog/product/view/sku/ADA367) | 20-pack | Core | $4.90 | Three are used |
| [30 AWG silicone wire, red, ADA2001](https://core-electronics.com.au/catalog/product/view/sku/ADA2001) | 2 m | Core | $1.70 | All the wiring |
| [microSD card, 16 GB](https://core-electronics.com.au/sd-microsd-memory-card-16gb-class-10.html) | 1 | Core | $22.13 | Books |

Core's order also has $6.25 express postage.

### Still to buy

| Part | Qty | Price | Why |
| --- | --- | --- | --- |
| [Adafruit 2308 Wi-Fi antenna](https://core-electronics.com.au/2-4ghz-mini-flexible-wifi-antenna-with-ufl-connector-100mm.html), 40 × 8 mm, 100 mm cable | 1 | $4.60 | The antenna that comes with the XIAO has too short a cable, or may be a rod that doesn't fit |
| [30 AWG silicone wire, black, ADA2003](https://core-electronics.com.au/silicone-cover-stranded-core-wire-2m-30awg-black.html) | 2 m | $1.70 | The wiring needs about 1.8 m by estimate, so one 2 m roll leaves almost nothing spare. Black also marks the ground wires |
| [Solder, 0.71 mm 60/40, 15 g tube, NS3008](https://www.jaycar.com.au/0-71mm-duratech-solder-hobby-tube/p/NS3008) | 2 | $4.70 each | One tube is plenty for this build; the second is for later projects |

### Tools

| Tool | Status |
| --- | --- |
| Soldering station TS1620, flux pen NS3036 | Bought from Jaycar, $39.95 and $17.50 |
| Flush cutters, heat-shrink, heat gun | You have them |
| Multimeter | Needed: battery polarity, and a check for shorts before first power-up |
| Calipers | Needed: measuring the real parts before printing |
| Glue stick | Needed: release layer for the Ender's glass bed |
| Teal PETG | You have it |

## What it looks like

An even-bezel slab smaller than a Kindle Paperwhite in both directions, with next and previous buttons halfway down the right edge and a menu button on the top edge.

![Case concept: front, right side and bottom views of the 114 x 143 x 13.6 mm slab](images/case-concept.png)

The case is **114 × 143 × 13.6 mm**. The panel's glass has a 9.9 mm border on the ribbon side and only 2.6 mm on the other, so the case is wide enough to give both sides the same border and keep the window centred. The spare strip on the right holds the button switches.

The script, STLs and assembly notes are in [`cad/`](../cad/README.md). Nearly every size is one number in the script, so the case can be rebuilt once the real parts are measured. Don't print STLs saved before 24 December; that was the first version.

## Inside the case

Three main printed parts held together by four M2 screws, plus three small button caps, 13.6 mm thick in total. From the screen backwards: the front shell (face, walls and switch holders), 0.5 mm foam, the screen, the chassis (a 1.2 mm plate the screen lies on, with the electronics hanging off its back), then the back plate carrying the steel.

![Exploded side section of the case stack-up](images/case-stackup.png)

The screen is glass: stiff, but it cracks if it flexes. So it lies flat on the printed chassis, with foam between it and the front shell's face. The back plate screws on, so you can open it as often as you need.

### Where each part sits

Everything except the steel and the antenna hangs off the back of the chassis, in low rims that stop it sliding. Positions are as you look at the screen.

| Part | Where | Held by |
| --- | --- | --- |
| Screen | Face down in the front shell, ribbon out of its left edge | A locating ring in the front shell; the chassis presses it onto the foam |
| Chassis | On the back of the screen | Its own legs, which reach the back plate and hold the glass up all over |
| Battery | Top right | A rim, open at the bottom for the leads. The back plate is recessed behind it so it can swell with age |
| Screen adapter (DESPI-C02) | Left, beside where the ribbon wraps round, logo side towards the back plate | A raised rim with a gap for the ribbon |
| microSD board | Right of centre, lower half | A rim, card end facing down |
| XIAO | Bottom centre, USB-C through the bottom wall, metal can towards the back plate | Rails, corner guides and an end stop; a post on the back plate presses it down through a foam pad |
| 470 µF capacitor | Lying on its side, right of the XIAO | Two low walls |
| Buttons | Two inside the right wall, one inside the top wall | Loose caps in slots with the switches behind them; the back plate keeps both in |
| Wi-Fi antenna | On the back plate, upper left, upright | Its own adhesive, in a shallow recess |
| Steel plates | A pocket in the back plate covering the lower half of the case, under the adapter and microSD board | Insulation tape across the top |

![Where each part sits: the chassis from behind, and the inside of the back plate](images/case-layout.png)

The top picture is the case lying face down with the back plate lifted off, so left and right are swapped. The bottom one is the back plate turned over beside it: the three mending plates sit in its pocket, under tape.

### The steel

The mending plates are only there for weight. They aren't structural, and their screw holes don't matter. The back plate has a 97 × 60 × 2 mm pocket on its inside face that takes three of them side by side, flush with the surface. Drop them in, then lay strips of insulation tape across them side by side, overlapping the edge of the pocket. One layer only: the chassis legs leave room for one. The tape stops the zinc-plated steel touching a wire or solder joint, and stops the plates rattling. The pocket covers the lower half of the case and stops 15 mm short of the Wi-Fi antenna. A fourth plate would sit under the battery and leave it no room to swell, so keep it as a spare.

### Weight

| Part | Weight |
| --- | --- |
| Screen glass + adapter | about 32 g |
| Battery | 23 g |
| XIAO, microSD board, buttons, capacitor, resistors, wire, antenna | about 10 g |
| Printed parts: front shell, chassis, back plate, caps | about 99 g |
| Screws, inserts, foam, tape | about 5 g |
| Three mending plates | about 87 g |
| **Total** | **about 255 g** |

That's inside the 220–280 g target. If it feels too heavy once it's together, leave out one plate and tape across the gap so the others can't slide.

## Printing it in PETG

These settings are for your Ender 3 Pro, which is already set up for PETG: Capricorn tubing, an all-metal dual-gear extruder and BLTouch handle it fine. The glass bed is the one thing to watch. If the new printer arrives first, start from its own PETG profile instead, and keep the walls, infill and orientation below.

One thing about heat: PETG holds its shape to about 70–80 °C, but a car dash in a Sydney summer can go past that. The battery and the e-ink panel are the weaker parts anyway, so treat "don't leave it on the dash" as the rule, not the plastic.

**Calibrate in this order** (the dual-gear extruder swap means your e-steps may still be off):

1. E-steps: mark 120 mm of filament, extrude 100 mm, adjust.
2. PID tune the hotend at 240 °C and the bed at 80 °C (`M303`), save with `M500`.
3. Temperature tower, 230–250 °C.
4. Retraction tower.
5. Flow cube (PETG often lands around 95–97 %).
6. Test-fit pieces from the CAD: the fit strip, a screen-window corner, the button section and the USB-C cutout. Small prints before the full case.

**Starting settings** (tune from here):

| Setting | Value | Why |
| --- | --- | --- |
| Nozzle | 235–245 °C (start 240) | Your temp tower picks the final number |
| Bed | 75–80 °C on glass + glue stick | Glue stick is a release layer as much as an adhesive. Let the bed cool fully before removing parts |
| First layer | 0.24 mm at 20 mm/s, Z-offset about 0.02–0.05 mm higher than for PLA | PETG doesn't like being squished; too low and the nozzle drags and clogs |
| Layer height | 0.16–0.20 mm | 0.16 for the bezel, where looks matter |
| Speed | Outer wall 25–30 mm/s, the rest 40–50 mm/s | Slow outer walls give the nice surface |
| Retraction | 4.5–6 mm at 35–40 mm/s (Bowden) | Tune with the retraction tower. Some stringing is normal; a quick heat-gun pass cleans it |
| Part fan | Off for 3 layers, then 30–50 %; 80–100 % on bridges | Too much fan weakens layer bonding |
| Walls | 6 perimeters (about 2.5 mm) | Solid walls give the stiffness and some of the weight |
| Infill | 40 % gyroid, 5 top / 5 bottom layers | Mostly affects bosses and the thicker bezel areas |

**Orientation:** print the front shell face down on the glass so the front comes out smooth and glossy, the back plate outer face down, the chassis flat side down and the button caps flange down. The STLs are saved in their assembled position, so turn each one over in the slicer to match. Nothing needs supports.

**Dry the filament** if it pops, hisses or strings badly: about 65 °C for 4–6 hours in a filament dryer or food dehydrator.

## Wiring

Everything runs to the XIAO. The screen adapter and the microSD board share the clock and data wires, and each has its own select wire. Only the XIAO's 11 standard pins are used, plus one optional pad for the battery level. The Plus's other extra pins are half-size pads tucked between the normal ones and hard to solder by hand, so we leave them alone.

| XIAO pin | GPIO | Connects to | Notes |
| --- | --- | --- | --- |
| 3V3 |  | Adapter pin 1 (3.3V), microSD VDD, 470 µF + |  |
| GND |  | Adapter pin 2, microSD GND, 470 µF −, every button, bottom of the divider |  |
| D8 | 7 | Adapter pin 4 (SCLK) and microSD SCLK | Shared clock |
| D10 | 9 | Adapter pin 3 (SDI) and microSD DI | Shared data out |
| D9 | 8 | microSD DO | Data back from the card |
| D3 | 4 | Adapter pin 5 (CS) | Screen select |
| D6 | 43 | Adapter pin 6 (D/C) |  |
| D4 | 5 | Adapter pin 7 (RES) |  |
| D7 | 44 | Adapter pin 8 (BUSY) |  |
| D5 | 6 | microSD CS | Card select |
| D0 | 1 | Next button | The buttons are on pins that can wake it from deep sleep |
| D1 | 2 | Previous button |  |
| D2 | 3 | Menu button |  |
| Pad between D5 and D6 (back) | 10 | Battery divider midpoint | Optional; fine soldering |
| BAT+ and BAT− pads (back) |  | Battery red and black | Solder these before the board goes on the chassis. Check which wire is + with the multimeter first |

- **Battery level.** BAT+ → 100 kΩ → midpoint → 100 kΩ → GND. Wire the midpoint to the pad between D5 and D6, and add a 100 nF from the midpoint to GND if your pack has a second one. The XIAO reads half the battery voltage (2.1 V when full). The divider draws about 21 µA all the time, which is already in the battery budget. If the pad is too fiddly, leave it off: the reader works, it just can't show battery %.
- **Capacitors.** The 470 µF goes across 3V3 and GND (the leg by the stripe is negative) and lies between two low walls beside the XIAO. Bend its legs over and sleeve them in heat-shrink. The 100 nF goes straight across the adapter's pins 1 and 2. Together they cover the current spikes when the screen refreshes or Wi-Fi transmits.
- **Buttons.** A 6 mm button has four legs in two joined pairs. Use two diagonally opposite legs: one to its XIAO pin, the other to GND.
- **Adapter switch.** The DESPI-C02 has a small switch marked 0.47 and 3. Start on 0.47; if the picture looks faint or washed out, try 3. Good Display doesn't say which this panel wants.
- **Wires.** Cut each about 15 mm longer than the straight distance between its two parts on the printed chassis, and run them flat against the chassis so the back plate can't pinch them.

## Putting it together

1. **Print** the fit strip first, then one button cap and slices of the front shell round the buttons and the USB-C opening. When those fit, print the front shell face down, the chassis flat side down, the back plate outer face down and three button caps, flange down. No supports (settings under Printing it in PETG).
2. **Inserts.** Try your inserts in the fit strip (2.8, 3.0, 3.2 and 3.4 mm holes, marked with one to four notches). If 3.2 mm isn't the best, change `insert_d` in the script before printing the front shell. Set the station to about 230–240 °C, sit an M2 insert on the tip and let it sink slowly and straight into each corner boss of the front shell until flush. Let them cool.
3. **Prepare the parts.** Clip the adapter's header pins to about 3 mm past the edge of the board and set its switch to 0.47. Clip the button legs to about 2 mm. Cut the battery's plug off one wire at a time, never both together, so the cutters can't short it.
4. **Solder** from the Wiring table, with the parts in their places on the printed chassis so the lengths come out right. Leave the three switches on wires long enough to reach their pockets. Do the XIAO's back pads (battery and divider) first, while nothing else is attached. Flux every joint, and heat-shrink any joint that isn't on a board.
5. **Test before closing.** With the multimeter, check 3V3 isn't shorted to GND. Then plug in USB-C and run the bench test (Build order, phase 3): the screen draws, the buttons respond and the card reads.
6. **Screen.** Unplug the ribbon from the adapter first. Stick strips of the 0.5 mm foam on the inside of the front shell's face, around the window but not over it. Lay the screen face down in its ring, ribbon towards the left edge.
7. **Chassis.** Lower the whole chassis, electronics and all, onto the back of the screen; the USB-C drops into its slot in the bottom wall. Fold the ribbon gently round the chassis' left edge (a curve, not a crease) into the adapter's connector and close the latch. It should go in without pulling; stop if it doesn't.
8. **Buttons.** Drop a cap into each slot, flange inside the wall. Slide a switch in behind it, plunger towards the cap, its legs in the two grooves. Press each one: it should click and spring back.
9. **Back plate.** Three plates into the pocket, one layer of insulation tape over them, a small square of foam tape on the XIAO post. Stick the antenna in its recess with the cable end at the bottom, and press its plug onto the XIAO.
10. **Close.** Fit the back plate (its lip goes inside the walls), check no wire is pinched under a leg, then four M2 × 6 screws, snug but not tight. Weigh it, then charge it overnight.

## Firmware plan

We write all of it, including the panel driver. This panel takes commands over SPI through a Solomon controller (Good Display lists SSD2677; one reseller says SSD1677), so the driver is a few hundred lines rather than the weeks a parallel e-ink driver would take. The [AllanBinder/ereader](https://github.com/AllanBinder/ereader) project drives this exact panel under the Apache-2.0 licence, so it's a reference if we get stuck.

**Toolchain:** PlatformIO in VS Code with the Arduino-ESP32 framework.

**Code layout** (lower layers never call upper ones):

- `hal/` — panel driver (init, full refresh, 0.3 s partial refresh, panel sleep), buttons (debounce, long press, wake), battery level through the resistor divider, SD card.
- `gfx/` — a 1-bit framebuffer (920x680 is 78 KB), bitmap fonts generated from TTF files on your PC and tuned for crisp black and white, word wrap and justification, drawing pre-dithered images.
- `epub/` — unzip, read the OPF for chapter order, parse the simplified chapters, paginate, cache page offsets on the SD card per font size.
- `ui/` — library, reading view, menu, settings, news, dashboard.
- `net/` — Wi-Fi setup page on first boot, sync with Shelf, firmware updates from the NAS.
- `power/` — the sleep policy below.

**Three-button controls:**

| Where | Next (upper) | Previous (lower) | Menu (top edge) |
| --- | --- | --- | --- |
| Reading | Next page; hold for next chapter | Previous page; hold for previous chapter | Open the menu |
| Menus and library | Move down | Move up | Select; hold to go back |
| Asleep | Wake | Wake | Wake |

**Refresh rules:** fast partial refresh for page turns, a full refresh every 10 pages (a setting) to clear ghosting.

**Power policy:** light sleep between page turns, which keeps the book in memory. After a few idle minutes it draws the sleep screen and deep-sleeps; any button wakes it. In dashboard mode a timer wakes it every 30 minutes to redraw.

**Rough battery budget** (1200 mAh, to be replaced with measured numbers): an hour of reading a day is about 3 mAh, dashboard refreshes about 8 mAh a day, and deep sleep (69 µA on the XIAO plus 21 µA through the battery divider) about 2.2 mAh a day. That's roughly 13 mAh a day, so 2–3 months a charge, and longer with the dashboard off. No frontlight helps a lot here.

## NAS service: books and dashboard feed

A small Python web app (FastAPI) in a Docker container on the TrueNAS box. Working name: Shelf. It does all the heavy work so the reader only ever downloads clean, small files.

**Upload page (phone-friendly):**

- Pick a file from your phone, or paste a link.
- Shows the library with covers, which book is on the reader, and how far through you are (the reader reports progress back).
- Settings for the dashboard: weather location, which calendar, which NAS stats to show.

**Conversion pipeline** (runs on the NAS when something is added):

1. Anything that isn't EPUB (MOBI, AZW3, DOCX, TXT, HTML, text-based PDF) goes through Calibre's `ebook-convert`.
2. Web pages and online stories: a link is fetched, the article text extracted and packaged as an EPUB.
3. Every EPUB is then simplified for the reader: publisher CSS and embedded fonts stripped, images dithered to 1-bit to fit the 680x920 screen, cover extracted.

This works for books that aren't copy-protected: public domain (Project Gutenberg, Standard Ebooks), DRM-free purchases, your own documents. It won't strip DRM from Kindle or Kobo store books.

**API the reader talks to** (home network only, with a simple token):

| Call | What it does |
| --- | --- |
| `GET /api/library` | List of books with an ID, title, author, size and hash |
| `GET /api/books/{id}.epub` | Download one simplified book |
| `POST /api/progress` | Reader reports book and position |
| `GET /api/dashboard` | One small JSON with everything the dashboard draws |
| `GET /api/firmware` | Latest firmware build, for updates over Wi-Fi |

**Sync:** when you press Sync in the menu, or on a dashboard wake while charging, the reader compares hashes with the library list, downloads anything new and (if you allow it) deletes books you removed on the NAS.

**Dashboard feed** is assembled on the NAS so the reader does one request and goes back to sleep:

- Weather from Open-Meteo (free, no API key).
- Calendar from your Google Calendar's private iCal link.
- NAS status from the TrueNAS API: pool health, space used, disk temperatures, which apps are up.
- Current time, which also keeps the reader's clock right.

**News brief** (built and on GitHub):

- A scheduled Claude task runs every morning at 4:30, once it's turned back on. It searches your topics (listed in the Decisions table), scores each story's importance from 1 to 5, and saves the day's brief to the `news` branch of the GitHub repo. Its topics and tone live in the task's own prompt; the JSON format Shelf reads is in [`news-brief/FORMAT.md`](../news-brief/FORMAT.md).
- Shelf checks GitHub every 30 minutes with a read-only key and builds a News book that always sits at the top of the library.
- If you read it yesterday or today, it's just the latest brief (8–12 stories, grouped by topic). If you've been away, it opens with **Since you last read**: only the 4s and 5s from the briefs you missed, each story once, at most 12, then today's brief.
- Opening it on the reader marks it read. The web page has a News view too, which doesn't.

**Aston Villa** (built and on GitHub): Shelf reads ESPN's public football data once an hour, plus about 2 and 2.5 hours after each kick-off, so a score appears soon after full time. It shows Villa's last competitive result (score, opponent, competition and round, home or away, scorers) and league position with the gap to 4th, on the dashboard and at the top of the News book. Friendlies are skipped. Checking more or less often doesn't change how much memory Shelf uses.

## Screens

The reading screen shows only the page, with a thin header and footer. Everything else is one press of the menu button away.

![Wireframes of the reading, library, news and dashboard screens](images/screens.png)

The menu holds font size, sync, chapters and settings. Settings is where the dashboard toggle, refresh interval, sleep timeout and button direction live. With no touch, the selection is always shown as an outline that the next and previous buttons move.

## Build order

Phases 1 and 2 can start now, while the XIAO is on its way. Each phase ends with a check before moving on.

1. **Prep.** Buy what's left in the Parts list. Run the PETG calibration list. Put Shelf on the NAS using its README, including the news token, then turn the news task back on.
   - Check: a book uploaded from your phone appears in the library, and the first morning brief shows up on the News card.
2. **Case.** Print the test pieces, then measure the real parts as they arrive and adjust the numbers in the script. Print the full case once the XIAO has been measured.
   - Check: panel sits flat without pressure, buttons click cleanly, USB-C plugs in fully.
3. **Bench bring-up.** Solder the final wiring with the parts laid out on the printed chassis (see Wiring). No breadboard: the battery pads and trimmed pins are soldered directly. Get the panel showing a test pattern, then a full and a partial refresh. Read the battery level. Measure deep-sleep current with a multimeter in series with the battery.
   - Check: panel draws reliably, buttons wake the board, and we have real numbers for sleep current and weight.
4. **Firmware MVP.** Plain text from the SD card, page turns on the buttons, menu, sleep and wake.
   - Check: you can comfortably read a TXT book for an evening.
5. **EPUB engine.** Unzip, parse, paginate, fonts, saved progress, dithered images.
   - Check: 5 test books open correctly, including one large book with images.
6. **NAS sync and news.** Reader pulls the library and the News book, reports progress.
   - Check: upload on your phone, press Sync, the book is there; after two days away the News book opens with the catch-up.
7. **Dashboard.** NAS feed, dashboard screen, timer wake, the settings toggle.
   - Check: it runs as a sleep screen for 3 days, and battery drain matches the budget.
8. **Final build.** Follow Putting it together from the Screen step on: screen, chassis and electronics in, plates and tape in the back plate, four screws. Fuzzy-skin back if you want it.
   - Check: weight lands in 220–280 g and nothing rattles.

## Risks and open questions

| Risk | What we do |
| --- | --- |
| Panel damaged by power sag or a wiring mistake | Fit the 470 µF + 100 nF capacitors before first power-up (see Wiring), check wiring with a multimeter before plugging in, and keep the panel's ribbon from being bent sharply |
| Controller is SSD2677 vs SSD1677 (listings disagree) | Check the datasheet that ships with it. The AllanBinder/ereader driver works with this exact panel either way |
| Black and white only: pictures and covers look rough | Shelf dithers images on the NAS, which looks like newspaper print. Fine for text-first reading |
| Slow 100 mA charging on the XIAO | About 12 hours for 1200 mAh, so charge overnight. A 500 mA charger board can be added later if it annoys you |
| Writing the panel driver and EPUB engine takes longer than expected | The biggest time sinks. Phase 4 already gives you a working TXT reader, and the NAS can convert books to plain text in the meantime |
| News task misses a day or writes a weak brief | Shelf shows the latest brief it has and lists sync errors on the News card. Edit the task's prompt to tune it |
| Steel near the antenna weakens Wi-Fi | The antenna sits on the back plate, 15 mm above the steel and 23 mm from the battery. If the signal is weak, take out the top plate first |
| The XIAO Plus's extra pins are tiny half-pads | Only one is used, for the battery level, and it's optional. Everything else is on the 11 standard pins. |
| The tall parts on the adapter's underside don't clear the screen | Measure them: there is 1.8 mm for most and 3 mm for the coil, which has its own window in the chassis. `adapter_gap` changes it |
| The ribbon doesn't reach the adapter | Dry-fit the panel, chassis and adapter before soldering. `adapter_x` moves the adapter closer |
| Real parts differ from their listed sizes | Nearly every size is one number in build\_case.py. Measure the XIAO's USB-C height, the buttons, the adapter and the battery, then re-run the script before printing. |

Answered so far:

- [x] PETG colour: teal, from the roll you already have. Bezel and back can be reprinted in other colours later.
- [x] Next page on the upper button, previous on the lower (still changeable in settings).
- [x] Hardware: switched to the 5.76" Good Display panel with buttons, LilyGo not ordered.
- [x] News: scheduled Claude task, topics engineering/tech/AI, JDM and cars, Australia and world.
- [x] Weight: three Carinya 97 × 20 × 2 mm mending plates in a pocket in the back plate, under insulation tape.
- [x] microSD board: Pololu 2597 instead of the Makerverse, whose pre-soldered pins are too tall.
- [x] Buttons: three separate printed caps, held in by the back plate.

## Sources

- [Muon Sortes: Build a $40 WiFi e-reader that fetches its own news brief](https://muonsortes.com/build-a-wifi-ereader): the cheaper build this version follows (panel, adapter, capacitors, scheduled news brief)
- [AllanBinder/ereader on GitHub](https://github.com/AllanBinder/ereader): firmware for this exact panel, Apache-2.0; controller, partial refresh, news fetch
- [Good Display GDEH0576T81 at buy-lcd.com](https://buy-lcd.com/products/gdeh0576t81): price, outline 125.4 x 99.5 x 0.9 mm, active area, 0.3 s partial refresh
- [Evelta: GDEH0576T81](https://evelta.com/5-76-inch-920x680-e-ink-carta-hd-screen-e-paper-display-black-and-white) and [Eckstein: GDEH0576T81](https://eckstein-shop.de/good-display-5-76-inch-e-ink-carta-hd-screen-gdeh0576t81): other stockists; adapter sold separately
- [Good Display DESPI-C02 adapter](https://en.buyepaper.com/products/development-kit-connection-adapter-board-for-eaper-display-demo-kit): USD 6.99, 24-pin, 3.3 V
- [Pakronics: Seeed XIAO ESP32S3 Plus](https://www.pakronics.com.au/products/seeed-studio-xiao-esp32s3-plus-20-gpios-2-4ghz-wifi-ble-5-0-8mb-psram-16mb-flash-esp32-s3-dual-core-battery-charge-supported-ss102010671): AUD 18.11, 8 MB PSRAM, 16 MB flash, 100 mA charging, 69 µA deep sleep
- [Waveshare 6inch HD e-Paper HAT wiki](https://www.waveshare.com/wiki/6inch_HD_e-Paper_HAT) and [RobotShop listing](https://uk.robotshop.com/products/waveshare-14481072-high-definition-6-e-ink-display-hat-for-raspberry-pi): the true 6" option we ruled out (5 V, 0.3 W standby, about AUD 200)
- [epdiy V7 on Tindie](https://www.tindie.com/products/fasani/epdiy-v7-816-bit-parallel-epaper-controller/): parallel e-ink driver, sold out, no 6" support
- [Little Bird: Waveshare 10.3" e-ink HAT](https://littlebirdelectronics.com.au/products/1872x1404-10-3inch-flexible-e-ink-display-hat-for-raspberry-pi.md): about AUD 400
- [LilyGo T5 E-Paper S3 Pro wiki](https://wiki.lilygo.cc/get_started/en/E-Paper/T5-E-Paper-S3-Pro/T5-E-Paper-S3-Pro.html) and [Tindie listing](https://www.tindie.com/products/lilygo/lilygo-t5-e-paper-s3-pro-lite/): the earlier 4.7" plan
- [Soldered Inkplate 6FLICK](https://soldered.com/products/inkplate-6flick): the 6" touch option ruled out on price
- [Hackaday.io: sourcing a 6" touchscreen](https://hackaday.io/project/192366/log/223059): why 6" touch overlays are hard to find
- [TrueNAS 25.10 API docs](https://www.truenas.com/docs/scale/25.10/api/) and [managing users and API keys](https://www.truenas.com/docs/scale/25.10/scaletutorials/credentials/manageusers/): for the NAS status feed
- [Seeed: XIAO ESP32S3 Plus](https://www.seeedstudio.com/Seeed-Studio-XIAO-ESP32S3-Plus-p-6361.html) and [espboards.dev pinout](https://www.espboards.dev/esp32/xiao-esp32s3-plus/): the extra pins are 1.27 mm half-pads between the standard ones
- [Seeed forum: ADC\_BAT on GPIO10?](https://forum.seeedstudio.com/t/xiao-esp32s3-plus-adc-bat-on-gpio10/291965): no battery divider on the board, so we add our own; 100 nF steadies the reading
- [DESPI-C02 schematic](https://aws.robu.in/wp-content/uploads/2023/06/DESPI-C02_SCH-V1.025e8.pdf): 8-pin order 3.3V, GND, SDI, SCLK, CS, D/C, RES, BUSY; the 0.47 / 3 Ω switch
- [Core: Pololu microSD breakout 2597](https://core-electronics.com.au/breakout-board-for-microsd-card.html): 20.3 × 17.8 × 3 mm, 3.3 V, pins supplied loose
- [Little Bird: Lithium Ion Polymer Battery 3.7 V 1200 mAh, LB-00238](https://littlebirdelectronics.com.au/products/lithium-ion-polymer-battery-3-7v-1200mah-c4cf766f-b2b7-48ac-b1f7-3ad1f3a1ecc2): 34 × 52 × 6.2 mm, 23 g, JST-PH plug, protection built in
- [Bunnings: Carinya 97 × 20 × 2 mm mending plates](https://www.bunnings.com.au/carinya-97-x-20-x-2mm-zinc-plated-mending-plate-4-pack-97-x-20-x-2mm_p0137862)
- [Core: Adafruit 2308 Wi-Fi antenna](https://core-electronics.com.au/2-4ghz-mini-flexible-wifi-antenna-with-ufl-connector-100mm.html): 100 mm cable, u.FL plug
