#ifndef LED_H
#define LED_H

// ============================================================================
// Tilt indicator LEDs on RD0 ~ RD3 (left/right and front/back are independent)
//   RD0 = 1, RD1 = 0 : LEFT       RD2 = 1, RD3 = 0 : FRONT
//   RD0 = 0, RD1 = 1 : RIGHT      RD2 = 0, RD3 = 1 : BACK
//   both 0           : level on that axis
// ============================================================================

void LED_Init(void);

// lr / fb : TILT_NONE / TILT_NEG / TILT_POS (see tilt.h)
void LED_ShowTilt(unsigned char lr, unsigned char fb);

#endif // LED_H
