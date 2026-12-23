#include "elm.h"
#include "can_transport.h"
#include <stdio.h>
#include <string.h>

namespace {
constexpr char identity[] = "TT8S BLE 2.1\r>";
// Header + up to eight spaced bytes + CR per CAN line, prompt and terminator.
constexpr size_t kMaxFrames = 1 + (2 * kMaxEngineDtcs - 4 + 6) / 7;
char line[20], reply[28 * kMaxFrames + 2];
size_t used;
bool invalid, protocolSelected, wrongHeader;
bool spaces = true;

void defaults() {
    spaces = true;
    protocolSelected = wrongHeader = false;
}

int hexDigit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

const char *readDid() {
    uint16_t did = 0;
    for (int i = 2; i < 6; ++i) {
        const int digit = hexDigit(line[i]);
        if (digit < 0) return "?\r>";
        did = (did << 4) | digit;
    }
    if (!engineDidAllowed(did)) return "?\r>";
    uint16_t raw;
    if (!protocolSelected || wrongHeader || !readEngineDid(did, raw)) return "NO DATA\r>";
    const char *sep = spaces ? " " : "";
    snprintf(reply, sizeof(reply), "7E8%s05%s62%s%02X%s%02X%s%02X%s%02X\r>",
             sep, sep, sep, unsigned(did >> 8), sep, unsigned(did & 0xFF),
             sep, unsigned(raw >> 8), sep, unsigned(raw & 0xFF));
    return reply;
}

// Render unpadded ELM header-on ISO-TP lines only after full reassembly.
const char *readCodes(uint8_t mode) {
    if (!engineDtcMode(mode)) return "?\r>";
    if (!protocolSelected || wrongHeader) return "NO DATA\r>";
    EngineDtcs dtcs = {};
    if (!readEngineDtcs(mode, dtcs) || dtcs.count > kMaxEngineDtcs) return "NO DATA\r>";
    char *p = reply;
    auto putByte = [&](uint8_t b) {
        constexpr char hex[] = "0123456789ABCDEF";
        if (spaces) *p++ = ' ';
        *p++ = hex[b >> 4];
        *p++ = hex[b & 0x0F];
    };
    const size_t total = 2u * dtcs.count;
    size_t i = 0;
    for (unsigned seq = 0; ; ++seq) {
        memcpy(p, "7E8", 3);
        p += 3;
        if (seq == 0) {
            if (total + 2 > 7) putByte(0x10);
            putByte(static_cast<uint8_t>(total + 2));
            putByte(mode | 0x40);
            putByte(dtcs.count);
        } else {
            putByte(0x20 | (seq & 0x0F));
        }
        const size_t capacity = seq == 0 ? 4 : 7;
        for (size_t j = 0; j < capacity && i < total; ++j) putByte(dtcs.codes[i++]);
        *p++ = '\r';
        if (i == total) break;
    }
    *p++ = '>';
    *p = '\0';
    return reply;
}

const char *execute() {
    if (!strcmp(line, "ATI")) return identity;
    if (!strcmp(line, "ATDPN")) return "6\r>";
    if (!strcmp(line, "ATRV")) {
        const int mv = supply_pin_millivolts();
        // Seller's 10:1 divider. Only report stable readings in the 12 V range.
        if (mv < 800 || mv > 1700) return "?\r>";
        snprintf(reply, sizeof(reply), "%d.%02dV\r>", mv / 100, mv % 100);
        return reply;
    }
    if (!strcmp(line, "ATZ") || !strcmp(line, "ATD")) {
        defaults();
        return line[2] == 'Z' ? identity : "OK\r>";
    }
    if (!strcmp(line, "ATS1") || !strcmp(line, "ATS0")) {
        spaces = line[3] == '1';
        return "OK\r>";
    }
    if (!strncmp(line, "ATSP", 4)) {
        protocolSelected = !strcmp(line, "ATSP6");
        return protocolSelected ? "OK\r>" : "?\r>";
    }
    if (!strncmp(line, "ATSH", 4)) {
        wrongHeader = strcmp(line, "ATSH7E0") != 0;
        return wrongHeader ? "?\r>" : "OK\r>";
    }
    // SkyGauge initialization. These settings match the fixed adapter behavior.
    static const char *const init[] = {"ATD0","ATE0","ATL0","ATH1","ATM0","ATAT1","ATAL","ATCAF1"};
    for (const char *cmd : init) if (!strcmp(line, cmd)) return "OK\r>";
    if (strlen(line) == 2 && line[0] == '0') {
        const int mode = hexDigit(line[1]);
        if (mode >= 0) return readCodes(static_cast<uint8_t>(mode));
    }
    if (strlen(line) == 6 && !strncmp(line, "22", 2)) return readDid();
    if (strlen(line) != 4 || strncmp(line, "01", 2)) return "?\r>";
    const int high = hexDigit(line[2]), low = hexDigit(line[3]);
    if (high < 0 || low < 0) return "?\r>";
    const uint8_t pid = (high << 4) | low;
    const size_t n = enginePidLength(pid);
    if (!n) return "?\r>";
    if (!protocolSelected || wrongHeader) return "NO DATA\r>";
    uint8_t data[4] = {};
    if (!readEnginePid(pid, data, n)) return "NO DATA\r>";

    const char *sep = spaces ? " " : "";
    int pos = snprintf(reply, sizeof(reply), "7E8%s%02X%s41%s%02X", sep,
                       unsigned(n + 2), sep, sep, unsigned(pid));
    for (size_t i = 0; i < n; ++i)
        pos += snprintf(reply + pos, sizeof(reply) - pos, "%s%02X", sep, unsigned(data[i]));
    strcpy(reply + pos, "\r>");
    return reply;
}
}

void elm_disconnect() {
    stopEngineBus();
    used = 0;
    invalid = false;
    defaults();
}

const char *elm_byte(uint8_t byte) {
    if (byte == '\r') {
        if (!used && !invalid) return nullptr;  // Never repeat a previous command.
        line[used] = 0;
        const char *response = invalid ? "?\r>" : execute();
        used = 0;
        invalid = false;
        return response;
    }
    if (byte == ' ' || (byte == '\n' && !used)) return nullptr;
    if (byte >= 'a' && byte <= 'z') byte -= 'a' - 'A';
    if (used >= sizeof(line) - 1 ||
        !((byte >= 'A' && byte <= 'Z') || (byte >= '0' && byte <= '9'))) {
        invalid = true;
    } else {
        line[used++] = static_cast<char>(byte);
    }
    return nullptr;
}
