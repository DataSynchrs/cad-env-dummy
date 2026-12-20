# Board notes

## Views (`views/`)

The board has six copper layers and parts on both sides. Each view is one copper layer, all at one scale, 50 pixels
per millimetre, and each is titled in its top margin:

| File | Layer | Seen from | Mirrored |
|---|---|---|---|
| `top.png` | 1, top copper, with the top parts | above | no |
| `inner1.png` | 2, first inner layer (under the top) | above | no |
| `inner2.png` | 3, second inner layer | above | no |
| `inner3.png` | 4, third inner layer | above | no |
| `inner4.png` | 5, fourth inner layer (above the bottom) | above | no |
| `bottom.png` | 6, bottom copper, with the bottom parts | below | yes: left and right are swapped compared with the other five views |

The outer views are like photographs of the board: green solder mask covers the copper, so a track or a copper
area under the mask shows only as a lighter green with a raised edge; pads are bare metal; drill holes are dark.
Parts sit on the board and hide what is under them; designators and pin-1 marks are printed in white and hide the
copper under them too. Every part in the list is fitted and drawn with its body; a resistor whose value is "not stated" is fitted too, only its value is not given. The pads of a part that is not fitted are pins like any other: they are checked wherever shown copper joins them to other pins. Each designator is nearer its own part than any other part whose designator starts with the
same letters; where there was no room for it, a designator is left out (that part's pins are not checked).

The inner views are drawings of bare copper: copper (tracks and copper areas) is orange-brown, bare laminate is
pale tan, drill holes are dark, and the page around the board is off-white. Neighbouring copper areas of different
nets are separated by thin lines of bare laminate (0.13 to 0.15 mm, 6 to 7 pixels); copper on both sides of such a line is
not joined. Every via and plated hole goes through all six layers; a via or hole joins a layer only where that
layer's copper reaches it (a hole standing in a ring of bare laminate inside a copper area is not joined to it). A
via may sit inside a pad (in the pad's copper), and then joins that pad.

## Marks

- A white dot on a part's body (or, for a part without a body, on the board beside it) is next to its pin 1.
- A white bar across a diode's or LED's body is at its pin 1.
- Two-pin resistors, capacitors and ferrite beads, the push button and mounting holes have no mark.

## Frame

Board coordinates in millimetres as seen from the top: origin at the lower-left corner of the outline, X to the
right, Y up. The outline is 50.00 by 50.00.

## Parts

| Designator | Value | Package | Side |
|---|---|---|---|
| C1 | capacitor, 100n | 0201 | bottom |
| C2 | capacitor, 10n | 0201 | bottom |
| C3 | capacitor, 100n | 0201 | bottom |
| C4 | capacitor, 10u | 0402 | top |
| C5 | capacitor, 1u | 0201 | top |
| C6 | capacitor, 100n | 0201 | top |
| C7 | capacitor, 10n | 0201 | bottom |
| C8 | capacitor, 100n | 0201 | bottom |
| C9 | capacitor, 100n | 0201 | bottom |
| C10 | capacitor, 33n | 0201 | bottom |
| C11 | capacitor, 33n | 0201 | bottom |
| C12 | capacitor, 100n | 0201 | bottom |
| C13 | capacitor, 10n | 0201 | bottom |
| C14 | capacitor, 100n | 0201 | bottom |
| C15 | capacitor, 1u | 0201 | bottom |
| C16 | capacitor, 10u | 0402 | bottom |
| C17 | capacitor, 10n | 0201 | bottom |
| C18 | capacitor, 100n | 0201 | bottom |
| C19 | capacitor, 1u | 0201 | bottom |
| C20 | capacitor, 10u | 0402 | bottom |
| C21 | capacitor, 2.2n | 0603 | bottom |
| C22 | capacitor, 100n | 0201 | bottom |
| C23 | capacitor, 33n | 0201 | bottom |
| C24 | capacitor, 33n | 0201 | bottom |
| C25 | capacitor, 100n | 0201 | bottom |
| C26 | capacitor, 10n | 0201 | bottom |
| C27 | capacitor, 100n | 0201 | bottom |
| C28 | capacitor, 1u | 0201 | bottom |
| C29 | capacitor, 10u | 0402 | bottom |
| C30 | capacitor, 10n | 0201 | bottom |
| C31 | capacitor, 100n | 0201 | bottom |
| C32 | capacitor, 1u | 0201 | bottom |
| C33 | capacitor, 10u | 0402 | bottom |
| C34 | capacitor, 2.2n | 0603 | bottom |
| C35 | capacitor, 100n | 0201 | top |
| C36 | capacitor, 1u | 0201 | bottom |
| C37 | capacitor, 100n | 0201 | bottom |
| C38 | capacitor, 100n | 0201 | bottom |
| C39 | capacitor, 100n | 0201 | bottom |
| C40 | capacitor, 100n | 0201 | top |
| C41 | capacitor, 1u | 0201 | top |
| C42 | capacitor, 100n | 0201 | top |
| C43 | capacitor, 100n | 0201 | top |
| C44 | capacitor, 1u | 0201 | bottom |
| C45 | capacitor, 100n | 0201 | bottom |
| C46 | capacitor, 100n | 0201 | bottom |
| C47 | capacitor, 100n | 0201 | bottom |
| C48 | capacitor, 100n | 0201 | top |
| C49 | capacitor, 1u | 0201 | top |
| C50 | capacitor, 100n | 0201 | top |
| C51 | capacitor, 100n | 0201 | top |
| C52 | capacitor, 100n | 0201 | top |
| D1 | ESD protection diode, 6.5 V | DSN0603-2, 0.6 x 0.3 mm | bottom |
| D2 | red LED | 0402 | bottom |
| D3 | green LED | 0402 | bottom |
| D4 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D5 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D6 | 4-line ESD protection array | DFN2510-10, 1 x 2.5 mm, 0.5 mm pitch | top |
| D7 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D8 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D9 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D10 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D11 | 4-line ESD protection array | DFN2510-10, 1 x 2.5 mm, 0.5 mm pitch | top |
| D12 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D13 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D14 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D15 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D16 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| D17 | ESD protection diode, 12 V | DSN0603-2, 0.6 x 0.3 mm | top |
| FB1 | ferrite bead, 220R at 100MHz | 0603 | top |
| FB2 | ferrite bead, 220R at 100MHz | 0603 | bottom |
| FB3 | ferrite bead, 220R at 100MHz | 0603 | bottom |
| J1 | wire-to-board header, 3 pins | 1 x 3, 1.25 mm pitch, vertical | bottom |
| J2 | board-to-board connector, 4 x 10 contacts | 4 rows of 10, 0.635 x 0.9 mm grid, 2 guide holes | top |
| J3 | board-to-board connector, 4 x 10 contacts | 4 rows of 10, 0.635 x 0.9 mm grid, 2 guide holes | top |
| J4 | RJ45 jack with magnetics and LEDs | RJ45, horizontal, through-hole and SMD | bottom |
| J5 | RJ45 jack with magnetics and LEDs | RJ45, horizontal, through-hole and SMD | bottom |
| J6 | wire-to-board header, 4 pins | 1 x 4, 1.25 mm pitch, vertical | bottom |
| J7 | wire-to-board header, 6 pins | 1 x 6, 1.25 mm pitch, vertical | bottom |
| J8 | wire-to-board header, 6 pins | 1 x 6, 1.25 mm pitch, vertical | bottom |
| J9 | wire-to-board header, 4 pins | 1 x 4, 1.25 mm pitch, vertical | bottom |
| J10 | wire-to-board header, 6 pins | 1 x 6, 1.25 mm pitch, vertical | bottom |
| J11 | wire-to-board header, 6 pins | 1 x 6, 1.25 mm pitch, vertical | bottom |
| JP1 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP2 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP3 | jumper header, 4 pins in a cross | 4 pins, 1.27 mm pitch, through-hole | bottom |
| JP4 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP5 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP6 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP7 | jumper header, 4 pins in a cross | 4 pins, 1.27 mm pitch, through-hole | bottom |
| JP8 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| JP9 | solder jumper, 3 pads, open | 3 pads in a row, 0.64 mm pitch | top |
| R1 | resistor, 10k | 0201 | bottom |
| R2 | resistor, 10k | 0201 | bottom |
| R3 | resistor, 10k | 0201 | bottom |
| R4 | resistor, 10k | 0201 | bottom |
| R6 | resistor, 4.7k | 0201 | bottom |
| R7 | resistor, 120 | 0201 | bottom |
| R8 | resistor, 2.2k | 0201 | bottom |
| R9 | resistor, 470 | 0201 | bottom |
| R10 | resistor, 2.2k | 0201 | bottom |
| R11 | resistor, 470 | 0201 | bottom |
| R12 | resistor, 10k | 0201 | bottom |
| R14 | resistor, 10 | 0201 | top |
| R15 | resistor, 10k | 0201 | top |
| R16 | resistor, 4.7k | 0201 | bottom |
| R17 | resistor, 4.7k | 0201 | bottom |
| R18 | resistor, 2.2k | 0201 | bottom |
| R19 | resistor, 2.2k | 0201 | bottom |
| R20 | resistor, 6.49k | 0201 | bottom |
| R21 | resistor, 2.2k | 0201 | bottom |
| R22 | resistor, 2.2k | 0201 | bottom |
| R23 | resistor, 2.2k | 0201 | bottom |
| R24 | resistor, 470 | 0201 | bottom |
| R25 | resistor, 470 | 0201 | bottom |
| R26 | resistor, 1M | 0805 | bottom |
| R27 | resistor, 10 | 0201 | top |
| R28 | resistor, 2.2k | 0201 | bottom |
| R29 | resistor, 2.2k | 0201 | bottom |
| R30 | resistor, 6.49k | 0201 | bottom |
| R31 | resistor, 2.2k | 0201 | bottom |
| R32 | resistor, 2.2k | 0201 | bottom |
| R33 | resistor, 2.2k | 0201 | bottom |
| R34 | resistor, 470 | 0201 | bottom |
| R35 | resistor, 470 | 0201 | bottom |
| R36 | resistor, 1M | 0805 | bottom |
| R37 | resistor, 10 | 0201 | top |
| R38 | resistor, 120 | 0201 | top |
| R39 | resistor, 10k | 0201 | bottom |
| R40 | resistor, 10k | 0201 | bottom |
| R41 | resistor, 10 | 0201 | top |
| R42 | resistor, 10k | 0201 | top |
| R43 | resistor, 10k | 0201 | top |
| R44 | resistor, 10k | 0201 | top |
| R45 | resistor, 10 | 0201 | top |
| R46 | resistor, 120 | 0201 | top |
| R47 | resistor, 10k | 0201 | bottom |
| R48 | resistor, 10k | 0201 | bottom |
| R49 | resistor, 10 | 0201 | top |
| R50 | resistor, 10k | 0201 | top |
| R51 | resistor, 10k | 0201 | top |
| R52 | resistor, 10k | 0201 | top |
| R53 | resistor, 10 | 0201 | top |
| R54 | resistor, value not stated | 0201 | top |
| R55 | resistor, value not stated | 0201 | top |
| R57 | resistor, value not stated | 0201 | top |
| R58 | resistor, value not stated | 0201 | top |
| SW1 | push button | 3 x 2.5 mm, 2 pads | bottom |
| U1 | operational amplifier | SOT-23-5 | bottom |
| U2 | dual inverter, open drain | USON-6, 1 x 1.5 mm, 0.5 mm pitch | bottom |
| U3 | 1:6 clock buffer | TSSOP-14, 0.65 mm pitch | top |
| U4 | I2C EEPROM, 16 kbit | DFN-8, 3 x 2 mm, 0.5 mm pitch, exposed pad | bottom |
| U5 | single inverter, open drain | USON-6, 1 x 1.5 mm, 0.5 mm pitch | bottom |
| U6 | Ethernet PHY, 10/100 | VQFN-32, 5 x 5 mm, 0.5 mm pitch, exposed pad | bottom |
| U7 | single inverter, open drain | USON-6, 1 x 1.5 mm, 0.5 mm pitch | bottom |
| U8 | Ethernet PHY, 10/100 | VQFN-32, 5 x 5 mm, 0.5 mm pitch, exposed pad | bottom |
| U9 | RS-485 transceiver | TDFN-8, 3 x 3 mm, 0.65 mm pitch, exposed pad | top |
| U10 | SPI to UART bridge | TQFN-24, 3.5 x 3.5 mm, 0.4 mm pitch, exposed pad | bottom |
| U12 | BiSS / SSI encoder interface master | TQFN-28, 5 x 5 mm, 0.5 mm pitch, exposed pad | top |
| U13 | RS-485 transceiver | TDFN-8, 3 x 3 mm, 0.65 mm pitch, exposed pad | top |
| U14 | SPI to UART bridge | TQFN-24, 3.5 x 3.5 mm, 0.4 mm pitch, exposed pad | bottom |
| U16 | BiSS / SSI encoder interface master | TQFN-28, 5 x 5 mm, 0.5 mm pitch, exposed pad | top |
| U17 | single bus buffer, 3-state | USON-6, 1 x 1.5 mm, 0.5 mm pitch | top |
| U18 | single bus buffer, 3-state | USON-6, 1 x 1.5 mm, 0.5 mm pitch | top |
| U19 | single bus buffer, 3-state | USON-6, 1 x 1.5 mm, 0.5 mm pitch | top |
| U20 | single bus buffer, 3-state | USON-6, 1 x 1.5 mm, 0.5 mm pitch | top |

## Schematic sheets

The design's schematic is drawn on these sheets; each part is on one of them.

| Sheet | Parts |
|---|---|
| Main sheet | C1, C2, D1, J1, JP1, JP3, JP7, R1, R2, R3, R4, R6, R7, U1 |
| ECAT_Extension | C3, C4, C5, C6, C7, C8, D2, D3, FB1, J2, J3, R8, R9, R10, R11, R12, R14, R15, R16, R17, SW1, U2, U3, U4 |
| ECAT_0 - PHY | C9, C10, C11, C12, C13, C14, C15, C16, C17, C18, C19, C20, C21, FB2, J4, R18, R19, R20, R21, R22, R23, R24, R25, R26, R27, U5, U6 |
| ECAT_1 - PHY | C22, C23, C24, C25, C26, C27, C28, C29, C30, C31, C32, C33, C34, FB3, J5, R28, R29, R30, R31, R32, R33, R34, R35, R36, R37, U7, U8 |
| Sensor Channel #1 | C43, C44, C45, C46, C47, C48, C49, C50, C52, D11, D12, D13, D14, D15, D16, D17, J9, J10, J11, JP6, JP8, JP9, R46, R47, R48, R49, R50, R51, R52, R53, R57, R58, U13, U14, U16, U19, U20 |
| Sensor Channel #2 | C35, C36, C37, C38, C39, C40, C41, C42, C51, D4, D5, D6, D7, D8, D9, D10, J6, J7, J8, JP2, JP4, JP5, R38, R39, R40, R41, R42, R43, R44, R45, R54, R55, U9, U10, U12, U17, U18 |

## Pin numbers

A pin is named by its designator and its number. Numbers follow from the marks, seen from the side the part is
mounted on: a top part as in `top.png`, a bottom part as in `bottom.png` (seen from below). So "anticlockwise" for a
bottom part means anticlockwise as it appears in `bottom.png`, and it is clockwise when the board is seen from the
top.

- Chips (D6, D11, U1, U2, U3, U5, U6, U7, U8, U9, U10, U12, U13, U14, U16, U17, U18, U19, U20): the dot is next to pin 1, on the body. Pin 1 is the pad nearest the dot; where the dot sits in a corner
  that two pins share, pin 1 is the first met going anticlockwise round the part from the dot. The pin positions
  are then numbered anticlockwise round the part, side by side, at each side's pin pitch; a pad that covers two
  positions takes the lower number, and the next pad the number after the positions it covers. Pads under the
  middle of a body are not checked.
- Diodes and LEDs (D1, D2, D3, D4, D5, D7, D8, D9, D10, D12, D13, D14, D15, D16, D17): pin 1 at the bar, the other pad pin 2.
- Connectors, solder jumpers and jumper headers (J1, J4, J5, J6, J7, J8, J9, J10, J11, JP1, JP2, JP4, JP5, JP6, JP8, JP9): pin 1 next to the dot (on the board beside the
  part when it has no body), then 2, 3, ... in order of distance from pin 1.
- Board-to-board connectors (J2, J3): contacts are named by a letter and a two-digit number. A01 is the
  contact next to the dot; letters A, B, C, D step across the short side of the grid away from A01, numbers 01 to
  10 along the long side away from A01 (so A10 is at the far end of A01's row).
- Two-pin resistors, capacitors, ferrite beads and the push button may be numbered either way round.
- JP3, JP7, U4: their pin numbers do not follow from these rules (or there are no pins
  to number); their pins are not checked.
