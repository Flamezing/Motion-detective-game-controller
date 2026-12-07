#include "config.h"
#include "gy61.h"

void GY61_Init(void) {
    TRISAbits.TRISA0 = 1; // Pin 2: AN0 (X_OUT)
    TRISAbits.TRISA1 = 1; // Pin 3: AN1 (Y_OUT)
    TRISAbits.TRISA2 = 1; // Pin 4: AN2 (Z_OUT)
    ADCON1 = 0x0C;        // AN0, AN1, AN2 analog; rest digital; Vref = VDD/VSS
    ADCON2 = 0xA9;        // Right justified, 12 TAD, FOSC/8
    ADCON0bits.ADON = 1;  // Turn on ADC
}

// Only used inside this file
static unsigned int GY61_ReadChannel(unsigned char channel) {
    volatile unsigned char i;
    ADCON0bits.CHS = channel;
    for (i = 0; i < 15; i++); // ~20us settling time
    ADCON0bits.GO = 1;
    while (ADCON0bits.GO);
    return (((unsigned int)ADRESH << 8) + ADRESL);
}

// Ratiometric correction:
//   when raw_x > OFFSET_X, Y/Z are scaled by OFFSET_X / raw_x, so a VDD (ADC
//   reference) drop that inflates all 3 axes by the same ratio cancels out.
//   X points up (~1g) when level, so tilting can only make raw_x SMALLER.
//   raw_x above OFFSET_X can't come from tilt -> it is VDD error, correct it.
//   raw_x below OFFSET_X is treated as tilt -> no correction (otherwise
//   tilting would shrink dY and inflate dZ).
void GY61_ReadCorrected(int *dx, int *dy_n, int *dz_n) {
    unsigned int raw_x = GY61_ReadChannel(0);
    unsigned int raw_y = GY61_ReadChannel(1);
    unsigned int raw_z = GY61_ReadChannel(2);

    *dx = (int)raw_x - OFFSET_X;

    // VDD drop causes raw_x, y, z increase with same ratio, ratio can be solved by (raw_x / OFFSET_X)
    // If not tilt, raw_x would have its highest value, which means VDD drop only happens when raw_x > OFFSET_X
    if (raw_x > OFFSET_X) {
        raw_y = (unsigned int)(((unsigned long)raw_y * OFFSET_X) / raw_x);      // raw_y / ratio
        raw_z = (unsigned int)(((unsigned long)raw_z * OFFSET_X) / raw_x);      // raw_z / ratio
    }

    *dy_n = (int)raw_y - OFFSET_Y;
    *dz_n = (int)raw_z - OFFSET_Z;
}
