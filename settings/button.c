#include "config.h"
#include "button.h"

static volatile unsigned char isr_edge = 0;   // set by the ISR: INT0 caught an edge

static unsigned char btn_down   = 0;    // debounced level: 1 = pressed
static unsigned char long_fired = 0;    // long event already sent for this press
static unsigned int  hold_ms    = 0;    // how long the button has been held
static unsigned int  lock_ms    = 0;    // > 0: INT0 off, ignoring contact bounce

// ---------------------------------------------------------------------------
// Interrupt service routine
//   IPEN = 0 (no priority levels), so every interrupt comes here. INT0 is the
//   only interrupt this project enables. If you add another one later, check
//   its flag in this same function: XC8 allows only one ISR in this mode.
// ---------------------------------------------------------------------------
void __interrupt() ISR(void) {
    if (INTCONbits.INT0IE && INTCONbits.INT0IF) {
        INTCONbits.INT0IF = 0;
        INTCONbits.INT0IE = 0;  // ignore bounce; Button_Update re-arms after BTN_DEBOUNCE_MS
        isr_edge = 1;
    }
}

// Arm INT0 for the next edge: falling (press) while released,
// rising (release) while pressed
static void INT0_Arm(void) {
    INTCON2bits.INTEDG0 = btn_down ? 1 : 0;
    INTCONbits.INT0IF   = 0;    // changing INTEDG0 can set INT0IF: clear it first
    INTCONbits.INT0IE   = 1;
}

// The debounced level changed: update state, start the bounce lockout,
// return the event it causes
static unsigned char Btn_Flip(void) {
    btn_down ^= 1;
    lock_ms = BTN_DEBOUNCE_MS;

    if (btn_down) {                     // just pressed
        hold_ms    = 0;
        long_fired = 0;
        return BTN_EVT_NONE;
    }
    return long_fired ? BTN_EVT_NONE    // release after a long press: no event
                      : BTN_EVT_SHORT;  // released before long-press time
}

void Button_Init(void) {
    TRISBbits.TRISB0  = 1;  // Pin 33: RB0 / INT0 input
    INTCON2bits.RBPU  = 1;  // Internal PORTB pull-ups OFF (we use an external one)
    // RB0 is also AN12: PBADEN = OFF (config_bits.c) and ADCON1 = 0x0C
    // (gy61.c) both keep it digital, so nothing else to set here.

    RCONbits.IPEN     = 0;  // no interrupt priority levels
    INTCONbits.INT0IE = 0;  // armed by the first Button_Update calls (see lock_ms)
    INTCONbits.INT0IF = 0;

    btn_down   = 0;
    long_fired = 0;
    hold_ms    = 0;
    lock_ms    = BTN_DEBOUNCE_MS;   // first arm checks the real pin level,
                                    // so a button held at power-up is seen too
    isr_edge   = 0;
}

unsigned char Button_Update(unsigned int dt_ms) {
    unsigned char evt = BTN_EVT_NONE;

    // 1. Count hold time while the (debounced) button is down
    if (btn_down && !long_fired) {
        hold_ms += dt_ms;
    }

    if (isr_edge) {
        // 2. INT0 caught an edge since the last loop.
        //    INT0IE is 0 now, so the ISR cannot touch isr_edge meanwhile.
        isr_edge = 0;
        evt = Btn_Flip();
    } else if (lock_ms) {
        // 3. Bounce lockout: wait, then re-arm INT0 for the opposite edge
        lock_ms = (dt_ms >= lock_ms) ? 0 : (unsigned int)(lock_ms - dt_ms);
        if (lock_ms == 0) {
            if ((PORTBbits.RB0 == 0) != btn_down) {
                // The pin changed during the lockout (very short tap):
                // that edge is already gone, so handle it here
                evt = Btn_Flip();
            } else {
                INT0_Arm();
            }
        }
    }

    // 4. Long press fires while still holding, so the LED reacts right at 0.3s
    if (btn_down && !long_fired && hold_ms >= BTN_LONG_MS) {
        long_fired = 1;
        evt = BTN_EVT_LONG;
    }

    return evt;
}