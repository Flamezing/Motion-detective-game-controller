#ifndef GY61_H
#define GY61_H

// ============================================================================
// GY-61 (ADXL335) accelerometer on the ADC
//   Pin 2: AN0 = X_OUT
//   Pin 3: AN1 = Y_OUT
//   Pin 4: AN2 = Z_OUT
// ============================================================================

// Resting offsets (raw ADC value when the board is level, X pointing up)
#define OFFSET_X        415
#define OFFSET_Y        350
#define OFFSET_Z        350

void GY61_Init(void);

// Read all 3 axes and return deltas.
//   dx           : raw X delta (shows VDD drift, not corrected)
//   dy_n / dz_n  : Y / Z deltas after ratiometric correction against X
void GY61_ReadCorrected(int *dx, int *dy_n, int *dz_n);

#endif // GY61_H
