#include "config.h"
#include "uart.h"

void UART_Init(void) {
    TRISCbits.TRISC6 = 1; // Pin 25: RC6 = TX (datasheet: set both TRISC<7:6>, EUSART takes over)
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
