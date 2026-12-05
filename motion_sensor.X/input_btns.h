#ifndef INPUT_BTNS_H
#define INPUT_BTNS_H

#include <xc.h>
#include <stdint.h>

#define BTN_ACTION_A  (1 << 0) // RB0 (e.g., Swing/Serve/Confirm)
#define BTN_ACTION_B  (1 << 1) // RB1 (e.g., Jump/Block/Back)
#define BTN_CALIBRATE (1 << 2) // RB2 (e.g., Re-center controller)

void Buttons_Init(void);
uint8_t Buttons_ReadDebounced(void);

#endif