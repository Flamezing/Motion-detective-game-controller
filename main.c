// ============================================================================
// Motion-detective game controller - main
//   GY-61 tilt -> LEDs on RD0 ~ RD3, debug output over UART (PuTTY)
// ============================================================================
#include "settings/config.h"
#include "settings/system.h"
#include "settings/uart.h"
#include "settings/gy61.h"
#include "settings/filter.h"
#include "settings/tilt.h"
#include "settings/led.h"

// Print one status line to the terminal
static void UART_PrintTilt(int dx, int dy, int dz, unsigned char lr, unsigned char fb) {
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
