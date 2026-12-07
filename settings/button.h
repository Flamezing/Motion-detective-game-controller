#ifndef BUTTON_H
#define BUTTON_H

// ============================================================================
// Push button on RB0 (Pin 33) with EXTERNAL pull-up resistor
//   VDD --[10k]--+-- RB0
//                |
//              [BTN]
//                |
//               GND
//   released -> RB0 = 1,  pressed -> RB0 = 0
// ============================================================================

#define BTN_DEBOUNCE_READS  2       // new level must be read this many loops in a row
                                    // (~2 x 20ms = 40ms, filters contact bounce)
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
