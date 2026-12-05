#ifndef GY61_MOTION_H
#define GY61_MOTION_H

#include <xc.h>
#include <stdint.h>

// Gesture state enum
typedef enum {
    SWING_NONE = 0,
    SWING_LEFT,      // Forehand / Left
    SWING_RIGHT,     // Backhand / Right
    SWING_UP,        // Uppercut / Lob
    SWING_DOWN       // Smash / Spike
} SwingDirection_t;

// Main Motion Object (Struct acts like a class instance)
typedef struct {
    // Raw ADC values (0 - 1023)
    uint16_t raw_x, raw_y, raw_z;
    
    // Calibrated resting baseline (0g)
    int16_t zero_x, zero_y, zero_z;
    
    // Dynamic acceleration (raw - zero)
    int16_t dyn_x, dyn_y, dyn_z;
    
    // Detected gesture & cooldown timer
    SwingDirection_t last_swing;
    uint16_t cooldown_ms;
} GY61_Sensor_t;

// Public Functions
void GY61_Init(GY61_Sensor_t *sensor);
void GY61_Calibrate(GY61_Sensor_t *sensor);
void GY61_Update(GY61_Sensor_t *sensor, uint16_t dt_ms);

#endif