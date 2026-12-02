# Bill of materials

!!! user "In plain words"
    Everything needed to build the rig, part by part: what it is, what it does, how many, where to buy it and what
    it cost. Each subsystem can be downloaded as a spreadsheet (CSV, opens in Excel or Google Sheets).

- **Status** tells you how sure the entry is:
    - ✅ **confirmed**: in the lab's purchase records or confirmed by the operator;
    - 🏷️ **lab stock**: on the rig but bought earlier with no record, so the price is today's list price;
    - ❓ **inferred, confirm** / **not recorded**: needed by the design (for example screws), but the exact part
      is not recorded yet.
- **Unit price** is labelled *paid* (what the lab paid, historical), *list* (vendor price on 2026-12-01) or *est.*
  (a typical price). None of them is a quote.
- Parts the lab makes itself (printed or laser-cut) have no price; their files are under
  [Fabrication files](#fabrication-files).

## Summary and downloads

<!-- BOM:summary -->
| Subsystem | Items | Known cost | Items without a price | To confirm | Download |
|---|---|---|---|---|---|
| [Arena](#arena) | 9 | $216.39 | 2 | 0 | [CSV](../assets/hardware/bom/bom_arena.csv) |
| [IR backlight](#ir-backlight) | 4 | $187.44 | 0 | 0 | [CSV](../assets/hardware/bom/bom_ir_backlight.csv) |
| [LED ring and LED server](#led-ring) | 9 | $181.38 | 2 | 0 | [CSV](../assets/hardware/bom/bom_led_ring.csv) |
| [Camera](#camera) | 6 | $1,886.50 | 1 | 0 | [CSV](../assets/hardware/bom/bom_camera.csv) |
| [Camera mount](#camera-mount) | 9 | $608.86 | 1 | 0 | [CSV](../assets/hardware/bom/bom_camera_mount.csv) |
| [Projector and projector mount](#projector) | 12 | $1,317.57 | 4 | 0 | [CSV](../assets/hardware/bom/bom_projector.csv) |
| [Filters](#filters) | 6 | $318.00 | 3 | 0 | [CSV](../assets/hardware/bom/bom_filters.csv) |
| [Cage and breadboard](#cage) | 8 | $758.61 | 3 | 1 | [CSV](../assets/hardware/bom/bom_cage.csv) |
| [Consumables and spares](#consumables) | 2 | $177.35 | 0 | 0 | [CSV](../assets/hardware/bom/bom_consumables.csv) |
| **Whole rig** | **65** | **$5,652.10** | 16 | 1 | [CSV](../assets/hardware/bom/bom_full.csv) |
<!-- /BOM:summary -->

The master list, one row per item, is [rig_bom.csv](../assets/hardware/bom/rig_bom.csv). The per-subsystem files and
`bom_full.csv` are generated from it and add extended prices and subtotals.

## Arena {#arena}

The [V2 simple arena](arena.md): machined plate, glass, printed Body, laser-cut LED Base.

<!-- BOM:arena -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **Arena Plate (V2 simple plate)**: the arena: 2.5 mm deep dish, Ø 150 rim, flies walk on its floor<br><small>2 ordered ($261.44); ±0.25 mm, Ra 3.2 µm, standard finish; drawing in fabrication/</small> | 1 | Xometry (CNC machining)<br>[Delrin 150, white; Arena Plate.step](../assets/hardware/fabrication/arena_plate_v2_drawing.svg) | $130.72<br><small>paid</small> | ✅ confirmed |
| **Borosilicate glass square 7" × 7" × 1/8"**: lid over the dish (2.5 mm fly space under it)<br><small>Ø 3 mm hole near one edge (as in the CAD), drilled in-house very slowly with mineral oil cooling</small> | 1 | McMaster-Carr<br>[8476K17](https://www.mcmaster.com/8476K17/) | $24.99<br><small>paid</small> | ✅ confirmed |
| **Body**: printed housing; plate + glass slide into its 9.9 mm slot<br><small>PLA, 0.43 kg (CAD); stands on 4 × Ø 15 mm feet over the LED Base</small> | 1 | made in-house (3D print)<br>CAD part 'Body' | — | ✅ confirmed |
| **LED Base**: 5 mm acrylic base under the Body; carries the IR LED strip<br><small>cut from the sheet below; 243.6 × 192.8 mm</small> | 1 | made in-house (laser cut)<br>[fabrication/led_base_lasercut.ai](../assets/hardware/fabrication/led_base_lasercut.ai) | — | ✅ confirmed |
| **White cast acrylic sheet 3/16" (≈ 5 mm) × 12" × 48"**: stock for the LED Base<br><small>the rig's base is white acrylic; CAD thickness 5.0 mm; one sheet makes several bases</small> | 1 sheet | Zoro (Zoro Select)<br>[PS-CACC-101](https://www.zoro.com/zoro-select-white-cast-acrylic-acrylic-sheet-48-l-x-12-w-x-316-thick-ps-cacc-101/i/G4376035/) | $40.29<br><small>list</small> | 🏷️ lab stock |
| **Plasti Dip multi-purpose rubber coating, aerosol, white, 11 oz**: coating sprayed on the arena floor (coating edge ≈ r 72.6 mm)<br><small>3 bought</small> | 1 can | Amazon<br>[B00K1LXVJK](https://www.amazon.com/dp/B00K1LXVJK) | $17.99<br><small>paid</small> | ✅ confirmed |
| **Socket cap screw #8-32 × 1-3/4"**: LED Base + Body down through the breadboard (stack: base 5 + Body 15 + breadboard 12.7 mm)<br><small>#8-32 confirmed (operator); length computed from the CAD: 1-1/2" leaves < 1 mm past the nut. The 9" × 7" hole pattern lands on the breadboard's 1" grid</small> | 4 | McMaster-Carr / lab stock<br>[link](https://www.mcmaster.com/products/screws/socket-head-screws~/thread-size~8-32/) | $0.40<br><small>est.</small> | ✅ confirmed |
| **Fender washer #8 (wide, ≈ 1" OD)**: under the nut, below the breadboard<br><small>operator: "a wide washer and a nut"</small> | 4 | McMaster-Carr / lab stock<br>[link](https://www.mcmaster.com/products/fender-washers/) | $0.15<br><small>est.</small> | ✅ confirmed |
| **Hex nut #8-32**: holds the arena screws under the breadboard | 4 | McMaster-Carr / lab stock<br>[link](https://www.mcmaster.com/products/hex-nuts/thread-size~8-32/) | $0.05<br><small>est.</small> | ✅ confirmed |

Subtotal (known prices): **$216.39** (+ 2 items without a price).
<!-- /BOM:arena -->

## IR backlight {#ir-backlight}

An 850 nm LED strip stuck on the LED Base, under the arena; the software switches its power with the smart plug.

<!-- BOM:ir_backlight -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **850 nm IR LED strip, 5 m reel (12 V, 14 W/m)**: IR backlight: stuck on the top face of the LED Base<br><small>2 reels bought; 16 strips × 175 mm (7 cut segments of 25 mm) = 2.8 m on the base; strip 10 mm wide, 120 LEDs/m</small> | 1 reel | Waveform Lighting<br>[7041.850.5M](https://store.waveformlighting.com/products/infrared-850-nm-ir-led-strip-light?variant=13726854578278) | $139.00<br><small>paid</small> | ✅ confirmed |
| **LED strip dimmer, DC 12/24 V, with DC jack adapters**: sets the backlight brightness<br><small>listed at 2 A max; the 2.8 m on the base draws ≈ 3.3 A at full brightness (14 W/m), so the dimmer runs above its rating if turned fully up</small> | 1 | Amazon (Maxmoral)<br>[B07KW46MFZ](https://www.amazon.com/dp/B07KW46MFZ) | $7.99<br><small>paid</small> | ✅ confirmed |
| **12 V 5 A (60 W) AC/DC adapter, 5.5 × 2.1 mm barrel**: powers strip + dimmer<br><small>sizing: 2.8 m × 14 W/m = 39 W = 3.3 A at 12 V; the rig uses a lab adapter one size above the load (5 A)</small> | 1 | Adafruit (any equivalent)<br>[352](https://www.adafruit.com/products/352) | $24.95<br><small>list</small> | 🏷️ lab stock |
| **Kasa smart Wi-Fi plug (TP-Link)**: switches the backlight supply on/off from the software<br><small>hardware.ir_backlight in config.yaml</small> | 1 | Amazon<br>[B079B7SHD8](https://www.amazon.com/dp/B079B7SHD8) | $15.50<br><small>paid</small> | ✅ confirmed |

Subtotal (known prices): **$187.44**.
<!-- /BOM:ir_backlight -->

## LED ring and LED server {#led-ring}

Two WS2812B matrices around the arena, driven by a Raspberry Pi (`flyprojection-server`). The software keeps them
black.

<!-- BOM:led_ring -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **WS2812B 8 × 32 flexible LED matrix**: LED ring around the arena (2 halves), kept black by the software<br><small>64 × 8 LEDs total = hardware.led_panel rows/cols</small> | 2 | Amazon (WESIRI)<br>[B07P5TSKX8](https://www.amazon.com/dp/B07P5TSKX8) | $31.98<br><small>paid</small> | ✅ confirmed |
| **3-pin JST SM connector pairs**: LED matrix wiring | 1 pack | Amazon (WESIRI)<br>[B0BW777LBK](https://www.amazon.com/dp/B0BW777LBK) | $6.99<br><small>paid</small> | ✅ confirmed |
| **Led Array Support**: printed cylinder carrying the two LED matrices<br><small>PLA, 0.40 kg (CAD)</small> | 1 | made in-house (3D print)<br>CAD part 'Led Array Support' | — | ✅ confirmed |
| **Led Array Cap**: printed top ring of the LED cylinder<br><small>material not set in the CAD</small> | 1 | made in-house (3D print)<br>CAD part 'Led Array Cap' | — | ✅ confirmed |
| **Raspberry Pi 4 Model B, 2 GB (minimum)**: LED panel server (flyprojection-server)<br><small>the rig has an 8 GB Pi 4 running headless (overkill); 2 GB is enough for the LED server</small> | 1 | lab stock<br>[SC0193 (2 GB)](https://www.pishop.us/product/raspberry-pi-4-model-b-2gb/) | $67.50<br><small>list</small> | 🏷️ lab stock |
| **Raspberry Pi 4 case with heatsink**: case for the Pi | 1 | Amazon (Miuzei)<br>[B0C1NJP77D](https://www.amazon.com/dp/B0C1NJP77D) | $9.99<br><small>paid</small> | ✅ confirmed |
| **CanaKit 3.5 A USB-C power supply**: Pi power<br><small>2 bought</small> | 1 | Amazon (CanaKit)<br>[B07TYQRXTK](https://www.amazon.com/dp/B07TYQRXTK) | $9.99<br><small>paid</small> | ✅ confirmed |
| **microSD card 16 GB (minimum)**: Pi operating system<br><small>the rig has a 64 GB card (overkill)</small> | 1 | lab stock<br>SanDisk Ultra 16 GB or similar | $8.00<br><small>est.</small> | 🏷️ lab stock |
| **5 V 4 A (20 W) AC/DC adapter, 5.5 × 2.1 mm barrel**: LED power (512 LEDs; up to ≈ 31 A at full white)<br><small>lab adapter one size above the load. The software keeps the LEDs black (≈ 1 mA idle per LED = 0.5 A); full white would need ≈ 31 A, so a lit-LED experiment needs a bigger supply</small> | 1 | Adafruit (any equivalent)<br>[1466](https://www.adafruit.com/products/1466) | $14.95<br><small>est.</small> | 🏷️ lab stock |

Subtotal (known prices): **$181.38** (+ 2 items without a price).
<!-- /BOM:led_ring -->

## Camera {#camera}

The [camera](camera.md) that films the flies, its lens, heat sink, power supply and network cable.

<!-- BOM:camera -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **Basler ace 2 a2A2448-105g5m (mono, 5GigE)**: films the arena in IR | 1 | Edmund Optics<br>[#28-599](https://www.edmundoptics.com/p/basler-ac2-a2a2448-105g5mbas-monochrome-5gige-camera/51956/) | $1,179.00<br><small>paid</small> | ✅ confirmed |
| **Kowa LM25SC 25 mm lens**: camera lens | 1 | Machine Vision Store<br>[LSKA322](https://machinevisionstore.com/catalog/details/1245) | $607.00<br><small>paid</small> | ✅ confirmed |
| **Basler heat sink for ace 2**: cools the camera; also its mounting point on the XT34HP clamp<br><small>3 bought; ships with 3 × M3 × 5 screws to the camera</small> | 1 | Basler<br>[2200000998](https://www.baslerweb.com/en-us/shop/heat-sink-for-ace-2/) | $12.50<br><small>paid</small> | ✅ confirmed |
| **ace 2 GigE power supply, M8 6-pin**: camera power | 1 | Edmund Optics<br>[#16-644](https://www.edmundoptics.com/p/ace2-gige-power-supply-m8-6pin/44090/) | $59.00<br><small>paid</small> | ✅ confirmed |
| **GigE Cat6 SSTP cable, 20 m**: camera → PC | 1 | Edmund Optics<br>[#68-472](https://www.edmundoptics.com/p/cable-gige-cat-6-sstp-20m/23103/) | $29.00<br><small>paid</small> | ✅ confirmed |
| **Socket cap screw 1/4"-20 (length to suit)**: camera heat sink → XT34HP clamp<br><small>operator: 1/4"-20 screw</small> | 1 | lab stock | — | ✅ confirmed |

Subtotal (known prices): **$1,886.50** (+ 1 item without a price).
<!-- /BOM:camera -->

## Camera mount {#camera-mount}

The [FreeTranslate3D camera mount](mounting.md): Thorlabs 34 mm dovetail rails hung from the cage uprights.

<!-- BOM:camera_mount -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **BA2R mounting base**: the four '34mm Mount' feet: rail ends → cage uprights | 4 | Thorlabs<br>[BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | $21.86<br><small>paid</small> | ✅ confirmed |
| **XT34RL2 34 mm rail, 2 m**: cut to 3 × 387 mm: two side rails + one cross rail | 1 | Thorlabs<br>[XT34RL2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RL2) | $70.09<br><small>paid</small> | ✅ confirmed |
| **XT34RA2 right-angle bracket**: cross rail → side rails | 2 | Thorlabs<br>[XT34RA2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RA2) | $30.60<br><small>paid</small> | ✅ confirmed |
| **XT34C2 double dovetail clamp**: 'Dovetail Clamp' sliders on the rails<br><small>6 bought</small> | 4 | Thorlabs<br>[XT34C2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34C2) | $22.93<br><small>paid</small> | ✅ confirmed |
| **XT34RD double dovetail rotation clamp**: vertical rail → cross rail | 1 | Thorlabs<br>[XT34RD](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RD) | $155.62<br><small>paid</small> | ✅ confirmed |
| **XT34DP-500 double dovetail rail**: vertical camera rail (cut to 254 mm) | 1 | Thorlabs<br>[XT34DP-500](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34DP-500) | $52.56<br><small>paid</small> | ✅ confirmed |
| **XT34HP dovetail mounting clamp**: camera (heat sink) → vertical rail | 1 | Thorlabs<br>[XT34HP](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34HP) | $62.67<br><small>paid</small> | ✅ confirmed |
| **SH6M10LP M6 low-profile channel screws (pack of 100)**: BA2R bases → XE25 uprights (2 per base)<br><small>8 used here; the rest are spares</small> | 1 pack | Thorlabs<br>[SH6M10LP](https://www.thorlabs.com/thorproduct.cfm?partnumber=SH6M10LP) | $27.56<br><small>paid</small> | ✅ confirmed |
| **Socket cap screw M3 × 8**: XT34RL2 rail ends → BA2R (4 per end, ends tapped M3)<br><small>operator: M3 screws into tapped holes; count (4 per end) from the CAD</small> | 16 | lab stock | — | ✅ confirmed |

Subtotal (known prices): **$608.86** (+ 1 item without a price).
<!-- /BOM:camera_mount -->

## Projector and projector mount {#projector}

The [projector](projector.md), its power and video cables, and the posts and clamps that hold it above the arena.

<!-- BOM:projector -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **TI DLP LightCrafter 4500 evaluation module**: draws the stimulus (1280 × 800, 59.81 Hz)<br><small>TI page: https://www.ti.com/tool/DLPLCR4500EVM</small> | 1 | EKB Technologies<br>[DLPCR4500EVM](https://www.ekbtechnologies.com/e-store/dlp-lightcrafter-4500?options=poi-5cb86ca0420bb%2Cpoi-5cb86ca026051%2Cpoi-66584500d8858) | $1,143.90<br><small>paid</small> | ✅ confirmed |
| **AC adapter 12 V 5 A**: projector power | 1 | EKB Technologies<br>AC-12V5AINTL | $34.90<br><small>paid</small> | ✅ confirmed |
| **Fan control module**: projector fan control<br><small>price included in the EKB order</small> | 1 | EKB Technologies<br>bought with the projector | — | ✅ confirmed |
| **USB cable**: TI configuration GUI (not used by FlyCLOPS-Zero)<br><small>part number as recorded by EKB</small> | 1 | EKB Technologies<br>CAB-USBm- | $10.00<br><small>paid</small> | ✅ confirmed |
| **DisplayPort → HDMI adapter (male → female)**: PC DP-1 output → HDMI cable<br><small>4 bought</small> | 1 | Amazon (Benfei)<br>[B017Q8ZVWK](https://www.amazon.com/dp/B017Q8ZVWK) | $6.78<br><small>paid</small> | ✅ confirmed |
| **Mini-HDMI → HDMI cable, 6 ft**: HDMI → projector Mini HDMI input<br><small>3 bought</small> | 1 | Amazon Basics<br>[B014I8UEGY](https://www.amazon.com/dp/B014I8UEGY) | $8.79<br><small>paid</small> | ✅ confirmed |
| **TR12 Ø1/2" post, 12"**: vertical projector posts | 2 | Thorlabs<br>[TR12](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR12) | $13.70<br><small>list</small> | 🏷️ lab stock |
| **TR3 Ø1/2" post, 3"**: short cross posts holding the projector<br><small>also sold as TR3-P5 (5-pack, $29.64)</small> | 6 | Thorlabs<br>[TR3](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR3) | $6.58<br><small>list</small> | 🏷️ lab stock |
| **RA90 right-angle post clamp**: joins the posts ('90deg Adaptor')<br><small>thumbscrews included</small> | 4 | Thorlabs<br>[RA90](https://www.thorlabs.com/thorproduct.cfm?partnumber=RA90) | $11.58<br><small>list</small> | 🏷️ lab stock |
| **Adapter bar 10" × 1" × 1/4" (254 × 25.4 × 6.4 mm)**: holds the two TR12 posts on the breadboard<br><small>aluminium (operator); 2 × Ø 6.1 + 2 × Ø 7.0 holes, Ø 12.7 counterbores</small> | 1 | made in-house<br>CAD part 'Adapter' | — | ✅ confirmed |
| **Socket cap screw M4 + M4 hex nut (length to suit)**: Adapter bar fixings (4 holes)<br><small>operator: holes sized for M4, with a matching nut in the hole to tighten</small> | 4 | lab stock | — | ✅ confirmed |
| **Socket cap screw 1/4"-20 (length to suit)**: TR3 posts → the LightCrafter's own baseplate<br><small>operator: 1/4"-20 into the projector baseplate; count not recorded</small> | 2 | lab stock | — | ✅ confirmed |

Subtotal (known prices): **$1,317.57** (+ 4 items without a price).
<!-- /BOM:projector -->

## Filters {#filters}

The two hand-turned [filter wheels](filters.md) and the filters in them.

<!-- BOM:filters -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **RotaryFilter50mm wheel (printed parts 1–2)**: camera filter wheel under the lens<br><small>PLA; parts 3–4 in the CAD are the Ø 50 mm filter discs</small> | 1 set | made in-house (3D print)<br>CAD 'RotaryFilter50mm' | — | ✅ confirmed |
| **RotaryFilter25mm wheel (printed parts 1–2)**: projector filter wheel<br><small>PLA; parts 3–4 in the CAD are the Ø 25 mm filter discs</small> | 1 set | made in-house (3D print)<br>CAD 'RotaryFilter25mm' | — | ✅ confirmed |
| **Hoya IR76N 760 nm longpass, Ø 50 mm**: camera IR filter (experiments) | 1 | Edmund Optics<br>[#66-103](https://www.edmundoptics.com/p/ir-76-760nm-50mm-dia-longpass-filter/20635/) | $88.00<br><small>paid</small> | ✅ confirmed |
| **640 nm CWL, 10 nm FWHM bandpass, Ø 25 mm mounted**: projector red filter | 1 | Edmund Optics<br>[#65-713](https://www.edmundoptics.com/p/640nm-cwl-10nm-fwhm-25mm-mounted-diameter/20231/) | $165.00<br><small>paid</small> | ✅ confirmed |
| **Linear polariser sheet XP42-100, 150 × 150 mm**: laser-cut to Ø 50 mm (camera) and Ø 25 mm (projector) discs | 1 sheet | Edmund Optics<br>[#19-956](https://www.edmundoptics.com/p/150-x-150mm-Linear-Polarizer-XP42-100/47345) | $65.00<br><small>paid</small> | ✅ confirmed |
| **Filter wheel fixings: none (clamp fit)**: filters pressed into the printed rotors; wheel parts clamp together<br><small>operator 2026-12-01: clamp fit, no screws</small> | 1 set | — | — | ✅ confirmed |

Subtotal (known prices): **$318.00** (+ 3 items without a price).
<!-- /BOM:filters -->

## Cage and breadboard {#cage}

The breadboard and the rail cage that everything else is mounted on ([Cage & mounting](mounting.md)).

<!-- BOM:cage -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **MB18 aluminium breadboard 18" × 18" × 1/2", 1/4"-20 taps**: base of the whole rig<br><small>imperial; metric equivalent MB4545/M</small> | 1 | Thorlabs<br>[MB18](https://www.thorlabs.com/thorproduct.cfm?partnumber=MB18) | $333.95<br><small>list</small> | 🏷️ lab stock |
| **XE25L36 25 mm construction rail, 36"**: cage uprights | 4 | Thorlabs<br>[XE25L36](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25L36) | $49.90<br><small>paid</small> | ✅ confirmed |
| **XE25L36 25 mm construction rail, 36" (cut)**: top frame: 4 pieces of ≈ 406 mm<br><small>cut to 4 pieces of ≈ 406 mm for the top frame; cut ends tapped 1/4"-20 in-house</small> | 2 | Thorlabs<br>[XE25L36](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25L36) | $53.39<br><small>list</small> | ✅ confirmed |
| **RM1G construction cube**: top corners of the cage | 4 | Thorlabs<br>[RM1G](https://www.thorlabs.com/thorproduct.cfm?partnumber=RM1G) | $20.43<br><small>paid</small> | ✅ confirmed |
| **Socket cap screw 1/4"-20 × 1-1/4"**: cube → rail ends (3 per cube) | 12 | lab stock (e.g. HW-KIT2) | — | ❓ inferred, confirm |
| **XE25T1 drop-in T-nut, 1/4"-20 (10-pack)**: uprights → breadboard, with 1/4"-20 screws<br><small>metric: XE25T1/M</small> | 1 pack | Thorlabs<br>[XE25T1](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25T1) | $36.56<br><small>list</small> | ✅ confirmed |
| **Socket cap screw 1/4"-20 (length to suit)**: uprights → breadboard (into the XE25T1 T-nuts)<br><small>count: one per upright (not recorded)</small> | 4 | lab stock (e.g. HW-KIT2) | — | ✅ confirmed |
| **Insect incubator (temperature + humidity control)**: houses the whole rig; the breadboard sits on its lowest rack<br><small>exact model not important; no breadboard feet</small> | 1 | lab stock | — | 🏷️ lab stock |

Subtotal (known prices): **$758.61** (+ 3 items without a price).
<!-- /BOM:cage -->

## Consumables and spares {#consumables}

Material for the printed parts and a spare screw kit.

<!-- BOM:consumables -->
| Item: what it does | Qty | Vendor / part no. | Unit price | Status |
|---|---|---|---|---|
| **PLA filament 1.75 mm, 1 kg**: Body, Led Array Support/Cap, filter wheels (≈ 0.9 kg) | 1 spool | any<br>[link](https://www.printedsolid.com/products/prusament-pla-1-75mm-1kg-pristine-white) | $28.00<br><small>est.</small> | 🏷️ lab stock |
| **Thorlabs imperial hardware kit**: spare 1/4"-20 and 8-32 cap screws<br><small>optional: covers the inferred screws above</small> | 1 kit | Thorlabs<br>[HW-KIT2](https://www.thorlabs.com/thorproduct.cfm?partnumber=HW-KIT2) | $149.35<br><small>list</small> | 🏷️ lab stock |

Subtotal (known prices): **$177.35**.
<!-- /BOM:consumables -->

## Fabrication files

| Part | Process | Files | Notes |
|---|---|---|---|
| **Arena Plate** (V2) | CNC machining (Xometry), white Delrin 150 | [drawing (SVG)](../assets/hardware/fabrication/arena_plate_v2_drawing.svg) | send the drawing and a STEP export of the Onshape part "Arena Plate" (version V2-SimpleArenaPlate) |
| **LED Base** | laser cut, 5 mm (3/16") cast acrylic | [Illustrator (.ai)](../assets/hardware/fabrication/led_base_lasercut.ai) · [PDF](../assets/hardware/fabrication/led_base_lasercut.pdf) · [SVG](../assets/hardware/fabrication/led_base_lasercut.svg) · [DXF](../assets/hardware/fabrication/led_base_lasercut.dxf) | RGB document, cut lines 100 % red (255, 0, 0), 0.025 mm hairline, 1:1 in mm |
| **Body**, **Led Array Support**, **Led Array Cap**, filter wheel parts | 3D print, PLA | export STL from the Onshape part studios "Arena Parts", "Rotary_Filter_Mount_50mm", "Rotary_Filter_Mount_25mm" | not exported here: Onshape is the source |
| **Polariser discs** Ø 50 and Ø 25 mm | laser cut from the XP42-100 sheet | — | cut to the size of the other filters (Ø 50 mm camera, Ø 25 mm projector) |

??? tech "Under the hood: the download files"
    - Every CSV has the columns `subsystem, item, role, qty, unit, vendor, part_number, url, unit_price_usd,
      price_basis, status, notes`; the full-rig file adds `extended_usd` (qty × unit price) and subtotal rows.
    - `price_basis` says what a price is: *paid (historical)* from the lab's orders, *list price* with the date it
      was read, or *estimate*. Prices change: check the vendor page before ordering.
    - `status`: *confirmed* (on the rig, as listed), *lab stock* (taken from the lab's shelves; a current
      equivalent and price are given), *to confirm* (needed, exact part not recorded).
    - Imperial parts (1/4"-20, #8-32, MB18) have metric Thorlabs equivalents (M6, M4, MB4545/M); do not mix them on
      one breadboard.

!!! tip "Re-ordering"
    Thorlabs, Edmund Optics and McMaster-Carr part numbers are stable. Amazon listings change often: re-check the
    specification (e.g. WS2812B, 8 × 32, 5 V; 850 nm, 12 V strip) rather than the listing. The camera, lens and
    projector must be the **same models**: the calibration, exposure limits (`camera.max_exposure_us`) and display
    settings (`display.refresh_hz`) assume them.

## See also

- [Hardware overview](index.md) · [Arena](arena.md) · [Camera](camera.md) · [Projector](projector.md) ·
  [Filters](filters.md) · [Mounting](mounting.md)
