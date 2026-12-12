#ifndef TILT_H
#define TILT_H

// ============================================================================
// Tilt detection (hysteresis + confirm count)
//   Left / Right uses dZ:  negative = LEFT,  positive = RIGHT
//   Front / Back uses dY:  negative = FRONT, positive = BACK
// ============================================================================

// Tilt state of one axis
#define TILT_NONE       0
#define TILT_NEG        1       // delta went negative
#define TILT_POS        2       // delta went positive

// Confirmed state of one axis: only switches after the same new state
// has been seen CONFIRM_COUNT loops in a row (rejects short spikes).
typedef struct {
    unsigned char state;    // confirmed state (drives the LEDs)
    unsigned char pending;  // candidate new state
    unsigned char count;    // how many loops in a row pending was seen
} TiltAxis;

// Hysteresis decision for one sample (returns TILT_NONE / TILT_NEG / TILT_POS)
unsigned char Tilt_GetLR(unsigned char state, int dz);  // Left / Right from dZ
unsigned char Tilt_GetFB(unsigned char state, int dy);  // Front / Back from dY

void TiltAxis_Init(TiltAxis *a);
void TiltAxis_Confirm(TiltAxis *a, unsigned char next);

#endif // TILT_H
