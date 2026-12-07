#include "tilt.h"

//   *_ON  : threshold to enter the tilt state
//   *_OFF : threshold to leave it (hysteresis, prevents LED flicker)
#define LR_NEG_ON       (-35)       // left
#define LR_NEG_OFF      (-20)
#define LR_POS_ON       45          // right
#define LR_POS_OFF      30

// (If FRONT / BACK come out reversed, swap LED_FRONT / LED_BACK in led.c)
#define FB_NEG_ON       (-35)       // front
#define FB_NEG_OFF      (-15)
#define FB_POS_ON       40          // back
#define FB_POS_OFF      25

#define CONFIRM_COUNT   5           // 5 * 20ms = 100ms

// Update the tilt state of one axis with hysteresis.
//   state : current state (TILT_NONE / TILT_NEG / TILT_POS)
//   d     : delta value of this axis
// Returns the new state.
static unsigned char Tilt_Update(unsigned char state, int d,
                                 int neg_on, int neg_off, int pos_on, int pos_off) {
    switch (state) {
        case TILT_NEG:
            if (d >= pos_on)       return TILT_POS;
            if (d > neg_off)       return TILT_NONE;   // tilted back past neg_off
            return TILT_NEG;

        case TILT_POS:
            if (d <= neg_on)       return TILT_NEG;
            if (d < pos_off)       return TILT_NONE;   // tilted back past pos_off
            return TILT_POS;

        default: // TILT_NONE
            if (d <= neg_on)       return TILT_NEG;
            if (d >= pos_on)       return TILT_POS;
            return TILT_NONE;
    }
}

unsigned char Tilt_GetLR(unsigned char state, int dz) {
    return Tilt_Update(state, dz, LR_NEG_ON, LR_NEG_OFF, LR_POS_ON, LR_POS_OFF);
}

unsigned char Tilt_GetFB(unsigned char state, int dy) {
    return Tilt_Update(state, dy, FB_NEG_ON, FB_NEG_OFF, FB_POS_ON, FB_POS_OFF);
}

void TiltAxis_Init(TiltAxis *a) {
    a->state   = TILT_NONE;
    a->pending = TILT_NONE;
    a->count   = 0;
}

void TiltAxis_Confirm(TiltAxis *a, unsigned char next) {
    if (next == a->state) {
        a->pending = next;      // back to the current state: drop the candidate
        a->count   = 0;
    } else if (next == a->pending) {
        if (++a->count >= CONFIRM_COUNT) {
            a->state = next;    // seen long enough: accept it
            a->count = 0;
        }
    } else {
        a->pending = next;      // a different candidate: start counting again
        a->count   = 1;
    }
}
