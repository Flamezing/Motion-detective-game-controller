#ifndef CONFIG_H
#define CONFIG_H

// ============================================================================
// Shared settings for every module
// ============================================================================
#include <xc.h>

#define _XTAL_FREQ      8000000UL   // 8MHz internal oscillator (see Clock_Init)

#define LOOP_DT_MS      20          // 20ms per main loop tick (50Hz)

#endif // CONFIG_H
