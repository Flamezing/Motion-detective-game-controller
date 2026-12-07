// ============================================================================
// PIC18F4520 CONFIGURATION BITS
// Must appear in exactly ONE .c file of the project.
// ============================================================================
#include <xc.h>

#pragma config OSC      = INTIO67       // Internal oscillator, RA6/RA7 as digital I/O
#pragma config WDT      = OFF           // Watchdog Timer disabled
#pragma config LVP      = OFF           // Low-Voltage Programming disabled
#pragma config PBADEN   = OFF           // PORTB<4:0> digital I/O on reset
#pragma config MCLRE    = ON
