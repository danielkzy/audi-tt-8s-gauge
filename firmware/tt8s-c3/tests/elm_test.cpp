#include "../src/elm.h"
#include "../src/can_transport.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned queries;
static unsigned didQueries;
static unsigned dtcQueries;
static EngineDtcs codes;
static bool answer;
static int supply = -1;
int supply_pin_millivolts() { return supply; }
void stopEngineBus() {}
bool readEnginePid(uint8_t pid, uint8_t *payload, size_t n) {
    assert(enginePidLength(pid) == n && n <= 4);
    ++queries;
    const uint8_t sample[] = {0x1a, 0xf8, 0x0a, 0x01};
    memcpy(payload, sample, n);
    return answer;
}
bool readEngineDid(uint16_t did, uint16_t &raw) {
    assert(did == 0x1040 || did == 0x1041 || did == 0x10BC);
    ++didQueries;
    raw = did == 0x1040 ? 0x0012 : did == 0x1041 ? 0xFE03 : 0xBC00;
    return answer;
}
bool readEngineDtcs(uint8_t mode, EngineDtcs &out) {
    assert(mode == 3 || mode == 7 || mode == 10);
    ++dtcQueries;
    out = codes;
    return answer;
}

static void expect(const char *cmd, const char *reply) {
    for (; *cmd; cmd++) assert(!elm_byte(*cmd));
    const char *s = elm_byte('\r');
    assert(s && !strcmp(s, reply));
}

int main() {
    elm_disconnect();
    expect("ati", "TT8S BLE 2.1\r>");
    expect("ATRV", "?\r>");
    supply = 500;
    expect("ATRV", "?\r>");
    supply = 1440;
    expect("ATRV", "14.40V\r>");
    supply = 1205;
    expect("ATRV", "12.05V\r>");
    supply = 2400;
    expect("ATRV", "?\r>");
    expect("AT DPN", "6\r>");
    expect("010C", "NO DATA\r>");
    expect("221040", "NO DATA\r>");
    expect("03", "NO DATA\r>");
    assert(!queries && !dtcQueries && !didQueries);
    // SkyGauge
    expect("ATZ", "TT8S BLE 2.1\r>");
    const char *setup[] = {"ATD", "ATD0", "ATE0", "ATH1", "ATSP6", "ATM0",
                           "ATS0", "ATAT1", "ATAL"};
    for (auto c : setup) expect(c, "OK\r>");
    expect("0100", "NO DATA\r>");
    expect("221041", "NO DATA\r>");
    assert(queries == 1 && didQueries == 1);
    answer = true;
    expect("0100", "7E80641001AF80A01\r>");
    expect("ATSH7E0", "OK\r>");
    expect("010C", "7E804410C1AF8\r>");
    expect("0105", "7E80341051A\r>");
    expect("221040", "7E8056210400012\r>");
    expect("221041", "7E805621041FE03\r>");
    expect("2210BC", "7E8056210BCBC00\r>");
    elm_disconnect();
    expect("010C", "NO DATA\r>");
    expect("2210BC", "NO DATA\r>");
    // Browser
    const char *browser[] = {"ATE0","ATL0","ATS1","ATH1","ATSP6","ATCAF1","ATSH7E0"};
    for (auto c : browser) expect(c, "OK\r>");
    expect("01 0c", "7E8 04 41 0C 1A F8\r>");
    expect("0140", "7E8 06 41 40 1A F8 0A 01\r>");
    expect("22 10 bc", "7E8 05 62 10 BC BC 00\r>");
    assert(didQueries == 5);
    unsigned before = queries;
    assert(!elm_byte('\r') && !elm_byte('\n'));
    const char *bad[] = {"04","0902","22F190","010C1","01FF","010Z","ATMA","ATRV",
                         "ATCAF0","010\nC","xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx010C",
                         "22104","2210400","2210401041","2210BC1","22GG40","2210BZ",
                         "2E1040","2E10400000","231040","101040","011040","621040"};
    for (auto b : bad) expect(b, "?\r>");
    assert(!elm_byte(0));
    expect("010C", "?\r>");
    expect("ATSH7DF", "?\r>");
    expect("010C", "NO DATA\r>");
    expect("221040", "NO DATA\r>");
    expect("07", "NO DATA\r>");
    expect("ATSH7E0", "OK\r>");
    expect("ATSP7", "?\r>");
    expect("010C", "NO DATA\r>");
    expect("221041", "NO DATA\r>");
    expect("0A", "NO DATA\r>");
    assert(queries == before && didQueries == 5);
    expect("ATSP6", "OK\r>");
    for (unsigned i = 0; i < 65536; ++i) {
        char cmd[5];
        snprintf(cmd, sizeof cmd, "%04X", i);
        for (int j = 0; j < 4; ++j) assert(!elm_byte(cmd[j]));
        const char *s = elm_byte('\r');
        assert(s);
        bool allowed = (i >> 8) == 1 && enginePidLength(i & 255);
        assert(allowed ? !strncmp(s, "7E8 ", 4) : !strcmp(s, "?\r>"));
    }
    assert(queries - before == 16);
    assert(!dtcQueries);
    puts("ELM passed: both initializations, no data, sample replies, all 65536 four-digit commands");
    for (unsigned i = 0; i < 65536; ++i) {
        char cmd[7];
        snprintf(cmd, sizeof cmd, "22%04X", i);
        const char *expected = i == 0x1040 ? "7E8 05 62 10 40 00 12\r>" :
                               i == 0x1041 ? "7E8 05 62 10 41 FE 03\r>" :
                               i == 0x10BC ? "7E8 05 62 10 BC BC 00\r>" : "?\r>";
        expect(cmd, expected);
    }
    assert(didQueries == 8 && queries == before + 16 && !dtcQueries);
    puts("DID ELM passed (all 65536 identifiers, exact formatting and session guards)");
    for (unsigned i = 0; i < 256; ++i) {
        char cmd[3], expected[24];
        snprintf(cmd, sizeof cmd, "%02X", i);
        snprintf(expected, sizeof expected, "7E8 02 %02X 00\r>", i | 0x40);
        expect(cmd, (i == 3 || i == 7 || i == 10) ? expected : "?\r>");
    }
    assert(dtcQueries == 3);
    answer = false;
    expect("03", "NO DATA\r>");
    answer = true;
    codes = {1, {0x01, 0x33, 0x04, 0x20, 0x03, 0x00}};
    expect("03", "7E8 04 43 01 01 33\r>");
    codes.count = 2;
    expect("0a", "7E8 06 4A 02 01 33 04 20\r>");
    codes.count = 3;
    expect("03", "7E8 10 08 43 03 01 33 04 20\r7E8 21 03 00\r>");
    expect("ATS0", "OK\r>");
    expect("07", "7E81008470301330420\r7E8210300\r>");
    expect("ATS1", "OK\r>");
    codes.count = 64;
    for (size_t j = 0; j < sizeof codes.codes; ++j) codes.codes[j] = j + 1;
    assert(!elm_byte('0') && !elm_byte('A'));
    const char *s = elm_byte('\r');
    assert(s && strlen(s) == 527);
    assert(strstr(s, "7E8 2F") && strstr(s, "7E8 20") && strstr(s, "7E8 21"));
    assert(strstr(s, "7E8 22 7C 7D 7E 7F 80\r>"));
    codes.count = 65;
    expect("03", "NO DATA\r>");
    expect("0300", "?\r>");
    expect("0700", "?\r>");
    expect("0A00", "?\r>");
    expect("04", "?\r>");
    elm_disconnect();
    expect("0A", "NO DATA\r>");
    puts("DTC ELM passed: exact allowlist, no clearing, bounded ISO-TP headers and sequence wrap");
}
