"""The cmdrive circuit: a 48 V, 80 A-peak FOC motor drive for a cable machine.

Blocks
  power   48 V input, ideal diode (blocks regeneration into the supply, survives
          reversed leads), bulk capacitors, brake chopper, 12 V / 5 V / 3.3 V rails
  bridge  three half-bridges (TOLL FETs), low-side shunts, phase-voltage sensing
  driver  DRV8353S gate driver and current-sense amplifiers
  mcu     STM32F405 (VESC firmware), USB, CAN, SWD
  io      hall/encoder ports, load-cell ADC, e-stop, fan
  esp     ESP32-C3 radio (Bluetooth LE / Wi-Fi) with its own USB

Design values that other code depends on are module constants at the top.
"""

from . import parts as P
from .netlist import NC, Circuit

# ---- values shared with the firmware header and the sizing model -------------
SHUNT_OHMS = 0.001
CSA_GAIN = 10            # DRV8353S amplifier gain set over SPI (5/10/20/40)
VDIV_TOP = 56e3          # bus and phase voltage dividers
VDIV_BOT = 2.2e3
VREF_BRAKE = 2.495       # CJ431
BRK_TOP = 200e3          # 2 x 100k
BRK_BOT = 9.1e3
BRK_HYST = 1e6
BRK_PULLUP = 10e3
BRK_RAIL = 12.0
BUCK_VREF = 1.0
PHASES = "ABC"


def brake_thresholds():
    """(turn-on, turn-off) bus voltage of the hardware brake chopper."""
    par = 1 / (1 / BRK_BOT + 1 / BRK_HYST)                 # comparator output low: hysteresis R to ground
    v_on = VREF_BRAKE * (BRK_TOP + par) / par
    i_bot = VREF_BRAKE / BRK_BOT                            # output high: R to the 12 V pull-up
    i_h = (BRK_RAIL - VREF_BRAKE) / (BRK_HYST + BRK_PULLUP)
    v_off = VREF_BRAKE + (i_bot - i_h) * BRK_TOP
    return v_on, v_off


def build():
    c = Circuit("cmdrive")
    PWR = c.sheet("power", "Power input, brake chopper, supply rails")
    BRG = c.sheet("bridge", "Three-phase bridge and sensing")
    DRV = c.sheet("driver", "Gate driver and current sense")
    MCU = c.sheet("mcu", "STM32F405 motor controller")
    IO = c.sheet("io", "Sensor ports, load cell, safety I/O")
    ESP = c.sheet("esp", "ESP32-C3 radio")

    def r(value, a, b, sheet, **kw):
        return c.add(P.R(value), sheet, _1=a, _2=b, **kw)

    def cap(value, volts, a, b, sheet, pkg="0603", **kw):
        return c.add(P.C(value, volts, pkg), sheet, _1=a, _2=b, **kw)

    # =========================================================== power input
    c.add(P.WIREPAD, PWR, ref="J1", value="VIN+", Pin_1="VIN")
    c.add(P.WIREPAD, PWR, ref="J2", value="GND", Pin_1="GND")
    cap("1u", 100, "VIN", "GND", PWR, pkg="1206", vacross=60, near="U10.IN")
    # ideal diode: source on the supply side, body diode conducts until the controller turns the FET on
    c.add(P.FET, PWR, ref="Q8", G="ID_GATE", S="VIN", D="VBUS")
    c.add(P.ORING, PWR, ref="U10", IN="VIN", GATE="ID_GATE", OUT="VBUS", VS="ID_VS", GND="IDGND", OFF="IDGND")
    r("100", "VBUS", "ID_VS", PWR)
    cap("100n", 100, "ID_VS", "IDGND", PWR, vacross=60)
    # the controller's ground floats on two diodes so that reversed input leads cannot bias it
    c.add(P.D_SS510, PWR, K="VIN", A="IDGND", near="U10.GND")
    c.add(P.D_SS510, PWR, A="IDGND", K="GND", near="U10.GND")
    c.add(P.D_TVS58, PWR, K="VBUS", A="GND")
    for i in range(3):
        c.add(P.CBULK, PWR, ref="CB%d" % (1 + i), **{"+": "VBUS", "-": "GND"})
    r("100k", "VBUS", "GND", PWR, note="bleed", near="D103.K")
    # bus voltage to the MCU
    r("56k", "VBUS", "VSENSE_BUS", PWR, near="D103.K")
    r("2.2k", "VSENSE_BUS", "GND", PWR, near="U1.PC3")
    cap("100n", 50, "VSENSE_BUS", "GND", PWR, near="U1.PC3")

    # ---------------------------------------------------------- brake chopper
    c.add(P.WIREPAD, PWR, ref="J3", value="BRK+", Pin_1="VBUS")
    c.add(P.WIREPAD, PWR, ref="J4", value="BRK-", Pin_1="BRK_SW")
    c.add(P.FET, PWR, ref="Q7", G="BRK_G", S="GND", D="BRK_SW")
    c.add(P.D_SS510, PWR, A="BRK_SW", K="VBUS")           # catches the resistor's lead inductance
    r("4.7", "BRK_DRV", "BRK_G", PWR)
    r("10k", "BRK_G", "GND", PWR)
    c.add(P.GATE_DRV, PWR, ref="U12", VDD="+12V", GND="GND", OUT="BRK_DRV", **{"IN+": "BRK_CMD", "IN-": "GND"})
    cap("1u", 50, "+12V", "GND", PWR)
    # comparator: bus divider against 2.5 V, hysteresis through the 1M
    c.add(P.LM393, PWR, ref="U11", VCC="+12V", GND="GND", OUTA="BRK_CMP", OUTB=NC,
          **{"INA+": "BRK_DIV", "INA-": "VREF_F", "INB+": "GND", "INB-": "VREF_F"})
    cap("100n", 50, "+12V", "GND", PWR)
    r("100k", "VBUS", "BRK_DIVM", PWR, near="U11.INA+")
    r("100k", "BRK_DIVM", "BRK_DIV", PWR)
    r("9.1k", "BRK_DIV", "GND", PWR)
    cap("1n", 50, "BRK_DIV", "GND", PWR)
    r("1M", "BRK_CMP", "BRK_DIV", PWR)
    r("10k", "+12V", "BRK_CMP", PWR)
    c.add(P.REF431, PWR, ref="U13", R="VREF_2V5", K="VREF_2V5", A="GND")
    r("4.7k", "+12V", "VREF_2V5", PWR)
    r("10k", "VREF_2V5", "VREF_F", PWR)
    cap("100n", 50, "VREF_F", "GND", PWR)
    # optional normally-closed thermostat on the brake resistor opens this link
    c.add(P.PH2, PWR, ref="J5", value="BRK THERMOSTAT", _1="BRK_CMP", _2="BRK_CMD", MP="GND")
    r("0", "BRK_CMP", "BRK_CMD", PWR, note="remove when a thermostat is fitted to J5")
    r("100k", "BRK_CMD", "GND", PWR)
    cap("1n", 50, "BRK_CMD", "GND", PWR, near="U12.IN+")      # the thermostat lead is an antenna
    r("33k", "BRK_CMD", "BRK_SENSE", PWR)
    r("10k", "BRK_SENSE", "GND", PWR)
    r("4.7k", "BRK_CMD", "BRK_LED", PWR)
    c.add(P.LED_RED, PWR, value="BRAKE", A="BRK_LED", K="GND")

    # ------------------------------------------------------------ supply rails
    r("4.7", "VBUS", "VBUS_F", PWR, near="U4.VIN")
    r("4.7", "VBUS", "VBUS_F", PWR, near="U4.VIN")
    # two buck converters; their parts have fixed references because the layout places them by hand
    for tag, rail, rbot, rtop, ncout, n in (("12", "+12V", "9.1k", "100k", 2, 150), ("5", "+5V", "49.9k", "200k", 3, 160)):
        # EN tied to VIN: the regulator runs whenever the bus is up (allowed by the datasheet)
        c.add(P.BUCK, PWR, ref="U4" if tag == "12" else "U5", VIN="VBUS_F", EN="VBUS_F", SW="SW" + tag,
              BOOT="BST" + tag, FB="FB" + tag, PG=NC, GND="GND", EP="GND", **{"RT/SYNC": "RT" + tag})
        cap("100n", 100, "VBUS_F", "GND", PWR, ref="C%d" % n)                      # input: hard against VIN and GND
        cap("1u", 100, "VBUS_F", "GND", PWR, pkg="1206", ref="C%d" % (n + 1))
        cap("1u", 100, "VBUS_F", "GND", PWR, pkg="1206", ref="C%d" % (n + 2))
        cap("100n", 50, "BST" + tag, "SW" + tag, PWR, vacross=6, ref="C%d" % (n + 3))
        r("49.9k", "RT" + tag, "GND", PWR, ref="R%d" % n)                          # 525 kHz
        r(rtop, rail, "FB" + tag, PWR, ref="R%d" % (n + 1))
        r(rbot, "FB" + tag, "GND", PWR, ref="R%d" % (n + 2))
        ind = c.add(P.L33U, PWR, ref="L101" if tag == "12" else "L102", _1="SW" + tag, _2=rail)
        for _ in range(ncout):
            cap("22u", 25, rail, "GND", PWR, pkg="1206", near=ind.ref + ".2")
    c.add(P.LDO33, PWR, ref="U6", VIN="+5V", EN="+5V", VOUT="+3V3", GND="GND", NC=NC)
    cap("1u", 50, "+5V", "GND", PWR)
    cap("2.2u", 16, "+3V3", "GND", PWR)
    c.add(P.LDO33, PWR, ref="U7", VIN="+5V", EN="+5V", VOUT="+3V3E", GND="GND", NC=NC)
    cap("1u", 50, "+5V", "GND", PWR)
    cap("2.2u", 16, "+3V3E", "GND", PWR)
    c.add(P.FERRITE, PWR, _1="+3V3", _2="+3V3A", near="U1.VDDA")
    cap("1u", 50, "+3V3A", "GND", PWR, near="U1.VDDA")
    r("1k", "+3V3", "PWR_LED", PWR, near="U6.VOUT")
    c.add(P.LED_GRN, PWR, value="POWER", A="PWR_LED", K="GND")

    # ============================================================== bridge
    for i, x in enumerate(PHASES):
        ph, ls = "PH_" + x, "LS_" + x
        c.add(P.FET, BRG, ref="Q%d" % (2 * i + 1), G="GH%s_G" % x, D="VBUS", S=ph)        # high side
        c.add(P.FET, BRG, ref="Q%d" % (2 * i + 2), G="GL%s_G" % x, D=ph, S=ls)            # low side
        c.add(P.SHUNT, BRG, ref="RS%d" % (1 + i), _1=ls, _2="GND")
        c.add(P.WIREPAD, BRG, ref="J%d" % (11 + i), value="PHASE " + x, Pin_1=ph)
        # commutation-loop capacitors, right at the FETs
        for j in range(2):
            cap("4.7u", 100, "VBUS", "GND", BRG, pkg="1210", ref="CD%d%d" % (i + 1, j + 1))
        for j in range(2):
            cap("1u", 100, "VBUS", "GND", BRG, pkg="1206", ref="CD%d%d" % (i + 1, j + 3))
        cap("100n", 100, "VBUS", "GND", BRG, ref="CD%d5" % (i + 1))
        # Kelvin taps on the shunt pads feed the amplifier as a pair
        c.add(P.SENSETAP, BRG, ref="NT%d" % (2 * i + 1), _1=ls, _2="SP" + x)
        c.add(P.SENSETAP, BRG, ref="NT%d" % (2 * i + 2), _1="GND", _2="SN" + x)
        # phase voltage: same ratio as the bus divider
        r("56k", ph, "SENS_" + x, BRG, near="J%d" % (11 + i))
        r("2.2k", "SENS_" + x, "GND", BRG)
        cap("2.2n", 50, "SENS_" + x, "GND", BRG)
    # FET temperature (VESC convention: NTC to 3.3 V, 10k to ground)
    c.add(P.NTC10K, BRG, ref="RT1", _1="+3V3A", _2="TEMP_FET")
    r("10k", "TEMP_FET", "GND", BRG, near="U1.PA3")
    cap("100n", 50, "TEMP_FET", "GND", BRG, near="U1.PA3")

    # ============================================================== driver
    drv = dict(VM="+12V", VDRAIN="VBUS", VCP="VCP", CPH="CPH", CPL="CPL", VGLS="VGLS", DVDD="DVDD",
               VREF="+3V3A", AGND="GND", GND="GND", EP="GND", ENABLE="DRV_EN", nFAULT="DRV_FAULT",
               SDO="DRV_MISO", SDI="DRV_MOSI", SCLK="DRV_SCK", nSCS="DRV_CS")
    for x in PHASES:
        drv.update({"GH" + x: "GH" + x, "SH" + x: "PH_" + x, "GL" + x: "GL" + x, "SP" + x: "SP" + x,
                    "SN" + x: "SN" + x, "SO" + x: "SO" + x, "INH" + x: "PWM_%sH" % x, "INL" + x: "PWM_%sL" % x})
    c.add(P.DRV8353S, DRV, ref="U2", **drv)
    # (declared in order of how close each has to sit to its pins: placement follows this order)
    cap("47n", 100, "CPH", "CPL", DRV, vacross=60, near="U2.CPH")
    cap("1u", 50, "VCP", "VBUS", DRV, vacross=13, near="U2.VCP")
    cap("100n", 100, "VBUS", "GND", DRV, note="VDRAIN", near="U2.VDRAIN")
    cap("1u", 50, "DVDD", "GND", DRV, near="U2.DVDD")
    cap("1u", 50, "VGLS", "GND", DRV, near="U2.VGLS")
    cap("100n", 50, "+12V", "GND", DRV, near="U2.VM")
    cap("100n", 50, "+3V3A", "GND", DRV, near="U2.VREF")
    cap("10u", 25, "+12V", "GND", DRV, pkg="0805", near="U2.VM")
    for i, x in enumerate(PHASES):
        cap("1n", 50, "SP" + x, "SN" + x, DRV, near="U2.SP" + x)
        r("2.2", "GH" + x, "GH%s_G" % x, DRV, near="U2.GH" + x)
        r("2.2", "GL" + x, "GL%s_G" % x, DRV, near="U2.GL" + x)
        r("100", "SO" + x, "CUR_" + x, DRV, near="U2.SO" + x)
        cap("2.2n", 50, "CUR_" + x, "GND", DRV, near="U1.PC%d" % i)
    r("10k", "+3V3", "DRV_FAULT", DRV, near="U1.PB7")
    r("4.7k", "+3V3", "DRV_MISO", DRV, near="U1.PD2")
    r("10k", "+3V3", "DRV_CS", DRV, near="U1.PC9")
    # enable passes through the e-stop loop: opening it forces every gate low regardless of firmware
    r("1k", "EN_GATE", "ESTOP_A", DRV)
    c.add(P.PH2, DRV, ref="J6", value="E-STOP (NC)", _1="ESTOP_A", _2="DRV_EN", MP="GND")
    r("0", "ESTOP_A", "DRV_EN", DRV, note="remove when an e-stop switch is fitted to J6")
    r("10k", "DRV_EN", "GND", DRV, near="U2.ENABLE")
    cap("10n", 50, "DRV_EN", "GND", DRV, near="U2.ENABLE")
    r("10k", "DRV_EN", "ESTOP_SENSE", DRV)

    # ================================================================= mcu
    m = dict(VBAT="+3V3", VDD="+3V3", VSS="GND", VDDA="+3V3A", VSSA="GND", VCAP_1="VCAP1", VCAP_2="VCAP2",
             NRST="NRST", BOOT0="BOOT0", PH0="OSC_IN", PH1="OSC_OUT",
             # analog
             PA0="SENS_A", PA1="SENS_B", PA2="SENS_C", PA3="TEMP_FET", PC0="CUR_A", PC1="CUR_B", PC2="CUR_C",
             PC3="VSENSE_BUS", PC4="TEMP_MOTOR", PC5=NC, PB0=NC, PB1=NC,
             # encoder SPI (also VESC ADC_EXT1/2)
             PA4="ENC_CS_M", PA5="ENC_SCK_M", PA6="ENC_MISO_M", PA7="ENC_MOSI_M",
             # PWM
             PA8="PWM_AH", PA9="PWM_BH", PA10="PWM_CH", PB13="PWM_AL", PB14="PWM_BL", PB15="PWM_CL",
             # USB, SWD
             PA11="USB_DM", PA12="USB_DP", PA13="SWDIO", PA14="SWCLK", PA15="LC_DRDY",
             PB2="BOOT1", PB3="LED_G", PB4="LED_R", PB5="EN_GATE", PB6="BRK_SENSE", PB7="DRV_FAULT",
             PB8="CAN_RX", PB9="CAN_TX", PB10="I2C_SCL", PB11="I2C_SDA", PB12="ESTOP_SENSE",
             PC6="HALL1", PC7="HALL2", PC8="HALL3", PC9="DRV_CS", PC10="MCU_TX", PC11="MCU_RX",
             PC12="DRV_MOSI", PC13="DRV_SCK", PC14="FAN_CTL", PC15=NC, PD2="DRV_MISO")
    c.add(P.STM32F405, MCU, ref="U1", **m)
    for _ in range(4):
        cap("100n", 50, "+3V3", "GND", MCU)
    cap("4.7u", 16, "+3V3", "GND", MCU)
    cap("100n", 50, "+3V3", "GND", MCU, note="VBAT", near="U1.VBAT")
    cap("100n", 50, "+3V3A", "GND", MCU)
    cap("1u", 50, "+3V3A", "GND", MCU)
    cap("2.2u", 16, "VCAP1", "GND", MCU)
    cap("2.2u", 16, "VCAP2", "GND", MCU)
    c.add(P.XTAL8M, MCU, ref="Y1", X1="OSC_IN", X2="OSC_OUT", GND="GND")
    cap("18p", 50, "OSC_IN", "GND", MCU, near="Y1.X1")
    cap("18p", 50, "OSC_OUT", "GND", MCU, near="Y1.X2")
    cap("100n", 50, "NRST", "GND", MCU, near="U1.NRST")
    r("10k", "BOOT0", "GND", MCU)
    # short these pads while powering up (or while bridging NRST-GND on the SWD header) to enter USB DFU
    c.add(P.JUMPER, MCU, ref="JP1", value="BOOT", _1="BOOT0", _2="+3V3")
    r("10k", "BOOT1", "GND", MCU)
    r("1k", "LED_G", "LED_G_A", MCU)
    c.add(P.LED_GRN, MCU, value="RUN", A="LED_G_A", K="GND")
    r("1k", "LED_R", "LED_R_A", MCU)
    c.add(P.LED_RED, MCU, value="FAULT", A="LED_R_A", K="GND")
    # USB (VESC Tool)
    c.add(P.USBC, MCU, ref="J20", value="USB MOTOR", GND="GND", VBUS="USB1_VBUS", CC1="USB1_CC1", CC2="USB1_CC2",
          DP1="USB1_DP", DP2="USB1_DP", DN1="USB1_DM", DN2="USB1_DM", SBU1=NC, SBU2=NC, EH="GND")
    r("5.1k", "USB1_CC1", "GND", MCU)
    r("5.1k", "USB1_CC2", "GND", MCU)
    c.add(P.USB_ESD, MCU, ref="U14", IO1A="USB1_DM", IO1B="USB_DM", IO2A="USB1_DP", IO2B="USB_DP", GND="GND",
          VBUS="USB1_VBUS")
    cap("100n", 50, "USB1_VBUS", "GND", MCU, near="U14.VBUS")
    # SWD
    c.add(P.HDR5, MCU, ref="J21", value="SWD", Pin_1="+3V3", Pin_2="SWDIO", Pin_3="SWCLK", Pin_4="NRST",
          Pin_5="GND")
    # CAN
    c.add(P.CAN_XCVR, MCU, ref="U9", D="CAN_TX", R="CAN_RX", VCC="+3V3", GND="GND", RS="CAN_RS", VREF=NC,
          CANH="CANH", CANL="CANL")
    cap("100n", 50, "+3V3", "GND", MCU)
    r("10k", "CAN_RS", "GND", MCU)
    r("120", "CANH", "CANL", MCU, note="bus termination")
    c.add(P.PH4, MCU, ref="J22", value="CAN", _1="+5V", _2="CANH", _3="CANL", _4="GND", MP="GND")
    # link to the radio; bytes on PC11 during the ROM bootloader would stop USB DFU, so keep it pulled up
    r("220", "MCU_TX", "ESP_RX", MCU)
    r("220", "ESP_TX", "MCU_RX", MCU)
    r("10k", "+3V3", "MCU_RX", MCU, near="U1.PC11")
    # I2C (load-cell ADC and an expansion connector)
    r("2.2k", "+3V3", "I2C_SCL", MCU)
    r("2.2k", "+3V3", "I2C_SDA", MCU)
    c.add(P.PH4, MCU, ref="J23", value="I2C", _1="+3V3", _2="I2C_SDA", _3="I2C_SCL", _4="GND", MP="GND")

    # ================================================================== io
    # hall / ABI / AS5047 port (VESC "sensor port"): 3.3 V pull-ups, light RC so SPI still works
    c.add(P.PH6, IO, ref="J30", value="SENSOR", _1="GND", _2="HALL1_C", _3="HALL2_C", _4="HALL3_C",
          _5="TEMP_MOTOR_C", _6="+5V", MP="GND")
    for n in "123":
        r("2.2k", "+3V3", "HALL%s_C" % n, IO)
        r("220", "HALL%s_C" % n, "HALL" + n, IO)
        cap("470p", 50, "HALL" + n, "GND", IO)
    r("100", "TEMP_MOTOR_C", "TEMP_MOTOR", IO)
    r("10k", "+3V3A", "TEMP_MOTOR", IO, near="U1.PC4")
    cap("100n", 50, "TEMP_MOTOR", "GND", IO, near="U1.PC4")
    # SPI encoder port (MT6835 / MT6816 / AS5x47U / MA782 / BiSS-C on SPI1)
    # 3.3 V supply so the encoder's logic levels match the MCU
    c.add(P.PH6, IO, ref="J31", value="ENCODER SPI", _1="+3V3", _2="GND", _3="ENC_CS", _4="ENC_SCK",
          _5="ENC_MISO", _6="ENC_MOSI", MP="GND")
    for pin, s in ((3, "CS"), (4, "SCK"), (5, "MISO"), (6, "MOSI")):
        r("47", "ENC_%s_M" % s, "ENC_" + s, IO, near="J31.%d" % pin)
    # load cell
    c.add(P.NAU7802, IO, ref="U8", REFP="LC_EXC", VIN1N="LC_A_N", VIN1P="LC_A_P", VIN2N="LC_B_N", VIN2P="LC_B_P",
          VBG="LC_VBG", REFN="GND", AVSS="GND", DVSS="GND", XIN=NC, XOUT=NC, DRDY="LC_DRDY", SCLK="I2C_SCL",
          SDIO="I2C_SDA", DVDD="+3V3", **{"AVDD/LDO": "LC_EXC"})
    cap("1u", 50, "+3V3", "GND", IO)
    cap("1u", 50, "LC_EXC", "GND", IO)
    cap("100n", 50, "LC_EXC", "GND", IO)
    cap("100n", 50, "LC_VBG", "GND", IO)
    c.add(P.PH6, IO, ref="J32", value="LOAD CELL", _1="LC_EXC", _2="LC_A_PC", _3="LC_A_NC", _4="LC_B_PC",
          _5="LC_B_NC", _6="GND", MP="GND")
    for ch in "AB":
        r("47", "LC_%s_PC" % ch, "LC_%s_P" % ch, IO, near="U8.VIN1P" if ch == "A" else "U8.VIN2P")
        r("47", "LC_%s_NC" % ch, "LC_%s_N" % ch, IO, near="U8.VIN1N" if ch == "A" else "U8.VIN2N")
    cap("100n", 50, "LC_A_P", "LC_A_N", IO, near="U8.VIN1P")
    # fan
    c.add(P.NFET_FAN, IO, ref="Q20", G="FAN_G", D="FAN_N", S="GND")
    r("100", "FAN_CTL", "FAN_G", IO, near="Q20.G")
    r("100k", "FAN_G", "GND", IO, near="Q20.G")
    c.add(P.D_B5819, IO, ref="D501", K="+12V", A="FAN_N")
    c.add(P.PH2, IO, ref="J33", value="FAN 12V", _1="+12V", _2="FAN_N", MP="GND")

    # ================================================================= esp
    # unused GPIOs are left open
    c.add(P.ESP32C3, ESP, ref="U3", GND="GND", EN="ESP_EN", IO0=NC, IO1=NC, IO2="ESP_IO2",
          IO3="ESP_LED", IO4=NC, IO5=NC, IO6=NC, IO7=NC, IO8="ESP_IO8",
          IO9="ESP_BOOT", IO10=NC, IO18="ESP_DM", IO19="ESP_DP", RXD0="ESP_RX", TXD0="ESP_TX", NC=NC,
          **{"3V3": "+3V3E"})
    cap("100n", 50, "+3V3E", "GND", ESP, near="U3.3V3")
    cap("22u", 25, "+3V3E", "GND", ESP, pkg="1206", near="U3.3V3")
    r("10k", "+3V3E", "ESP_EN", ESP)
    cap("1u", 50, "ESP_EN", "GND", ESP, near="U3.EN")
    r("10k", "+3V3E", "ESP_BOOT", ESP)
    c.add(P.JUMPER, ESP, ref="JP2", value="ESP BOOT", _1="ESP_BOOT", _2="GND")
    r("10k", "+3V3E", "ESP_IO8", ESP)
    r("10k", "+3V3E", "ESP_IO2", ESP)
    # holding the STM32 BOOT button also holds the radio in reset, so its UART stays quiet during USB DFU
    c.add(P.NFET_SIG, ESP, ref="Q21", G="BOOT0", D="ESP_EN", S="GND")
    r("1k", "ESP_LED", "ESP_LED_A", ESP)
    c.add(P.LED_GRN, ESP, value="RADIO", A="ESP_LED_A", K="GND")
    c.add(P.USBC, ESP, ref="J40", value="USB RADIO", GND="GND", VBUS="USB2_VBUS", CC1="USB2_CC1", CC2="USB2_CC2",
          DP1="USB2_DP", DP2="USB2_DP", DN1="USB2_DM", DN2="USB2_DM", SBU1=NC, SBU2=NC, EH="GND")
    r("5.1k", "USB2_CC1", "GND", ESP)
    r("5.1k", "USB2_CC2", "GND", ESP)
    c.add(P.USB_ESD, ESP, ref="U15", IO1A="USB2_DM", IO1B="ESP_DM", IO2A="USB2_DP", IO2B="ESP_DP", GND="GND",
          VBUS="USB2_VBUS")
    cap("100n", 50, "USB2_VBUS", "GND", ESP, near="U15.VBUS")

    # ------------------------------------------------------------ mechanical
    for i in range(4):
        c.add(P.HOLE_M3, PWR, ref="H%d" % (i + 1))
    for i in range(3):
        c.add(P.FIDUCIAL, PWR, ref="FID%d" % (i + 1))

    _declare_voltages(c)
    return c


def _declare_voltages(c):
    """Worst-case voltage of every net relative to GND (drives the capacitor-rating check)."""
    nets = c.nets()
    hv = {"VBUS", "VBUS_F", "BRK_SW", "BRK_DIVM", "SW12", "SW5"} | {"PH_" + x for x in PHASES}
    for n in nets:
        if n == "GND":
            c.volts(0, 0, n)
        elif n == "VIN":
            c.volts(-60, 60, n)            # reversed leads are survivable
        elif n == "IDGND":
            c.volts(-60, 1, n)
        elif n in hv:
            c.volts(-1, 60, n)
        elif n in ("ID_GATE", "ID_VS", "VCP", "CPH", "BST12", "BST5") or n.startswith("GH"):
            c.volts(-1, 75, n)
        elif n == "CPL":
            c.volts(-1, 60, n)
        elif n in ("+12V", "VGLS", "BRK_CMP", "BRK_CMD", "BRK_DRV", "BRK_G", "BRK_LED", "FAN_N") or n.startswith("GL"):
            c.volts(0, 15, n)
        elif n in ("+5V", "DVDD", "USB1_VBUS", "USB2_VBUS") or n.endswith("_C"):
            c.volts(0, 5.5, n)
        elif n.startswith(("LS_", "SP", "SN")):
            c.volts(-1, 1, n)
        else:
            c.volts(0, 3.6, n)
    # nets that legitimately end at one pin
    c.single_ok.update(set())
