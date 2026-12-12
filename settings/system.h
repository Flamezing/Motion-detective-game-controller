#ifndef SYSTEM_H
#define SYSTEM_H

// ============================================================================
// System clock, Timer0 millisecond delay, Timer1 timebase
// ============================================================================

void Clock_Init(void);                  // Switch to 8MHz internal oscillator
void delay_ms_T0(unsigned int ms);      // Blocking delay using Timer0

// Timer1 free-running timebase (4us per tick, wraps every ~262ms)
//   Used to measure real elapsed time per main loop, so button / blink timing
//   stays correct even when a UART print makes one loop longer than 20ms.
//   Timebase_ElapsedMs() must be called at least once every ~262ms.
void Timebase_Init(void);
unsigned int Timebase_ElapsedMs(void);  // ms since the previous call

// Fixed-period main loop (also on Timer1, call after Timebase_Init)
//   Loop_Start()         : mark the start of the first loop
//   Loop_WaitPeriod(ms)  : wait until ms has passed since the loop began,
//                          so every loop takes the same time no matter how
//                          long its work was. ms must be < 262.
//                          Returns 1 if the loop's work already took longer.
void Loop_Start(void);
unsigned char Loop_WaitPeriod(unsigned int period_ms);

#endif // SYSTEM_H