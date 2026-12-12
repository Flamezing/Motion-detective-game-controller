#ifndef LED_H
#define LED_H

// ============================================================================
// Status LED on RD0 (Pin 19), controlled by the RB0 button
//   short press : ON <-> OFF   (while blinking: stop blinking -> OFF)
//   long press  : start blinking   (while blinking: stop blinking -> stay ON)
// ============================================================================

#define LED_BLINK_HALF_MS   250     // ON 250ms / OFF 250ms -> 2Hz blink

void LED_Init(void);

// Call once per main loop
//   evt   : BTN_EVT_NONE / BTN_EVT_SHORT / BTN_EVT_LONG (see button.h)
//   dt_ms : time since last call (Timebase_ElapsedMs)
void LED_StatusUpdate(unsigned char evt, unsigned int dt_ms);

#endif // LED_H
