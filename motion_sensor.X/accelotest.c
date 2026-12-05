#include <xc.h>
#include <pic18f4520.h>

// ============================================================================
// 1. PIC18F4520 CONFIGURATION BITS
// ============================================================================
#pragma config OSC = INTIO67    // Internal oscillator, RA6/RA7 as digital I/O
#pragma config WDT = OFF        // Watchdog Timer disabled
#pragma config LVP = OFF        // Low-Voltage Programming disabled
#pragma config PBADEN = OFF     // PORTB<4:0> digital I/O on reset

#define _XTAL_FREQ      8000000UL
#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL / 1000UL) // 500 ticks @ 8MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

// ============================================================================
// 2. TIMER0 1MS DELAY
// ============================================================================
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

// ============================================================================
// 3. UART SETUP & NUMBER PRINTING (9600 Baud @ 8MHz)
// ============================================================================
void UART_Init(void) {
    TRISCbits.TRISC6 = 0; // Pin 25: RC6 = TX
    TRISCbits.TRISC7 = 1; // Pin 26: RC7 = RX
    SPBRG = 51;           // 9600 baud @ 8MHz
    TXSTAbits.BRGH = 1;
    TXSTAbits.SYNC = 0;
    RCSTAbits.SPEN = 1;
    TXSTAbits.TXEN = 1;
}

void UART_WriteChar(char c) {
    while (!TXSTAbits.TRMT);
    TXREG = c;
}

void UART_WriteString(const char *str) {
    while (*str) {
        UART_WriteChar(*str++);
    }
}

void UART_WriteInt(int val) {
    char buf[7];
    unsigned char i = 0;

    if (val < 0) {
        UART_WriteChar('-');
        val = -val;
    }
    if (val == 0) {
        UART_WriteChar('0');
        return;
    }
    while (val > 0) {
        buf[i++] = (char)((val % 10) + '0');
        val /= 10;
    }
    while (i > 0) {
        UART_WriteChar(buf[--i]);
    }
}

// ============================================================================
// 4. GY-61 ADC SETUP & CHANNEL READER
// ============================================================================
void GY61_Init(void) {
    TRISAbits.TRISA0 = 1; // Pin 2: AN0 (X_OUT)
    TRISAbits.TRISA1 = 1; // Pin 3: AN1 (Y_OUT)
    TRISAbits.TRISA2 = 1; // Pin 4: AN2 (Z_OUT)
    ADCON1 = 0x0C;        // AN0, AN1, AN2 analog; rest digital; Vref = VDD/VSS
    ADCON2 = 0xA9;        // Right justified, 12 TAD, FOSC/8
    ADCON0bits.ADON = 1;  // Turn on ADC
}

unsigned int GY61_ReadChannel(unsigned char channel) {
    volatile unsigned char i;
    ADCON0bits.CHS = channel;
    for (i = 0; i < 15; i++); // ~20us settling time
    ADCON0bits.GO = 1;
    while (ADCON0bits.GO);
    return (((unsigned int)ADRESH << 8) + ADRESL);
}

// ============================================================================
// 5. MAIN ENTRY POINT
// ============================================================================
void main(void) {
    OSCCON = 0x72; // 8MHz internal clock

    UART_Init();
    GY61_Init();

    // Configure RD0 (Pin 19), RD1 (Pin 20), RD2 (Pin 21), RD3 (Pin 22) as LED outputs
    TRISDbits.TRISD0 = 0;
    TRISDbits.TRISD1 = 0;
    TRISDbits.TRISD2 = 0;
    TRISDbits.TRISD3 = 0;
    LATD &= ~0x0F; // Start with RD0, RD1, RD2, RD3 OFF

    delay_ms_T0(200);
    UART_WriteString("\r\nGY-61 XYZ & LED Direction Test Started\r\n");

    while (1) {
        int raw_x = (int)GY61_ReadChannel(0);
        int raw_y = (int)GY61_ReadChannel(1);
        int raw_z = (int)GY61_ReadChannel(2);

        // Fixed resting offsets
        int dx = raw_x - 410;
        int dy = raw_y - 340;
        int dz = raw_z - 340;

        UART_WriteString("RAW X:");
        UART_WriteInt(raw_x);
        UART_WriteString(" Y:");
        UART_WriteInt(raw_y);
        UART_WriteString(" Z:");
        UART_WriteInt(raw_z);

        UART_WriteString("  |  DELTA dX:");
        UART_WriteInt(dx);
        UART_WriteString(" dY:");
        UART_WriteInt(dy);
        UART_WriteString(" dZ:");
        UART_WriteInt(dz);
        UART_WriteString("\r\n");

        // 1. Independent dY indicator on RD0 (Pin 19)
        if (dy <= -20) {
            LATDbits.LATD0 = 1; // RD0 ON
        } else {
            LATDbits.LATD0 = 0; // RD0 OFF
        }

        // 2. Left / Mid / Right LED indicator based on dZ (unchanged)
        if (dz <= -35) {
            // Left: RD3 ON
            LATDbits.LATD3 = 1;
            LATDbits.LATD2 = 0;
            LATDbits.LATD1 = 0;
        } else if (dz >= 60) {
            // Right: RD1 ON
            LATDbits.LATD3 = 0;
            LATDbits.LATD2 = 0;
            LATDbits.LATD1 = 1;
        } else {
            // Mid (-34 to +59): RD2 ON
            LATDbits.LATD3 = 0;
            LATDbits.LATD2 = 1;
            LATDbits.LATD1 = 0;
        }

        delay_ms_T0(150);
    }
}