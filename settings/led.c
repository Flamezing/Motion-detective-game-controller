#include "config.h"
#include "led.h"
#include "tilt.h"

// LED bit positions on PORTD
#define LED_LEFT        0x01    // RD0 (Pin 19)
#define LED_RIGHT       0x02    // RD1 (Pin 20)
#define LED_FRONT       0x04    // RD2 (Pin 21)
#define LED_BACK        0x08    // RD3 (Pin 22)
#define LED_MASK        0x0F

void LED_Init(void) {
    // RD0 ~ RD3 as LED outputs, RD4 ~ RD7 untouched
    TRISD &= (unsigned char)~LED_MASK;
    LATD  &= (unsigned char)~LED_MASK;  // All 4 LEDs OFF at start
}

void LED_ShowTilt(unsigned char lr, unsigned char fb) {
    unsigned char pattern = 0;

    if (lr == TILT_NEG)      pattern |= LED_LEFT;
    else if (lr == TILT_POS) pattern |= LED_RIGHT;

    if (fb == TILT_NEG)      pattern |= LED_FRONT;
    else if (fb == TILT_POS) pattern |= LED_BACK;

    // Write RD0 ~ RD3 in one go, keep RD4 ~ RD7 unchanged
    LATD = (unsigned char)((LATD & (unsigned char)~LED_MASK) | pattern);
}
