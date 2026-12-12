# Sizing report

Motor: generic 48 V direct-drive hub (9C 2806 class)  
Kv 10.4 rpm/V -> flux linkage 23.0 mWb, torque constant 0.795 N·m/A (peak phase amp)  
R 72 mΩ/phase, L 150 µH/phase, 23 pole pairs, rotor inertia 0.030 kg·m², drag 0.6 N·m

Drive: 48 V bus, 80 A peak phase current, supply 600 W (1080 W for 5 s)

## Drum diameter trade-off (3 mm cord)

| drum | lever arm | force at 80 A | current for 250 lbf | copper loss at 250 lbf | 250 lbf hold from cold | force held indefinitely | no-load speed | speed at 250 lbf (winding in) | apparent mass | drag force |
|---|---|---|---|---|---|---|---|---|---|---|
| 70 mm | 36.5 mm | 392 lbf | 51 A | 322 W | 70 s to 8 min | 135 lbf | 1.81 m/s | 1.49 m/s | 23 kg (50 lb) | 3.7 lbf |
| 80 mm | 41.5 mm | 345 lbf | 58 A | 416 W | 54 s to 6 min | 119 lbf | 2.06 m/s | 1.64 m/s | 17 kg (38 lb) | 3.3 lbf |
| 90 mm | 46.5 mm | 308 lbf | 65 A | 523 W | 43 s to 5 min | 106 lbf | 2.31 m/s | 1.77 m/s | 14 kg (31 lb) | 2.9 lbf |
| 100 mm | 51.5 mm | 278 lbf | 72 A | 641 W | 35 s to 4 min | 96 lbf | 2.56 m/s | 1.89 m/s | 11 kg (25 lb) | 2.6 lbf |

Hold times run from the copper heating alone (worst case) to copper and stator iron heating together.

## Force table for a 80 mm drum

| force | torque | phase current | copper loss (60 °C) | inverter loss | stall hold time | max pull-out speed | regen at 1 m/s | wind-in speed on 600 W | wind-in speed on 1080 W (5 s) |
|---|---|---|---|---|---|---|---|---|---|
| 10 lbf | 1.8 N·m | 2.3 A | 1 W | 0.4 W | continuous | 2.07 m/s | 21 W | 2.05 m/s | 2.05 m/s |
| 25 lbf | 4.6 N·m | 5.8 A | 4 W | 1.2 W | continuous | 2.09 m/s | 84 W | 2.03 m/s | 2.03 m/s |
| 50 lbf | 9.2 N·m | 11.6 A | 17 W | 2.5 W | continuous | 2.12 m/s | 183 W | 1.99 m/s | 1.99 m/s |
| 100 lbf | 18.5 N·m | 23.2 A | 67 W | 5.7 W | continuous | 2.17 m/s | 355 W | 1.12 m/s | 1.91 m/s |
| 150 lbf | 27.7 N·m | 34.8 A | 150 W | 9.7 W | 25 min | 2.20 m/s | 494 W | 0.64 m/s | 1.33 m/s |
| 200 lbf | 36.9 N·m | 46.4 A | 266 W | 14.3 W | 10 min | 2.21 m/s | 600 W | 0.35 m/s | 0.88 m/s |
| 250 lbf | 46.2 N·m | 58.0 A | 416 W | 19.7 W | 6 min | 2.21 m/s | 673 W | 0.15 m/s | 0.57 m/s |

Pull-out is the stroke where the user does the work (the motor generates); winding in is the return stroke, where the supply does.

## Electronics

- Current sense: 81 mA per ADC count, linear to ±140 A (1 mΩ shunt, gain 10)  
- That is 0.35 lbf of cable force per count on the 80 mm drum  
- Brake resistor 3.3 Ω: 1012 W while on (17.5 A).  The most a 1000 W pull returns to the bus is 857 W (100 lbf at 2.2 m/s)  
- Electrical frequency at 2 m/s: 176 Hz (PWM 20 kHz)  
- Cord life (3 mm 12-strand Dyneema, 10.2 kN minimum strength, safety factor 9 at 250 lbf; drum bends only): about 4806 reps at 250 lbf, 14732 at 125 lbf, 48238 at 60 lbf

