#include "config.h"
#include "led.h"
#include "button.h"

#define LED_STATUS      0x01    // RD0 (Pin 19): button status LED

// Status LED modes
#define STATUS_OFF      0
#define STATUS_ON       1
#define STATUS_BLINK    2

static unsigned char status_mode = STATUS_OFF;
static unsigned char blink_on    = 0;   // current ON/OFF phase while blinking
static unsigned int  blink_ms    = 0;   // time spent in the current phase

void LED_Init(void) {
    // RD0 as LED output, RD1 ~ RD7 untouched
    TRISD &= (unsigned char)~LED_STATUS;
    LATD  &= (unsigned char)~LED_STATUS;    // LED OFF at start

    status_mode = STATUS_OFF;
    blink_on    = 0;
    blink_ms    = 0;
}

void LED_StatusUpdate(unsigned char evt, unsigned int dt_ms) {
    // 1. Button event -> change mode
    if (evt == BTN_EVT_SHORT) {
        if (status_mode == STATUS_OFF) status_mode = STATUS_ON;
        else                           status_mode = STATUS_OFF;   // ON or BLINK -> OFF
    } else if (evt == BTN_EVT_LONG) {
        if (status_mode == STATUS_BLINK) {
            status_mode = STATUS_ON;                                // stop blinking, stay lit
        } else {
            status_mode = STATUS_BLINK;
            blink_on    = 1;                                        // start with LED lit
            blink_ms    = 0;
        }
    }

    // 2. Blink timing
    if (status_mode == STATUS_BLINK) {
        blink_ms += dt_ms;
        while (blink_ms >= LED_BLINK_HALF_MS) {
            blink_ms -= LED_BLINK_HALF_MS;
            blink_on ^= 1;
        }
    }

    // 3. Drive RD0 only (other PORTD pins unchanged)
    if (status_mode == STATUS_ON || (status_mode == STATUS_BLINK && blink_on)) {
        LATD |= LED_STATUS;
    } else {
        LATD &= (unsigned char)~LED_STATUS;
    }
}
