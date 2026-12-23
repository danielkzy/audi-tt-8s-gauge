#pragma once
#include "FreeRTOS.h"
#include "esp_timer.h"
inline void vTaskDelay(TickType_t ticks) { nowUs += ticks * (1000000 / configTICK_RATE_HZ); }
