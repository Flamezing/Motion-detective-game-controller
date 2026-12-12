// ============================================================================
// Motion-detective game controller - main
//   GY-61 tilt -> result printed over UART
//     UART_GAME_MODE 1 : "G,dY,dZ,btn" every loop (Python game, see game/)
//     UART_GAME_MODE 0 : readable debug lines (PuTTY / screen)
//   RB0 / INT0 button (external pull-up, interrupt) -> LED on RD0
//     short press : ON <-> OFF
//     long press (>= 0.3s) : blink
// ============================================================================
#include "settings/config.h"
#include "settings/system.h"
#include "settings/uart.h"
#include "settings/gy61.h"
#include "settings/filter.h"
#include "settings/tilt.h"
#include "settings/led.h"
#include "settings/button.h"

#if !UART_GAME_MODE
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
#endif

#if UART_GAME_MODE
// Game mode line: "G,<dY>,<dZ>,<btn>\r\n"  (btn: 0 none, 1 short, 2 long)
static void UART_PrintGame(int dy, int dz, unsigned char btn_evt) {
    UART_WriteString("G,");
    UART_WriteInt(dy);
    UART_WriteChar(',');
    UART_WriteInt(dz);
    UART_WriteChar(',');
    UART_WriteChar((char)('0' + btn_evt));
    UART_WriteString("\r\n");
}
#endif

void main(void) {
    Clock_Init();
    UART_Init();
    GY61_Init();
    LED_Init();
    Button_Init();
    Timebase_Init();

    INTCONbits.GIE = 1;                 // enable interrupts (only INT0 is used, ISR in button.c)

    delay_ms_T0(200);
    UART_WriteString("\r\nGY-61 Tilt LED Test Started\r\n");

    TiltAxis lr, fb;
    TiltAxis_Init(&lr);
    TiltAxis_Init(&fb);

    int dx, dy, dz;
    int dy_acc, dz_acc;                 // acc : accumulator, tend to store old value
    unsigned char print_counter = 0;
    unsigned int  dt_ms;
    unsigned char btn_evt;

    // Seed the filters with the first reading so they don't start from 0
    GY61_ReadCorrected(&dx, &dy, &dz);
    LPF_Reset(&dy_acc, dy);
    LPF_Reset(&dz_acc, dz);

    (void)Timebase_ElapsedMs();         // drop the start-up time, count from here
    Loop_Start();                       // loop period counts from here

    while (1) {
        // 0. Real time since last loop (includes UART print time)
        dt_ms = Timebase_ElapsedMs();

        // 1. Read + ratiometric correction
        GY61_ReadCorrected(&dx, &dy, &dz);

        // 2. Low-pass filter
        dy = LPF_Update(&dy_acc, dy);
        dz = LPF_Update(&dz_acc, dz);

        // 3. Hysteresis decision, then confirm over several loops
        TiltAxis_Confirm(&lr, Tilt_GetLR(lr.state, dz));
        TiltAxis_Confirm(&fb, Tilt_GetFB(fb.state, dy));

        // 4. Button (edges caught by INT0) -> LED (RD0)
        btn_evt = Button_Update(dt_ms);
        LED_StatusUpdate(btn_evt, dt_ms);

#if UART_GAME_MODE
        // Game mode: one compact line every loop, button event included,
        // so the game never misses an event and gets the freshest dY / dZ
        (void)print_counter;
        UART_PrintGame(dy, dz, btn_evt);
#else
        if (btn_evt == BTN_EVT_SHORT)     UART_WriteString("[BTN] short\r\n");
        else if (btn_evt == BTN_EVT_LONG) UART_WriteString("[BTN] long\r\n");

        // Print every ~140ms (7 * 20ms) so the terminal stays readable
        //   dX = raw (uncorrected), dY / dZ = corrected + filtered
        if (++print_counter >= 7) {
            print_counter = 0;
            UART_PrintTilt(dx, dy, dz, lr.state, fb.state);
        }
#endif

        // 5. Wait out the rest of this loop: every loop is LOOP_DT_MS long,
        //    however long the work above (mostly UART) took
        (void)Loop_WaitPeriod(LOOP_DT_MS);
    }
}