"""The VESC hardware files must describe the same board as the circuit model: every pin the firmware
touches is looked up in the netlist, and scale factors are compared with the part values."""
import os
import re

import pytest

from cmdrive import circuit as circuit_mod
from sizing import Drive


@pytest.fixture(scope="module")
def header(root):
    return open(os.path.join(root, "firmware", "vesc", "hw_cmdrive.h")).read()


@pytest.fixture(scope="module")
def source(root):
    return open(os.path.join(root, "firmware", "vesc", "hw_cmdrive.c")).read()


def define(text, name):
    m = re.search(r"^#define\s+%s\s+(.+?)\s*(?://.*)?$" % re.escape(name), text, flags=re.M)
    assert m, "no #define " + name
    return m.group(1).strip()


def pin_of(text, port_macro, pin_macro):
    """'PB3' from a pair of #defines such as LED_GREEN_GPIO GPIOB / LED_GREEN_PIN 3."""
    return "P%s%s" % (define(text, port_macro)[-1], define(text, pin_macro))


def mcu_net(circuit, pin):
    return circuit.net_of("U1", pin)


PIN_MACROS = [
    ("LED_GREEN_GPIO", "LED_GREEN_PIN", "LED_G"),
    ("LED_RED_GPIO", "LED_RED_PIN", "LED_R"),
    ("AUX_GPIO", "AUX_PIN", "FAN_CTL"),
    ("ESTOP_SENSE_GPIO", "ESTOP_SENSE_PIN", "ESTOP_SENSE"),
    ("LC_DRDY_GPIO", "LC_DRDY_PIN", "LC_DRDY"),
    ("HW_UART_P_TX_PORT", "HW_UART_P_TX_PIN", "MCU_TX"),
    ("HW_UART_P_RX_PORT", "HW_UART_P_RX_PIN", "MCU_RX"),
    ("HW_I2C_SCL_PORT", "HW_I2C_SCL_PIN", "I2C_SCL"),
    ("HW_I2C_SDA_PORT", "HW_I2C_SDA_PIN", "I2C_SDA"),
    ("HW_HALL_ENC_GPIO1", "HW_HALL_ENC_PIN1", "HALL1"),
    ("HW_HALL_ENC_GPIO2", "HW_HALL_ENC_PIN2", "HALL2"),
    ("HW_HALL_ENC_GPIO3", "HW_HALL_ENC_PIN3", "HALL3"),
    ("HW_SPI_PORT_NSS", "HW_SPI_PIN_NSS", "ENC_CS_M"),
    ("HW_SPI_PORT_SCK", "HW_SPI_PIN_SCK", "ENC_SCK_M"),
    ("HW_SPI_PORT_MOSI", "HW_SPI_PIN_MOSI", "ENC_MOSI_M"),
    ("HW_SPI_PORT_MISO", "HW_SPI_PIN_MISO", "ENC_MISO_M"),
    ("DRV8323S_MOSI_GPIO", "DRV8323S_MOSI_PIN", "DRV_MOSI"),
    ("DRV8323S_MISO_GPIO", "DRV8323S_MISO_PIN", "DRV_MISO"),
    ("DRV8323S_SCK_GPIO", "DRV8323S_SCK_PIN", "DRV_SCK"),
    ("DRV8323S_CS_GPIO", "DRV8323S_CS_PIN", "DRV_CS"),
    ("HW_ICU_GPIO", "HW_ICU_PIN", "BRK_SENSE"),
]


@pytest.mark.parametrize("port,pin,net", PIN_MACROS)
def test_pin_macro_matches_the_netlist(circuit, header, port, pin, net):
    assert mcu_net(circuit, pin_of(header, port, pin)) == net


def test_gate_enable_and_fault_pins(circuit, header, source):
    m = re.search(r"#define\s+ENABLE_GATE\(\)\s+palSetPad\(GPIO(\w), (\d+)\)", header)
    assert mcu_net(circuit, "P%s%s" % m.groups()) == "EN_GATE"
    # the fault input is read directly in the source
    m = re.search(r"m_drv_reinit_pending \|\| !palReadPad\(GPIO(\w), (\d+)\)", source)
    assert mcu_net(circuit, "P%s%s" % m.groups()) == "DRV_FAULT"


def test_pwm_outputs_are_configured_on_the_pins_that_reach_the_driver(circuit, source):
    pins = re.findall(r"palSetPadMode\(GPIO(\w), (\d+), PAL_MODE_ALTERNATE\(GPIO_AF_TIM1\)", source)
    nets = {mcu_net(circuit, "P%s%s" % p) for p in pins}
    assert nets == {"PWM_AH", "PWM_BH", "PWM_CH", "PWM_AL", "PWM_BL", "PWM_CL"}


def adc_channel_pin(ch):
    """STM32F405 ADC channel number -> pin name."""
    ch = int(ch)
    if ch <= 7:
        return "PA%d" % ch
    if ch <= 9:
        return "PB%d" % (ch - 8)
    return "PC%d" % (ch - 10)


def test_adc_vector_reads_the_nets_the_firmware_thinks_it_reads(circuit, header, source):
    # rebuild the firmware's ADC_Value[] layout: three converters sampled in lock-step, so
    # index = (rank - 1) * 3 + converter number
    layout = {}
    for adc, ch, rank in re.findall(r"ADC_RegularChannelConfig\(ADC(\d), ADC_Channel_(\w+), (\d+),", source):
        layout[(int(rank) - 1) * 3 + int(adc) - 1] = ch
    assert len(layout) == int(define(header, "HW_ADC_CHANNELS"))
    expect = {
        "ADC_IND_SENS1": "SENS_A", "ADC_IND_SENS2": "SENS_B", "ADC_IND_SENS3": "SENS_C",
        "ADC_IND_CURR1": "CUR_A", "ADC_IND_CURR2": "CUR_B", "ADC_IND_CURR3": "CUR_C",
        "ADC_IND_VIN_SENS": "VSENSE_BUS", "ADC_IND_TEMP_MOS": "TEMP_FET", "ADC_IND_TEMP_MOTOR": "TEMP_MOTOR",
    }
    for macro, net in expect.items():
        ch = layout[int(define(header, macro))]
        assert mcu_net(circuit, adc_channel_pin(ch)) == net, macro
    assert layout[int(define(header, "ADC_IND_VREFINT"))] == "Vrefint"
    # the injected (current) channels are the three amplifier outputs
    inj = set(re.findall(r"ADC_InjectedChannelConfig\(ADC\d, ADC_Channel_(\d+),", source))
    assert {mcu_net(circuit, adc_channel_pin(ch)) for ch in inj} == {"CUR_A", "CUR_B", "CUR_C"}


def test_scale_factors_match_the_parts(header):
    assert float(define(header, "VIN_R1")) == circuit_mod.VDIV_TOP
    assert float(define(header, "VIN_R2")) == circuit_mod.VDIV_BOT
    assert float(define(header, "CURRENT_AMP_GAIN")) == circuit_mod.CSA_GAIN
    assert float(define(header, "CURRENT_SHUNT_RES")) == circuit_mod.SHUNT_OHMS


def test_thermistor_formulas_match_the_divider_topology(circuit, header):
    # FET sensor on the 3.3 V side, fixed 10k to ground: R_ntc = R * (4095 / adc - 1)
    nets = set(circuit.parts["RT1"].conn.values())
    assert nets == {"+3V3A", "TEMP_FET"}
    assert "(4095.0 * 10000.0) / adc_val - 10000.0" in define(header, "NTC_RES(adc_val)")
    # motor sensor to ground, fixed 10k to 3.3 V: R_ntc = R / (4095 / adc - 1)
    assert "10000.0 / ((4095.0 / (float)adc_val) - 1.0)" in define(header, "NTC_RES_MOTOR(adc_val)")
    pullups = [p for p in circuit.parts.values() if p.ref.startswith("R")
               and set(p.conn.values()) == {"+3V3A", "TEMP_MOTOR"}]
    assert len(pullups) == 1 and str(pullups[0].value).startswith("10k")


def test_voltage_limits_sit_above_the_brake_chopper(header):
    v_on, _ = circuit_mod.brake_thresholds()
    v_fault = float(define(header, "MCCONF_L_MAX_VOLTAGE"))
    lo, hi = (float(v) for v in define(header, "HW_LIM_VIN").split(","))
    assert v_on < v_fault <= hi <= 70.0        # 75 V parts on the bus side (ideal-diode controller)


def test_regeneration_limit_is_what_the_brake_resistor_takes(header):
    drv = Drive()
    limit = -float(define(header, "MCCONF_L_IN_CURRENT_MIN"))
    assert 0 < limit <= drv.v_brake_on / drv.brake_ohms


def test_gate_drive_registers_decode_to_the_documented_settings(header):
    custom = re.search(r"#define DRV8323S_CUSTOM_SETTINGS\(\)(.*?)\n\n", header, flags=re.S).group(1)
    regs = {int(r): int(v, 16) for r, v in re.findall(r"drv8323s_write_reg\((\d), (0x[0-9a-fA-F]+)\)", custom)}
    idrivep_ma = {0b0100: 300}
    idriven_ma = {0b0100: 600}
    hs, ls = regs[3], regs[4]
    assert (hs >> 8) & 0b111 == 0b011                      # register lock: unlocked
    assert idrivep_ma[(hs >> 4) & 0xF] == 300 and idriven_ma[hs & 0xF] == 600
    assert (ls >> 10) & 1 == 1                             # cycle-by-cycle current limiting
    assert (ls >> 8) & 0b11 == 0b11                        # 4000 ns peak gate-current time
    assert idrivep_ma[(ls >> 4) & 0xF] == 300 and idriven_ma[ls & 0xF] == 600
    assert hs < 0x800 and ls < 0x800                       # 11 data bits


def test_estop_fault_logic_is_present(header, source):
    assert define(header, "IS_DRV_FAULT()") == "hw_cmdrive_drv_fault()"
    body = re.search(r"bool hw_cmdrive_drv_fault\(void\) \{(.*?)\n\}", source, flags=re.S).group(1)
    assert "ESTOP_SENSE" in body and "m_drv_reinit_pending = true" in body
    # the re-initialisation happens in a thread, never in the interrupt that polls the fault
    assert "drv8323s_write_reg" not in body and "drv8323s_set" not in body
