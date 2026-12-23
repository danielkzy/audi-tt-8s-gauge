#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif
// A single worker owns the session and the bus. Response is valid until next call.
void elm_disconnect(void);
const char *elm_byte(uint8_t byte);
int supply_pin_millivolts(void);
#ifdef __cplusplus
}
#endif
