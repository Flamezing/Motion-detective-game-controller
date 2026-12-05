#ifndef UART_COMM_H
#define UART_COMM_H

#include <xc.h>
#include <stdint.h>
#include "gy61_motion.h"

// Commands your PC game can send to the controller
typedef enum {
    CMD_NONE = 0,
    CMD_SYNC_PING,    // Game asks: "Are you connected?" ('P')
    CMD_RECALIBRATE   // Game asks: "Zero the sensor now" ('C')
} HostCommand_t;

void UART_Init(void);
void UART_SendControllerPacket(const GY61_Sensor_t *sensor, uint8_t buttons);
HostCommand_t UART_CheckHostCommand(void);

#endif