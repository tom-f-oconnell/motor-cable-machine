# regenclamp_tht: wiring list

Generated from hw/cmdrive/clamp.py. Every pin on a line is joined to every other pin on that line.
Pins not listed are left unconnected. A resistor or ceramic capacitor appears on two lines,
one for each end. Look up the pin order of Q2, U4 and U5 in the data sheet of the part you bought.

| Net | Pins |
|---|---|
| GND | J2 (IN-), J4 (OUT-), D3 anode, CB1 -, CB2 -, R101, Q2 source, R103, U3 pin 4 (GND), U3 pin 5 (GND), C101, U2 pin 4 (GND), U2 pin 5 (INB+), C102, R106, C103, U4 anode, C104, R111, C105, D5 cathode, U5 anode, R115, C106 - |
| +12V | U3 pin 1 (VDD), U3 pin 8 (VDD), C101, U2 pin 8 (VCC), C102, R108, R109, R113, U5 cathode, R114, C106 + |
| VBUS | J3 (OUT+), J5 (R+), BR1 +, D3 cathode, CB1 +, CB2 +, R101, D4 cathode, R104, R113 |
| BRK_CMP | U3 pin 2 (INPUT), U2 pin 1 (OUTA), R107, R108, R111, C105 |
| BRK_DIV | U2 pin 3 (INA+), R105, R106, C103, R107 |
| BRK_DRV | R102, U3 pin 6 (OUTPUT), U3 pin 7 (OUTPUT), R112 |
| VREF_2V5 | U4 REF, U4 cathode, R109, R110 |
| VREF_F | U2 pin 2 (INA-), U2 pin 6 (INB-), R110, C104 |
| BRK_G | Q2 gate, R102, R103 |
| BRK_SW | J6 (R-), Q2 drain, D4 anode |
| REG_FB | U5 REF, R114, R115 |
| VIN | J1 (IN+), BR1 AC1, BR1 AC2 |
| BRK_DIVM | R104, R105 |
| BRK_LED | R112, D5 anode |

| Part | Value | What it is |
|---|---|---|
| J1 | IN+ | Solder pad for 10-12 AWG wire |
| J2 | IN- | Solder pad for 10-12 AWG wire |
| J3 | OUT+ | Solder pad for 10-12 AWG wire |
| J4 | OUT- | Solder pad for 10-12 AWG wire |
| J5 | R+ | Solder pad for 10-12 AWG wire |
| J6 | R- | Solder pad for 10-12 AWG wire |
| BR1 | KBPC5010 | Bridge rectifier 50 A 1000 V, insulated metal case, 6.3 mm tabs (used as the input diode) |
| D3 | 1.5KE68A | TVS 58.1 V stand-off, 1.5 kW, DO-201 axial, unidirectional |
| CB1 | 470u/100V | Electrolytic 470 µF 100 V, 33 mΩ, 2.4 A ripple, 16x31.5 mm radial |
| CB2 | 470u/100V | Electrolytic 470 µF 100 V, 33 mΩ, 2.4 A ripple, 16x31.5 mm radial |
| R101 | 100k | 100kΩ 1 % metal film, 1/4 W axial. bleed |
| Q2 | IRFB4110PBF | N-MOSFET 100 V, 4.5 mΩ max, Qg 150 nC typ, TO-220 |
| D4 | SB5100 | Schottky 100 V 5 A, DO-201AD axial |
| R102 | 4.7 | 4.7Ω 1 % metal film, 1/4 W axial |
| R103 | 10k | 10kΩ 1 % metal film, 1/4 W axial |
| U3 | TC4420CPA | 6 A single low-side gate driver, non-inverting, DIP-8 |
| C101 | 1u/50V | 1uF 50 V ceramic, 5 mm pitch |
| U2 | LM393P | Dual comparator, open collector, DIP-8 |
| C102 | 100n/50V | 100nF 50 V ceramic, 5 mm pitch |
| R104 | 100k | 100kΩ 1 % metal film, 1/4 W axial |
| R105 | 100k | 100kΩ 1 % metal film, 1/4 W axial |
| R106 | 9.1k | 9.1kΩ 1 % metal film, 1/4 W axial |
| C103 | 1n/50V | 1nF 50 V ceramic, 5 mm pitch |
| R107 | 1M | 1MΩ 1 % metal film, 1/4 W axial |
| R108 | 10k | 10kΩ 1 % metal film, 1/4 W axial |
| U4 | TL431ACLPR | 2.5 V shunt reference 1 %, TO-92 (check the pin order in your part's data sheet) |
| R109 | 6.8k | 6.8kΩ 1 % metal film, 1/4 W axial |
| R110 | 10k | 10kΩ 1 % metal film, 1/4 W axial |
| C104 | 100n/50V | 100nF 50 V ceramic, 5 mm pitch |
| R111 | 100k | 100kΩ 1 % metal film, 1/4 W axial |
| C105 | 1n/50V | 1nF 50 V ceramic, 5 mm pitch |
| R112 | 10k | 10kΩ 1 % metal film, 1/4 W axial |
| D5 | BRAKE | LED red 5 mm |
| R113 | 3.9k 2W | 3.9kΩ 5 % metal oxide, 2 W axial. runs warm: about 0.5 W |
| U5 | TL431ACLPR | 2.5 V shunt reference 1 %, TO-92 (check the pin order in your part's data sheet) |
| R114 | 39k | 39kΩ 1 % metal film, 1/4 W axial |
| R115 | 10k | 10kΩ 1 % metal film, 1/4 W axial |
| C106 | 10u/50V | Electrolytic 10 µF 50 V, radial 5 mm |
