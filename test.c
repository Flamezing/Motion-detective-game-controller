#include <xc.h>
#include <pic18f4520.h>

// ============================================================================
// 1. PIC18F4520 CONFIGURATION BITS
// ============================================================================
#pragma config OSC      = INTIO67       // Internal oscillator, RA6/RA7 as digital I/O
#pragma config WDT      = OFF           // Watchdog Timer disabled
#pragma config LVP      = OFF           // Low-Voltage Programming disabled
#pragma config PBADEN   = OFF           // PORTB<4:0> digital I/O on reset
#pragma config MCLRE    = ON

#define _XTAL_FREQ      8000000UL
#define T0_TICKS_1MS    ((_XTAL_FREQ / 4UL) / 4UL / 1000UL) // 500 ticks @ 8MHz
#define T0_PRELOAD_1MS  (65536UL - T0_TICKS_1MS)

#define LOOP_DT_MS      20      // 20ms per loop tick (50Hz)

// Resting offsets (raw ADC value when the board is level)
#define OFFSET_X        415
#define OFFSET_Y        350
#define OFFSET_Z        350

// Software noise handling
//   1. Ratiometric correction: when raw_x > OFFSET_X, Y/Z are scaled by
//      OFFSET_X / raw_x, so a VDD (ADC reference) drop that inflates all 3 axes
//      by the same ratio cancels out.
//      X points up (~1g) when level, so tilting can only make raw_x SMALLER.
//      raw_x above OFFSET_X can't come from tilt -> it is VDD error, correct it.
//      raw_x below OFFSET_X is treated as tilt -> no correction (otherwise
//      tilting would shrink dY and inflate dZ).
//   2. Low-pass filter (EMA): new = old + (in - old) / FILTER_K
//   3. Confirm count: a new tilt state must appear CONFIRM_COUNT loops in a row
#define FILTER_K        4       // 1/4 weight per sample -> ~80ms time constant @ 50Hz
#define CONFIRM_COUNT   5       // 5 * 20ms = 100ms

// Tilt state of one axis
#define TILT_NONE       0
#define TILT_NEG        1       // delta went negative
#define TILT_POS        2       // delta went positive

// Left / Right uses dZ:  negative = LEFT, positive = RIGHT
//   *_ON  : threshold to enter the tilt state
//   *_OFF : threshold to leave it (hysteresis, prevents LED flicker)
#define LR_NEG_ON       (-35)       // left
#define LR_NEG_OFF      (-20)
#define LR_POS_ON       45          // right
#define LR_POS_OFF      30

// Front / Back uses dY:  negative = FRONT, positive = BACK
// (If the LEDs come out reversed, swap LED_FRONT / LED_BACK below)
#define FB_NEG_ON       (-35)
#define FB_NEG_OFF      (-15)
#define FB_POS_ON       40
#define FB_POS_OFF      25

// LED bit positions on PORTD
#define LED_LEFT        0x01    // RD0 (Pin 19)
#define LED_RIGHT       0x02    // RD1 (Pin 20)
#define LED_FRONT       0x04    // RD2 (Pin 21)
#define LED_BACK        0x08    // RD3 (Pin 22)
#define LED_MASK        0x0F

// ============================================================================
// 2. CLOCK & LED INITIALIZATION
// ============================================================================
void Clock_Init(void) {
    OSCCON = 0x72; // IRCF = 111 (8MHz), SCS = 10 (internal oscillator block)
}

void LED_Init(void) {
    // RD0 ~ RD3 as LED outputs, RD4 ~ RD7 untouched
    TRISD &= (unsigned char)~LED_MASK;
    LATD  &= (unsigned char)~LED_MASK;  // All 4 LEDs OFF at start
}

// ============================================================================
// 3. TIMER0 1MS DELAY
// ============================================================================
void delay_ms_T0(unsigned int ms) {
    T0CON = 0b00000001; // 16-bit, Fosc/4, 1:4 prescaler, OFF
    while (ms--) {
        TMR0H = (unsigned char)(T0_PRELOAD_1MS >> 8);
        TMR0L = (unsigned char)(T0_PRELOAD_1MS & 0xFF);
        INTCONbits.TMR0IF = 0;
        T0CONbits.TMR0ON = 1;
        while (INTCONbits.TMR0IF == 0);
        T0CONbits.TMR0ON = 0;
    }
}

// ============================================================================
// 4. UART SETUP & NUMBER PRINTING (9600 Baud @ 8MHz)
// ============================================================================
void UART_Init(void) {
    TRISCbits.TRISC6 = 1; // Pin 25: RC6 = TX (datasheet: set both TRISC<7:6>, EUSART takes over)
    TRISCbits.TRISC7 = 1; // Pin 26: RC7 = RX
    SPBRG = 51;           // 9600 baud @ 8MHz
    TXSTAbits.BRGH = 1;
    TXSTAbits.SYNC = 0;
    RCSTAbits.SPEN = 1;
    TXSTAbits.TXEN = 1;
}

void UART_WriteChar(char c) {
    while (!TXSTAbits.TRMT);
    TXREG = c;
}

void UART_WriteString(const char *str) {
    while (*str) {
        UART_WriteChar(*str++);
    }
}

void UART_WriteInt(int val) {
    char buf[7];
    unsigned char i = 0;

    if (val < 0) {
        UART_WriteChar('-');
        val = -val;
    }
    if (val == 0) {
        UART_WriteChar('0');
        return;
    }
    while (val > 0) {
        buf[i++] = (char)((val % 10) + '0');
        val /= 10;
    }
    while (i > 0) {
        UART_WriteChar(buf[--i]);
    }
}

// ============================================================================
// 5. GY-61 ADC SETUP & CHANNEL READER
// ============================================================================
void GY61_Init(void) {
    TRISAbits.TRISA0 = 1; // Pin 2: AN0 (X_OUT)
    TRISAbits.TRISA1 = 1; // Pin 3: AN1 (Y_OUT)
    TRISAbits.TRISA2 = 1; // Pin 4: AN2 (Z_OUT)
    ADCON1 = 0x0C;        // AN0, AN1, AN2 analog; rest digital; Vref = VDD/VSS
    ADCON2 = 0xA9;        // Right justified, 12 TAD, FOSC/8
    ADCON0bits.ADON = 1;  // Turn on ADC
}

unsigned int GY61_ReadChannel(unsigned char channel) {
    volatile unsigned char i;
    ADCON0bits.CHS = channel;
    for (i = 0; i < 15; i++); // ~20us settling time
    ADCON0bits.GO = 1;
    while (ADCON0bits.GO);
    return (((unsigned int)ADRESH << 8) + ADRESL);
}

// Read all 3 axes and return deltas.
//   dx           : raw X delta (shows VDD drift, not corrected)
//   dy_n / dz_n  : Y / Z deltas after ratiometric correction against X
void GY61_ReadCorrected(int *dx, int *dy_n, int *dz_n) {
    unsigned int raw_x = GY61_ReadChannel(0);
    unsigned int raw_y = GY61_ReadChannel(1);
    unsigned int raw_z = GY61_ReadChannel(2);

    *dx = (int)raw_x - OFFSET_X;

    // VDD drop causes raw_x, y, z increase with same ratio, ratio can be solved by (raw_x / OFFSET_X)
    // If not tilt, raw_x would have its highest value, which means VDD drop only happens when raw_x > OFFSET_X
    if (raw_x > OFFSET_X) {
        raw_y = (unsigned int)(((unsigned long)raw_y * OFFSET_X) / raw_x);      // raw_y / ratio
        raw_z = (unsigned int)(((unsigned long)raw_z * OFFSET_X) / raw_x);      // raw_z / ratio
    }

    *dy_n = (int)raw_y - OFFSET_Y;
    *dz_n = (int)raw_z - OFFSET_Z;
}

// ============================================================================
// 6. LOW-PASS FILTER (Exponential Moving Average)
// ============================================================================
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

// ============================================================================
// 7. TILT DETECTION & LED DISPLAY
// ============================================================================

// Update the tilt state of one axis with hysteresis.
//   state : current state (TILT_NONE / TILT_NEG / TILT_POS)
//   d     : delta value of this axis
// Returns the new state.
unsigned char Tilt_Update(unsigned char state, int d,
                          int neg_on, int neg_off, int pos_on, int pos_off) {
    switch (state) {
        case TILT_NEG:
            if (d >= pos_on)       return TILT_POS;
            if (d > neg_off)       return TILT_NONE;   // tilted back past neg_off
            return TILT_NEG;

        case TILT_POS:
            if (d <= neg_on)       return TILT_NEG;
            if (d < pos_off)       return TILT_NONE;   // tilted back past pos_off
            return TILT_POS;

        default: // TILT_NONE
            if (d <= neg_on)       return TILT_NEG;
            if (d >= pos_on)       return TILT_POS;
            return TILT_NONE;
    }
}

// Left / Right from dZ
unsigned char Tilt_GetLR(unsigned char state, int dz) {
    return Tilt_Update(state, dz, LR_NEG_ON, LR_NEG_OFF, LR_POS_ON, LR_POS_OFF);
}

// Front / Back from dY
unsigned char Tilt_GetFB(unsigned char state, int dy) {
    return Tilt_Update(state, dy, FB_NEG_ON, FB_NEG_OFF, FB_POS_ON, FB_POS_OFF);
}

// Confirmed state of one axis: only switches after the same new state
// has been seen CONFIRM_COUNT loops in a row (rejects short spikes).
typedef struct {
    unsigned char state;    // confirmed state (drives the LEDs)
    unsigned char pending;  // candidate new state
    unsigned char count;    // how many loops in a row pending was seen
} TiltAxis;

void TiltAxis_Init(TiltAxis *a) {
    a->state   = TILT_NONE;
    a->pending = TILT_NONE;
    a->count   = 0;
}

void TiltAxis_Confirm(TiltAxis *a, unsigned char next) {
    if (next == a->state) {
        a->pending = next;      // back to the current state: drop the candidate
        a->count   = 0;
    } else if (next == a->pending) {
        if (++a->count >= CONFIRM_COUNT) {
            a->state = next;    // seen long enough: accept it
            a->count = 0;
        }
    } else {
        a->pending = next;      // a different candidate: start counting again
        a->count   = 1;
    }
}

// Show both axes on RD0 ~ RD3 (left/right and front/back are independent)
//   RD0 = 1, RD1 = 0 : LEFT       RD2 = 1, RD3 = 0 : FRONT
//   RD0 = 0, RD1 = 1 : RIGHT      RD2 = 0, RD3 = 1 : BACK
//   both 0           : level on that axis
void LED_ShowTilt(unsigned char lr, unsigned char fb) {
    unsigned char pattern = 0;

    if (lr == TILT_NEG)      pattern |= LED_LEFT;
    else if (lr == TILT_POS) pattern |= LED_RIGHT;

    if (fb == TILT_NEG)      pattern |= LED_FRONT;
    else if (fb == TILT_POS) pattern |= LED_BACK;

    // Write RD0 ~ RD3 in one go, keep RD4 ~ RD7 unchanged
    LATD = (unsigned char)((LATD & (unsigned char)~LED_MASK) | pattern);
}

// Print one status line to the terminal
void UART_PrintTilt(int dx, int dy, int dz, unsigned char lr, unsigned char fb) {
    UART_WriteString("dX:");
    UART_WriteInt(dx);
    UART_WriteString(" dY:");
    UART_WriteInt(dy);
    UART_WriteString(" dZ:");
    UART_WriteInt(dz);

    UART_WriteString(" | LR: ");
    if (lr == TILT_NEG)      UART_WriteString("LEFT ");
    else if (lr == TILT_POS) UART_WriteString("RIGHT");
    else                     UART_WriteString("-    ");

    UART_WriteString(" FB: ");
    if (fb == TILT_NEG)      UART_WriteString("FRONT\r\n");
    else if (fb == TILT_POS) UART_WriteString("BACK\r\n");
    else                     UART_WriteString("-\r\n");
}

// ============================================================================
// 8. MAIN ENTRY POINT
// ============================================================================
void main(void) {
    Clock_Init();
    UART_Init();
    GY61_Init();
    LED_Init();

    delay_ms_T0(200);
    UART_WriteString("\r\nGY-61 Tilt LED Test Started\r\n");

    TiltAxis lr, fb;
    TiltAxis_Init(&lr);
    TiltAxis_Init(&fb);

    int dx, dy, dz;
    int dy_acc, dz_acc;                 // acc : accumulator, tend to store old value
    unsigned char print_counter = 0;

    // Seed the filters with the first reading so they don't start from 0
    GY61_ReadCorrected(&dx, &dy, &dz);
    LPF_Reset(&dy_acc, dy);
    LPF_Reset(&dz_acc, dz);

    while (1) {
        // 1. Read + ratiometric correction
        GY61_ReadCorrected(&dx, &dy, &dz);

        // 2. Low-pass filter
        dy = LPF_Update(&dy_acc, dy);
        dz = LPF_Update(&dz_acc, dz);

        // 3. Hysteresis decision, then confirm over several loops
        TiltAxis_Confirm(&lr, Tilt_GetLR(lr.state, dz));
        TiltAxis_Confirm(&fb, Tilt_GetFB(fb.state, dy));

        LED_ShowTilt(lr.state, fb.state);

        // Print every ~140ms (7 * 20ms) so the terminal stays readable
        //   dX = raw (uncorrected), dY / dZ = corrected + filtered
        if (++print_counter >= 7) {
            print_counter = 0;
            UART_PrintTilt(dx, dy, dz, lr.state, fb.state);
        }

        delay_ms_T0(LOOP_DT_MS);
    }
}