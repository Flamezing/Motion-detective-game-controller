#ifndef SYSTEM_H
#define SYSTEM_H

// ============================================================================
// System clock & Timer0 millisecond delay
// ============================================================================

void Clock_Init(void);                  // Switch to 8MHz internal oscillator
void delay_ms_T0(unsigned int ms);      // Blocking delay using Timer0

#endif // SYSTEM_H
