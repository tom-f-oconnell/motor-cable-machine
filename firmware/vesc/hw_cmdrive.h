/*
	Hardware definition of the cmdrive board for the VESC firmware (vedderb/bldc).

	Build from a bldc checkout with:
	    make fw_custom HW_SRC=<this dir>/hw_cmdrive.c HW_HEADER=<this dir>/hw_cmdrive.h

	Modelled on hwconf/stormcore/100S (same gate driver and current-sense arrangement).
	The VESC firmware is GPLv3; so is this file.

	Board summary (see hw/cmdrive/circuit.py, which is the source of truth for every pin):
	  STM32F405RGT6, 8 MHz crystal
	  DRV8353S gate driver, SPI bit-banged on PC12 (MOSI) / PD2 (MISO) / PC13 (SCK) / PC9 (CS)
	  three low-side 1 mOhm shunts into the DRV8353S amplifiers, gain 10 -> +-140 A
	  bus and phase dividers 56k / 2.2k
	  permanent UART4 on PC10/PC11 to the on-board ESP32-C3 (VESC Express, "Devkit C3" build)
*/

#ifndef HW_CMDRIVE_H_
#define HW_CMDRIVE_H_

#define HW_NAME					"cmdrive"

// HW properties
#define HW_HAS_DRV8323S			// the DRV8353S shares the DRV8323S register map
#define HW_HAS_3_SHUNTS

// Gate drive strength and timing (DRV8353S registers 3 and 4):
//   high side  0x344: unlocked, source 300 mA, sink 600 mA
//   low side   0x744: cycle-by-cycle off, 4000 ns peak-current time, source 300 mA, sink 600 mA
// About 110 ns voltage edges with the 33 nC gate-drain charge of the fitted FETs.
#define DRV8323S_CUSTOM_SETTINGS()	drv8323s_set_current_amp_gain(CURRENT_AMP_GAIN); \
									drv8323s_write_reg(3, 0x344); \
									drv8323s_write_reg(4, 0x744);

// Macros
#define ENABLE_GATE()			palSetPad(GPIOB, 5)
#define DISABLE_GATE()			palClearPad(GPIOB, 5)
#define DCCAL_ON()
#define DCCAL_OFF()
// Fault when the driver pulls nFAULT low, when the e-stop loop is open (the loop is in series with
// the driver's enable pin; PB12 reads the level that actually reaches it), or while the driver still
// has to be reconfigured after the loop closed again (it wakes up with default registers).
#define IS_DRV_FAULT()			hw_cmdrive_drv_fault()

#define LED_GREEN_GPIO			GPIOB
#define LED_GREEN_PIN			3
#define LED_RED_GPIO			GPIOB
#define LED_RED_PIN				4
#define LED_GREEN_ON()			palSetPad(LED_GREEN_GPIO, LED_GREEN_PIN)
#define LED_GREEN_OFF()			palClearPad(LED_GREEN_GPIO, LED_GREEN_PIN)
#define LED_RED_ON()			palSetPad(LED_RED_GPIO, LED_RED_PIN)
#define LED_RED_OFF()			palClearPad(LED_RED_GPIO, LED_RED_PIN)

// AUX output switches the 12 V fan connector (use "AUX output mode: on above 50 C FET temperature")
#define AUX_GPIO				GPIOC
#define AUX_PIN					14
#define AUX_ON()				palSetPad(AUX_GPIO, AUX_PIN)
#define AUX_OFF()				palClearPad(AUX_GPIO, AUX_PIN)

// Board-specific inputs
#define ESTOP_SENSE_GPIO		GPIOB	// high = driver enabled (e-stop loop closed)
#define ESTOP_SENSE_PIN			12
#define LC_DRDY_GPIO			GPIOA	// NAU7802 data-ready
#define LC_DRDY_PIN				15
// PB6 (the servo/ICU input) carries the brake-chopper command: icu-width / icu-period give its duty.

/*
 * ADC Vector
 *
 * 0:   IN0     SENS1
 * 1:   IN1     SENS2
 * 2:   IN2     SENS3
 * 3:   IN10    CURR1
 * 4:   IN11    CURR2
 * 5:   IN12    CURR3
 * 6:   IN5     ADC_EXT1 (shared with the SPI encoder port)
 * 7:   IN6     ADC_EXT2 (shared with the SPI encoder port)
 * 8:   IN3     TEMP_MOS
 * 9:   IN14    TEMP_MOTOR
 * 10:  IN15    (not connected)
 * 11:  IN13    AN_IN (bus voltage)
 * 12:  Vrefint
 * 13:  IN0     SENS1
 * 14:  IN1     SENS2
 */

#define HW_ADC_CHANNELS			15
#define HW_ADC_INJ_CHANNELS		3
#define HW_ADC_NBR_CONV			5

// ADC Indexes
#define ADC_IND_SENS1			0
#define ADC_IND_SENS2			1
#define ADC_IND_SENS3			2
#define ADC_IND_CURR1			3
#define ADC_IND_CURR2			4
#define ADC_IND_CURR3			5
#define ADC_IND_VIN_SENS		11
#define ADC_IND_EXT				6
#define ADC_IND_EXT2			7
#define ADC_IND_TEMP_MOS		8
#define ADC_IND_TEMP_MOTOR		9
#define ADC_IND_VREFINT			12

// Component parameters (can be overridden)
#ifndef V_REG
#define V_REG					3.3
#endif
#ifndef VIN_R1
#define VIN_R1					56000.0
#endif
#ifndef VIN_R2
#define VIN_R2					2200.0
#endif
#ifndef CURRENT_AMP_GAIN
#define CURRENT_AMP_GAIN		10.0
#endif
#ifndef CURRENT_SHUNT_RES
#define CURRENT_SHUNT_RES		0.001
#endif

// Input voltage
#define GET_INPUT_VOLTAGE()		((V_REG / 4095.0) * (float)ADC_Value[ADC_IND_VIN_SENS] * ((VIN_R1 + VIN_R2) / VIN_R2))

// NTC thermistors: FET sensor from 3.3 V to the ADC pin with 10k to ground (B = 3380 K)
#define NTC_RES(adc_val)		((4095.0 * 10000.0) / adc_val - 10000.0)
#define NTC_TEMP(adc_ind)		(1.0 / ((logf(NTC_RES(ADC_Value[adc_ind]) / 10000.0) / 3380.0) + (1.0 / 298.15)) - 273.15)

// Motor sensor from the ADC pin to ground with 10k to 3.3 V
#define NTC_RES_MOTOR(adc_val)	(10000.0 / ((4095.0 / (float)adc_val) - 1.0))
#define NTC_TEMP_MOTOR(beta)	(1.0 / ((logf(NTC_RES_MOTOR(ADC_Value[ADC_IND_TEMP_MOTOR]) / 10000.0) / beta) + (1.0 / 298.15)) - 273.15)

// Voltage on ADC channel
#define ADC_VOLTS(ch)			((float)ADC_Value[ch] / 4096.0 * V_REG)

// Double samples in beginning and end for positive current measurement.
#ifndef CURR1_DOUBLE_SAMPLE
#define CURR1_DOUBLE_SAMPLE		0
#endif
#ifndef CURR2_DOUBLE_SAMPLE
#define CURR2_DOUBLE_SAMPLE		0
#endif
#ifndef CURR3_DOUBLE_SAMPLE
#define CURR3_DOUBLE_SAMPLE		0
#endif

// COMM-port ADC GPIOs
#define HW_ADC_EXT_GPIO			GPIOA
#define HW_ADC_EXT_PIN			5
#define HW_ADC_EXT2_GPIO		GPIOA
#define HW_ADC_EXT2_PIN			6

// UART peripheral (the app UART shares its pins with I2C: leave the UART app off when the
// load-cell ADC is in use)
#define HW_UART_DEV				SD3
#define HW_UART_GPIO_AF			GPIO_AF_USART3
#define HW_UART_TX_PORT			GPIOB
#define HW_UART_TX_PIN			10
#define HW_UART_RX_PORT			GPIOB
#define HW_UART_RX_PIN			11

// Permanent UART peripheral: the ESP32-C3 radio
#define HW_UART_P_BAUD			115200
#define HW_UART_P_DEV			SD4
#define HW_UART_P_GPIO_AF		GPIO_AF_UART4
#define HW_UART_P_TX_PORT		GPIOC
#define HW_UART_P_TX_PIN		10
#define HW_UART_P_RX_PORT		GPIOC
#define HW_UART_P_RX_PIN		11

// ICU peripheral for servo decoding (wired to the brake-chopper command)
#define HW_USE_SERVO_TIM4
#define HW_ICU_TIMER			TIM4
#define HW_ICU_TIM_CLK_EN()		RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM4, ENABLE)
#define HW_ICU_DEV				ICUD4
#define HW_ICU_CHANNEL			ICU_CHANNEL_1
#define HW_ICU_GPIO_AF			GPIO_AF_TIM4
#define HW_ICU_GPIO				GPIOB
#define HW_ICU_PIN				6

// I2C peripheral: NAU7802 load-cell ADC (address 0x2A) and the I2C connector
#define HW_I2C_DEV				I2CD2
#define HW_I2C_GPIO_AF			GPIO_AF_I2C2
#define HW_I2C_SCL_PORT			GPIOB
#define HW_I2C_SCL_PIN			10
#define HW_I2C_SDA_PORT			GPIOB
#define HW_I2C_SDA_PIN			11

// Hall/encoder pins (sensor connector)
#define HW_HALL_ENC_GPIO1		GPIOC
#define HW_HALL_ENC_PIN1		6
#define HW_HALL_ENC_GPIO2		GPIOC
#define HW_HALL_ENC_PIN2		7
#define HW_HALL_ENC_GPIO3		GPIOC
#define HW_HALL_ENC_PIN3		8
#define HW_ENC_TIM				TIM3
#define HW_ENC_TIM_AF			GPIO_AF_TIM3
#define HW_ENC_TIM_CLK_EN()		RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE)
#define HW_ENC_EXTI_PORTSRC		EXTI_PortSourceGPIOC
#define HW_ENC_EXTI_PINSRC		EXTI_PinSource8
#define HW_ENC_EXTI_LINE		EXTI_Line8
#define HW_ENC_TIM_ISR_CH		TIM3_IRQn
#define HW_ENC_TIM_ISR_VEC		TIM3_IRQHandler

// SPI pins (encoder connector: MT6835, AS5x47U, MA782, BiSS-C)
#define HW_SPI_DEV				SPID1
#define HW_SPI_GPIO_AF			GPIO_AF_SPI1
#define HW_SPI_PORT_NSS			GPIOA
#define HW_SPI_PIN_NSS			4
#define HW_SPI_PORT_SCK			GPIOA
#define HW_SPI_PIN_SCK			5
#define HW_SPI_PORT_MOSI		GPIOA
#define HW_SPI_PIN_MOSI			7
#define HW_SPI_PORT_MISO		GPIOA
#define HW_SPI_PIN_MISO			6

// SPI for the gate driver
#define DRV8323S_MOSI_GPIO		GPIOC
#define DRV8323S_MOSI_PIN		12
#define DRV8323S_MISO_GPIO		GPIOD
#define DRV8323S_MISO_PIN		2
#define DRV8323S_SCK_GPIO		GPIOC
#define DRV8323S_SCK_PIN		13
#define DRV8323S_CS_GPIO		GPIOC
#define DRV8323S_CS_PIN			9

// Measurement macros
#define ADC_V_L1				ADC_Value[ADC_IND_SENS1]
#define ADC_V_L2				ADC_Value[ADC_IND_SENS2]
#define ADC_V_L3				ADC_Value[ADC_IND_SENS3]
#define ADC_V_ZERO				(ADC_Value[ADC_IND_VIN_SENS] / 2)

// Macros
#define READ_HALL1()			palReadPad(HW_HALL_ENC_GPIO1, HW_HALL_ENC_PIN1)
#define READ_HALL2()			palReadPad(HW_HALL_ENC_GPIO2, HW_HALL_ENC_PIN2)
#define READ_HALL3()			palReadPad(HW_HALL_ENC_GPIO3, HW_HALL_ENC_PIN3)

// MCU dead time on top of the driver's own 100 ns handshake
#define HW_DEAD_TIME_NSEC		460.0

// Default setting overrides for a 48 V supply with the hardware brake chopper at 55.5-57.8 V
#ifndef MCCONF_L_MIN_VOLTAGE
#define MCCONF_L_MIN_VOLTAGE			20.0
#endif
#ifndef MCCONF_L_MAX_VOLTAGE
#define MCCONF_L_MAX_VOLTAGE			61.0	// fault above the chopper's turn-on point: it means the brake resistor is missing
#endif
#ifndef MCCONF_DEFAULT_MOTOR_TYPE
#define MCCONF_DEFAULT_MOTOR_TYPE		MOTOR_TYPE_FOC
#endif
#ifndef MCCONF_FOC_F_ZV
#define MCCONF_FOC_F_ZV					40000.0	// 20 kHz switching (low-side shunts: one control cycle per PWM period)
#endif
#ifndef MCCONF_L_CURRENT_MAX
#define MCCONF_L_CURRENT_MAX			40.0
#endif
#ifndef MCCONF_L_CURRENT_MIN
#define MCCONF_L_CURRENT_MIN			-40.0
#endif
#ifndef MCCONF_L_IN_CURRENT_MAX
#define MCCONF_L_IN_CURRENT_MAX			12.0	// what a 600 W supply delivers continuously
#endif
#ifndef MCCONF_L_IN_CURRENT_MIN
#define MCCONF_L_IN_CURRENT_MIN			-17.0	// what the 3.3 ohm brake resistor can absorb
#endif
#ifndef MCCONF_L_MAX_ABS_CURRENT
#define MCCONF_L_MAX_ABS_CURRENT		120.0
#endif
#ifndef MCCONF_L_MAX_DUTY
#define MCCONF_L_MAX_DUTY				0.95	// low-side current sensing needs low-side on-time
#endif
#ifndef MCCONF_M_DRV8301_OC_ADJ
#define MCCONF_M_DRV8301_OC_ADJ			10		// VDS trip 0.2 V: 110-180 A with these FETs
#endif
#ifndef MCCONF_L_LIM_TEMP_FET_START
#define MCCONF_L_LIM_TEMP_FET_START		80.0
#endif
#ifndef MCCONF_L_LIM_TEMP_FET_END
#define MCCONF_L_LIM_TEMP_FET_END		100.0
#endif

// Setting limits
#define HW_LIM_CURRENT			-100.0, 100.0
#define HW_LIM_CURRENT_IN		-60.0, 60.0
#define HW_LIM_CURRENT_ABS		0.0, 140.0
#define HW_LIM_VIN				12.0, 66.0
#define HW_LIM_ERPM				-200e3, 200e3
#define HW_LIM_DUTY_MIN			0.0, 0.1
#define HW_LIM_DUTY_MAX			0.0, 0.96
#define HW_LIM_TEMP_FET			-40.0, 110.0

// Functions
bool hw_cmdrive_drv_fault(void);

#endif /* HW_CMDRIVE_H_ */
