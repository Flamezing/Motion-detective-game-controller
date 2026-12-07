#include "filter.h"

#define FILTER_K        4       // 1/4 weight per sample -> ~80ms time constant @ 50Hz

// acc holds the filtered value * FILTER_K to keep the fraction (no rounding drift).
// Returns the filtered value.

// Exponential movement average (EMA) : new_value = old_value + (input - old_value) / FILTER_K
// *k   ->  k * new_value = k * old_value + (input - old_value)     ( *k to reserve decimal part)
//  ->  acc_new = acc_old + input - (acc_old / FILTER_K)
int LPF_Update(int *acc, int in) {
    *acc += in - (*acc / FILTER_K);
    return *acc / FILTER_K;
}

void LPF_Reset(int *acc, int in) {
    *acc = in * FILTER_K;
}
