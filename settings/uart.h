#ifndef UART_H
#define UART_H

// ============================================================================
// EUSART (9600 Baud @ 8MHz, 8-N-1, TX only)
//   Pin 25: RC6 = TX
//   Pin 26: RC7 = RX
// ============================================================================

void UART_Init(void);
void UART_WriteChar(char c);
void UART_WriteString(const char *str);
void UART_WriteInt(int val);

#endif // UART_H
