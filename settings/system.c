#include "config.h"
#include "system.h"

#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL / 1000UL) // 500 ticks @ 8MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

#define T1_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 8UL / 1000UL) // 250 ticks @ 8MHz, 1:8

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

// ---------------------------------------------------------------------------
// Timer1 timebase
// ---------------------------------------------------------------------------
static unsigned int t1_last = 0;    // TMR1 value at the previous call
static unsigned int t1_rem  = 0;    // leftover ticks (< 1ms) carried to next call

static unsigned int Timer1_Read(void) {
    // RD16 = 1: reading TMR1L latches TMR1H, so read LOW byte first
    unsigned char lo = TMR1L;
    unsigned char hi = TMR1H;
    return ((unsigned int)hi << 8) | lo;
}

void Timebase_Init(void) {
    T1CON = 0b10110000;     // RD16 = 1, 1:8 prescaler, Fosc/4, OFF
    TMR1H = 0;              // (write H first: it goes to the buffer)
    TMR1L = 0;
    PIE1bits.TMR1IE = 0;    // polling only, no interrupt
    T1CONbits.TMR1ON = 1;

    t1_last = 0;
    t1_rem  = 0;
}

unsigned int Timebase_ElapsedMs(void) {
    unsigned int now  = Timer1_Read();
    unsigned int diff = now - t1_last;  // unsigned math handles the 16-bit wrap
    unsigned long total = (unsigned long)t1_rem + diff;   // long: avoid 16-bit overflow

    t1_last = now;
    t1_rem  = (unsigned int)(total % T1_TICKS_1MS);
    return (unsigned int)(total / T1_TICKS_1MS);
}
