#include "gy61_motion.h"
#include <xc.h>
#include <stdlib.h>
#include<pic18f4520.h>

#define _XTAL_FREQ      8000000UL
#define SWING_THRESHOLD 130
#define SWING_COOLDOWN  300
#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL / 1000UL) // 500 ticks @ 8MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

void delay_ms_T0(unsigned int ms) {
    T0CON = 0b00000001; // 16-bit, Fosc/4, 1:4 prescaler, OFF
    while (ms--) {
        TMR0H = (unsigned char)(T0_PRELOAD_1MS >> 8);
        TMR0L = (unsigned char)(T0_PRELOAD_1MS & 0xFF);
        INTCONbits.TMR0IF = 0;
        T0CONbits.TMR0ON = 1;
        while (INTCONbits.TMR0IF == 0);
        T0CONbits.TMR0ON = 0;
    }
}

static uint16_t Read_ADC_Channel(uint8_t channel) {
    ADCON0bits.CHS = channel;
    for (volatile uint8_t i = 0; i < 15; i++); // ~20us settling time (not 20ms!)
    ADCON0bits.GO = 1;
    while (ADCON0bits.GO);
    return ((ADRESH << 8) + ADRESL);
}

// This function was missing!
void GY61_Init(GY61_Sensor_t *sensor) {
    ADCON1 = 0x0C;        // AN0, AN1, AN2 analog; Vref = VDD/VSS
    ADCON2 = 0xA9;        // Right justified, 12 TAD, FOSC/8
    ADCON0bits.ADON = 1;  // Turn on ADC

    sensor->zero_x = 338; // Default ~1.65V fallback
    sensor->zero_y = 338;
    sensor->zero_z = 410; // ~1g gravity resting on Z
    sensor->cooldown_ms = 0;
    sensor->last_swing = SWING_NONE;
}

void GY61_Calibrate(GY61_Sensor_t *sensor) {
    uint32_t sum_x = 0, sum_y = 0, sum_z = 0;
    for (uint8_t i = 0; i < 32; i++) {
        sum_x += Read_ADC_Channel(0);
        sum_y += Read_ADC_Channel(1);
        sum_z += Read_ADC_Channel(2);
        delay_ms_T0(5);
    }
    sensor->zero_x = (int16_t)(sum_x >> 5); // Divide by 32
    sensor->zero_y = (int16_t)(sum_y >> 5);
    sensor->zero_z = (int16_t)(sum_z >> 5);
}

void GY61_Update(GY61_Sensor_t *sensor, uint16_t dt_ms) {
    // 1. Read raw axes
    sensor->raw_x = Read_ADC_Channel(0);
    sensor->raw_y = Read_ADC_Channel(1);
    sensor->raw_z = Read_ADC_Channel(2);

    // 2. Subtract baseline to isolate movement from gravity
    sensor->dyn_x = (int16_t)sensor->raw_x - sensor->zero_x;
    sensor->dyn_y = (int16_t)sensor->raw_y - sensor->zero_y;
    sensor->dyn_z = (int16_t)sensor->raw_z - sensor->zero_z;

    // 3. Handle cooldown
    if (sensor->cooldown_ms > 0) {
        sensor->cooldown_ms = (sensor->cooldown_ms > dt_ms) ? (sensor->cooldown_ms - dt_ms) : 0;
        sensor->last_swing = SWING_NONE;
        return;
    }

    // 4. Detect dominant swing axis (fast integer approximation, no slow sqrt needed)
    int16_t abs_x = abs(sensor->dyn_x);
    int16_t abs_y = abs(sensor->dyn_y);

    if (abs_x > SWING_THRESHOLD && abs_x > abs_y) {
        sensor->last_swing = (sensor->dyn_x > 0) ? SWING_RIGHT : SWING_LEFT;
        sensor->cooldown_ms = SWING_COOLDOWN;
    } else if (abs_y > SWING_THRESHOLD && abs_y >= abs_x) {
        sensor->last_swing = (sensor->dyn_y > 0) ? SWING_UP : SWING_DOWN;
        sensor->cooldown_ms = SWING_COOLDOWN;
    } else {
        sensor->last_swing = SWING_NONE;
    }
}