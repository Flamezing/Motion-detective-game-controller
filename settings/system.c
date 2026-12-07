#include "config.h"
#include "system.h"

#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL / 1000UL) // 500 ticks @ 8MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

void Clock_Init(void) {
    OSCCON = 0x72; // IRCF = 111 (8MHz), SCS = 10 (internal oscillator block)
}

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
