#ifndef CONFIG_H
#define CONFIG_H

// ============================================================================
// Shared settings for every module
// ============================================================================
#include <xc.h>

#define _XTAL_FREQ      8000000UL   // 8MHz internal oscillator (see Clock_Init)

#define LOOP_DT_MS      20          // fixed 20ms per main loop (50Hz), see Loop_WaitPeriod

// UART output format
//   1 : game mode  - one short line EVERY loop, for the Python game
//                    "G,<dY>,<dZ>,<btn>\r\n"   btn: 0 none, 1 short, 2 long
//                    e.g. "G,23,-41,0"  (<= 15 chars -> <= ~16ms @ 9600,
//                    fits in one 20ms loop -> 50 lines/s)
//   0 : debug mode - readable line every ~140ms + "[BTN] ..." lines (PuTTY / screen)
#define UART_GAME_MODE  1

#endif // CONFIG_H