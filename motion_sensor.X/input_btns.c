#include "input_btns.h"
#include<pic18f4520.h>

void Buttons_Init(void) {
    TRISB |= 0x07;        // RB0, RB1, RB2 as inputs
    INTCON2bits.RBPU = 0; // Enable internal pull-ups (buttons connect pin to GND)
}

uint8_t Buttons_ReadDebounced(void) {
    static uint8_t stable_state = 0;
    static uint8_t last_raw = 0;

    // Invert PORTB because pull-ups make pressed buttons read 0
    uint8_t current_raw = (~PORTB) & 0x07;

    if (current_raw == last_raw) {
        stable_state = current_raw; // Confirmed across 2 consecutive loop ticks
    }
    last_raw = current_raw;

    return stable_state;
}