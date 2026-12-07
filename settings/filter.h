#ifndef FILTER_H
#define FILTER_H

// ============================================================================
// Low-pass filter (Exponential Moving Average)
//   new_value = old_value + (input - old_value) / FILTER_K
// Each filtered signal needs its own accumulator (int acc).
// ============================================================================

int  LPF_Update(int *acc, int in);      // Feed one sample, returns filtered value
void LPF_Reset(int *acc, int in);       // Set the filter output to 'in' directly

#endif // FILTER_H
