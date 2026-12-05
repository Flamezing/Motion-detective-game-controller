#include <xc.h>
#include<pic18f4520.h>
#include "gy61_motion.h"
#include "input_btns.h"
#include "uart_comm.h"

#pragma config OSC = INTIO67 // Internal oscillator, RA6/RA7 as I/O
#pragma config WDT = OFF     // Watchdog timer off
#pragma config LVP = OFF     // Low-voltage programming off
#pragma config PBADEN = OFF  // PORTB<4:0> digital on reset

#define _XTAL_FREQ 8000000
#define LOOP_DT_MS 20        // 20ms = 50 updates per second

#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL)    // With 1:4 prescaler: 62 @ 1MHz, 250 @ 4MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

void delay_ms_T1(unsigned int ms)
{
    T1CON = 0b10100000;                             // 16-bit R/W, Fosc/4, 1:4 prescaler, OFF
    while (ms--)
    {
        TMR1H = (unsigned char)(T0_PRELOAD_1MS >> 8);
        TMR1L = (unsigned char)(T0_PRELOAD_1MS & 0xFF);
        PIR1bits.TMR1IF = 0;
        T1CONbits.TMR1ON = 1;
        while (PIR1bits.TMR1IF == 0);
        T1CONbits.TMR1ON = 0;
    }
}


void main(void) {
    OSCCON = 0x72; // 8MHz internal clock

    GY61_Sensor_t controller_motion;
    uint8_t btn_state = 0;

    // 1. Initialize all modules
    UART_Init();
    Buttons_Init();
    GY61_Init(&controller_motion);

    // 2. Auto-calibrate resting position on power-up
    delay_ms_T1(200);
    GY61_Calibrate(&controller_motion);

    // 3. Main Game Controller Loop
    while (1) {
        // A. Check if the PC game sent a sync or recalibrate request
        HostCommand_t host_cmd = UART_CheckHostCommand();
        if (host_cmd == CMD_RECALIBRATE) {
            GY61_Calibrate(&controller_motion);
        }

        // B. Read buttons & allow manual recalibration via RB2
        btn_state = Buttons_ReadDebounced();
        if (btn_state & BTN_CALIBRATE) {
            GY61_Calibrate(&controller_motion);
        }

        // C. Update accelerometer & detect swings
        GY61_Update(&controller_motion, LOOP_DT_MS);

        // D. Send synchronized packet to PC game
        UART_SendControllerPacket(&controller_motion, btn_state);

        delay_ms_T1(LOOP_DT_MS);
    }
}