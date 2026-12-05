#include "uart_comm.h"
#include<pic18f4520.h>
#include <stdio.h>

void UART_Init(void) {
    TRISCbits.TRISC6 = 0; // TX output
    TRISCbits.TRISC7 = 1; // RX input
    SPBRG = 51;           // 9600 baud @ 8MHz
    TXSTAbits.BRGH = 1;
    TXSTAbits.SYNC = 0;
    RCSTAbits.SPEN = 1;
    TXSTAbits.TXEN = 1;
    RCSTAbits.CREN = 1;   // Enable continuous receive for game sync commands
}

static void UART_WriteString(const char *str) {
    while (*str) {
        while (!TXSTAbits.TRMT);
        TXREG = *str++;
    }
}

// Sends framed packet: $<dynX>,<dynY>,<dynZ>,<swingID>,<btnMask>#\r\n
void UART_SendControllerPacket(const GY61_Sensor_t *sensor, uint8_t buttons) {
    char packet[48];
    sprintf(packet, "$%d,%d,%d,%u,%u#\r\n",
            sensor->dyn_x,
            sensor->dyn_y,
            sensor->dyn_z,
            (uint8_t)sensor->last_swing,
            buttons);
    UART_WriteString(packet);
}

// Non-blocking check for commands sent from your PC game
HostCommand_t UART_CheckHostCommand(void) {
    if (RCSTAbits.OERR) { // Clear overrun error if buffer overflowed
        RCSTAbits.CREN = 0;
        RCSTAbits.CREN = 1;
    }

    if (PIR1bits.RCIF) {
        char cmd = RCREG;
        if (cmd == 'P') {
            UART_WriteString("$ACK#\r\n"); // Sync handshake response
            return CMD_SYNC_PING;
        }
        if (cmd == 'C') {
            return CMD_RECALIBRATE;
        }
    }
    return CMD_NONE;
}