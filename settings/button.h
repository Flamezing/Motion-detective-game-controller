#ifndef BUTTON_H
#define BUTTON_H

// ============================================================================
// Push button on RB0 / INT0 (Pin 33) with EXTERNAL pull-up resistor
//   VDD --[10k]--+-- RB0
//                |
//              [BTN]
//                |
//               GND
//   released -> RB0 = 1,  pressed -> RB0 = 0
//
// Edges are caught by the INT0 external interrupt (see ISR in button.c):
//   released : INT0 armed on the FALLING edge (press)
//   pressed  : INT0 armed on the RISING edge (release)
// After each edge INT0 is switched off for BTN_DEBOUNCE_MS to ignore contact
// bounce, then Button_Update() re-arms it for the opposite edge.
// main() must set INTCONbits.GIE = 1 after Button_Init().
// ============================================================================

#define BTN_DEBOUNCE_MS     40      // ignore INT0 this long after an edge (contact bounce)
#define BTN_LONG_MS         300     // hold time for a long press (0.3s)

// Events returned by Button_Update()
#define BTN_EVT_NONE        0
#define BTN_EVT_SHORT       1       // released before BTN_LONG_MS
#define BTN_EVT_LONG        2       // fired ONCE the moment hold reaches BTN_LONG_MS
                                    // (the release after a long press gives no event)

void Button_Init(void);

// Call once per main loop. dt_ms = time since last call (Timebase_ElapsedMs)
unsigned char Button_Update(unsigned int dt_ms);

#endif // BUTTON_H