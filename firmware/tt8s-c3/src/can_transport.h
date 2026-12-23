#pragma once

#include <stddef.h>
#include <stdint.h>

// Mode 01 data bytes only. Keep in sync with app/core.js.
inline size_t enginePidLength(uint8_t pid) {
    switch (pid) {
        case 0x00: case 0x20: case 0x40:
            return 4;
        case 0x0C: case 0x42:
            return 2;
        case 0x04: case 0x05: case 0x06: case 0x07: case 0x0B:
        case 0x0D: case 0x0E: case 0x0F: case 0x11: case 0x33: case 0x5C:
            return 1;
        default:
            return 0;
    }
}

// Service 22 on the engine ECU only. All three DIDs have a two-byte value.
inline bool engineDidAllowed(uint16_t did) {
    return did == 0x1040 ||  // Turbo speed
           did == 0x1041 ||  // Charge air temperature
           did == 0x10BC;    // Exhaust gas temperature
}

// SAE J1979 on ISO 15765-4. Only the read-only engine DTC services.
inline bool engineDtcMode(uint8_t mode) {
    return mode == 0x03 || mode == 0x07 || mode == 0x0A;
}
constexpr size_t kMaxEngineDtcs = 64;
struct EngineDtcs {
    uint8_t count;
    uint8_t codes[2 * kMaxEngineDtcs];
};

// One task owns the bus. Copy data only after a matching, complete reply.
bool readEnginePid(uint8_t pid, uint8_t *payload, size_t length);
bool readEngineDid(uint16_t did, uint16_t &raw);
bool readEngineDtcs(uint8_t mode, EngineDtcs &out);
void stopEngineBus();
