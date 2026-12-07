#include "config.h"
#include "button.h"

static unsigned char btn_stable  = 0;   // debounced level: 1 = pressed
static unsigned char long_fired  = 0;   // long event already sent for this press
static unsigned char debounce_cnt = 0;  // loops in a row raw has differed from stable
static unsigned int  hold_ms     = 0;   // how long the button has been held

void Button_Init(void) {
    TRISBbits.TRISB0  = 1;  // Pin 33: RB0 input
    INTCON2bits.RBPU  = 1;  // Internal PORTB pull-ups OFF (we use an external one)
    // RB0 is also AN12: PBADEN = OFF (config_bits.c) and ADCON1 = 0x0C
    // (gy61.c) both keep it digital, so nothing else to set here.

    btn_stable  = 0;
    long_fired  = 0;
    debounce_cnt = 0;
    hold_ms      = 0;
}

unsigned char Button_Update(unsigned int dt_ms) {
    unsigned char raw = (PORTBbits.RB0 == 0);   // active low: 0 on pin = pressed
    unsigned char evt = BTN_EVT_NONE;

    // 1. Count hold time while the (debounced) button is down
    if (btn_stable && !long_fired) {
        hold_ms += dt_ms;
    }

    // 2. Debounce: accept a new level only after BTN_DEBOUNCE_READS reads in a row
    if (raw != btn_stable) {
        if (++debounce_cnt >= BTN_DEBOUNCE_READS) {
            btn_stable = raw;
            if (btn_stable) {                   // just pressed
                hold_ms    = dt_ms;             // down since at least the previous read
                long_fired = 0;
            } else if (!long_fired) {           // released before long-press time
                evt = BTN_EVT_SHORT;
            }
            debounce_cnt = 0;
        }
    } else {
        debounce_cnt = 0;
    }

    // 3. Long press fires while still holding, so the LED reacts right at 0.3s
    if (btn_stable && !long_fired && hold_ms >= BTN_LONG_MS) {
        long_fired = 1;
        evt = BTN_EVT_LONG;
    }

    return evt;
}
