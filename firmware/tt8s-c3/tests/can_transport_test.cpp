// From firmware/tt8s-c3, compile tests/can_transport_test.cpp and
// src/can_transport.cpp together with -std=c++17 -Itests/mock.
#include <stdio.h>
#include "driver/twai.h"
#include "../src/can_transport.h"

static const twai_message_t rpm{0x7E8, 8, {4, 0x41, 0x0C, 0x1A, 0xF8}, false, false, false, false, false};

static void reject(twai_message_t frame) {
    fake::response = frame;
    fake::hasResponse = true;
    uint8_t data[2] = {0xAB, 0xCD};
    assert(!readEnginePid(0x0C, data, 2));
    assert(data[0] == 0xAB && data[1] == 0xCD);
}

static const twai_message_t turbo{0x7E8, 8, {5, 0x62, 0x10, 0x40, 0x80, 0x01, 0xAA, 0xAA},
                                  false, false, false, false, false};

static void rejectDid(twai_message_t frame, bool present = true) {
    fake::response = frame;
    fake::hasResponse = present;
    const int before = fake::sent;
    uint16_t raw = 0xABCD;
    assert(!readEngineDid(0x1040, raw));
    assert(raw == 0xABCD && fake::sent == before + 1 && !fake::flowCount);
}

static void testDids() {
    using namespace fake;
    uint16_t raw = 0;
    const int before = sent;
    for (unsigned did = 0; did < 65536; ++did) {
        if (did == 0x1040 || did == 0x1041 || did == 0x10BC) continue;
        assert(!readEngineDid(did, raw));
    }
    assert(sent == before && !installed && !raw);
    const uint16_t identifiers[] = {0x1040, 0x1041, 0x10BC};
    for (auto did : identifiers) {
        response = turbo;
        response.data[3] = static_cast<uint8_t>(did);
        if (did == 0x1041) response.data_length_code = 6;
        hasResponse = true;
        raw = 0;
        assert(readEngineDid(did, raw) && raw == 0x8001);
        const uint8_t bytes[8] = {3, 0x22, 0x10, static_cast<uint8_t>(did)};
        assert(!memcmp(request.data, bytes, sizeof bytes));
    }
    assert(sent == before + 3 && !flowCount);
    rejectDid(turbo, false);
    assert(nowUs - lastTx == 180000);
    auto f = turbo; f.identifier = 0x7E9; rejectDid(f);
    f = turbo; f.extd = true; rejectDid(f);
    f = turbo; f.rtr = true; rejectDid(f);
    f = turbo; f.dlc_non_comp = true; rejectDid(f);
    f = turbo; f.data_length_code = 5; rejectDid(f);
    f = turbo; f.data_length_code = 9; rejectDid(f);
    f = turbo; f.data[0] = 4; rejectDid(f);
    f = turbo; f.data[0] = 6; rejectDid(f);
    f = turbo; f.data[0] = 0x10; rejectDid(f);
    f = turbo; f.data[1] = 0x41; rejectDid(f);
    f = turbo; f.data[2] = 0x11; rejectDid(f);
    f = turbo; f.data[3] = 0x41; rejectDid(f);
    f = turbo; f.data[0] = 3; f.data[1] = 0x7F; f.data[2] = 0x22;
    f.data[3] = 0x31; rejectDid(f);
    f.data[3] = 0x78; rejectDid(f);
    onTx = TWAI_ALERT_TX_FAILED; rejectDid(turbo);
    onTx = TWAI_ALERT_TX_SUCCESS;
    stopEngineBus();
    puts("DID transport passed (three fixed reads, all IDs, malformed, negative and missing replies)");
}

static void setupDtcs(unsigned mode, unsigned count) {
    using namespace fake;
    response = rpm;
    hasResponse = true;
    frameCount = frameIndex = frameDelay = flowCount = 0;
    onFlow = TWAI_ALERT_TX_SUCCESS;
    onConsecutive = 0;
    unsigned cursor = 0;
    if (count > 2) response.data[cursor++] = 0x10;
    response.data[cursor++] = 2 + count * 2;
    response.data[cursor++] = mode + 0x40;
    response.data[cursor++] = count;
    auto *frame = &response;
    for (unsigned i = 0; i < count * 2; ++i) {
        if (cursor == 8) {
            assert(frameCount < 20);
            frame = &frames[frameCount++];
            *frame = rpm;
            frame->data[0] = 0x20 | (frameCount & 15);
            cursor = 1;
        }
        frame->data[cursor++] = i + 1;
    }
}

static void rejectDtcs(int expectedFlow) {
    EngineDtcs dtcs = {9, {0xEE, 0xFF}};
    assert(!readEngineDtcs(3, dtcs));
    assert(dtcs.count == 9 && dtcs.codes[0] == 0xEE && dtcs.codes[1] == 0xFF);
    assert(fake::flowCount == expectedFlow);
}

static void testDtcs() {
    using namespace fake;
    EngineDtcs dtcs = {};
    const int before = sent;
    for (unsigned mode = 0; mode < 256; ++mode) {
        if (mode == 3 || mode == 7 || mode == 10) continue;
        assert(!readEngineDtcs(mode, dtcs));
    }
    assert(sent == before && !installed);
    const unsigned modes[] = {3, 7, 10};
    for (const unsigned mode : modes) {
        for (unsigned count = 0; count <= 64; ++count) {
            setupDtcs(mode, count);
            const int start = sent;
            assert(readEngineDtcs(mode, dtcs));
            assert(dtcs.count == count);
            for (unsigned i = 0; i < 2 * count; ++i) assert(dtcs.codes[i] == i + 1);
            const uint8_t expected[8] = {1, static_cast<uint8_t>(mode)};
            assert(!memcmp(request.data, expected, 8));
            assert(sent == start + 1 && flowCount == (count > 2));
            assert(frameIndex == frameCount);
        }
    }
    setupDtcs(3, 1); response.data_length_code = 5;
    assert(readEngineDtcs(3, dtcs) && dtcs.count == 1);
    setupDtcs(3, 3); frames[0].data_length_code = 3;
    assert(readEngineDtcs(3, dtcs) && dtcs.count == 3);
    setupDtcs(3, 0); hasResponse = false; rejectDtcs(0);
    setupDtcs(3, 1); response.data[3] = response.data[4] = 0; rejectDtcs(0);
    setupDtcs(3, 1); response.data_length_code = 4; rejectDtcs(0);
    setupDtcs(3, 2); response.data[2] = 0; rejectDtcs(0);
    setupDtcs(3, 2); response.data[0] = 7; rejectDtcs(0);
    setupDtcs(3, 3); response.data_length_code = 7; rejectDtcs(0);
    setupDtcs(3, 3); response.identifier = 0x7E9; rejectDtcs(0);
    setupDtcs(3, 3); response.extd = true; rejectDtcs(0);
    setupDtcs(3, 3); response.data[0] = 0x11; rejectDtcs(0);
    setupDtcs(3, 3); response.data[1] = 6; rejectDtcs(0);
    setupDtcs(3, 3); response.data[3] = 2; rejectDtcs(0);
    setupDtcs(7, 3); rejectDtcs(0);
    setupDtcs(3, 65); rejectDtcs(0);
    setupDtcs(3, 4); onFlow = TWAI_ALERT_TX_FAILED; rejectDtcs(1);
    setupDtcs(3, 4); frameCount = 0; rejectDtcs(1);
    setupDtcs(3, 4); frames[0].identifier = 0x7E9; rejectDtcs(1);
    setupDtcs(3, 4); frames[0].data[0] = 0x22; rejectDtcs(1);
    setupDtcs(3, 4); frames[0].data_length_code = 4; rejectDtcs(1);
    setupDtcs(3, 8); frames[1].data[0] = 0x21; rejectDtcs(1);
    setupDtcs(3, 64); frames[15].data[0] = 0x21; rejectDtcs(1);
    setupDtcs(3, 64); frameDelay = configTICK_RATE_HZ * 150 / 1000 + 1; rejectDtcs(1);
    assert(nowUs - lastTx == 150000);
    setupDtcs(3, 64); frameDelay = configTICK_RATE_HZ / 10; rejectDtcs(1);
    assert(nowUs - lastTx == 1200000);
    setupDtcs(3, 8); onConsecutive = TWAI_ALERT_RX_FIFO_OVERRUN; rejectDtcs(1);
    assert(!installed);
    stopEngineBus();
    setupDtcs(3, 4); onFlow = TWAI_ALERT_BUS_OFF; rejectDtcs(1);
    assert(!installed);
    stopEngineBus();
    puts("DTC transport passed (3 read-only modes, all counts through 64, malformed and partial responses, flow control and timeout)");
}

int main() {
    uint8_t data[4] = {};
    assert(!readEnginePid(0x0C, nullptr, 2));
    assert(!readEnginePid(0x0C, data, 1));
    assert(!readEnginePid(0x99, data, 0));
    assert(!fake::starts && !fake::sent);

    const uint8_t one[] = {4,5,6,7,11,13,14,15,17,51,92};
    for (int pid = 0; pid <= 255; ++pid) {
        const size_t len = memchr(one, pid, sizeof(one)) ? 1 :
            (pid == 12 || pid == 66) ? 2 : (pid == 0 || pid == 32 || pid == 64) ? 4 : 0;
        assert(enginePidLength(pid) == len);
        const int before = fake::sent;
        if (!len) {
            assert(!readEnginePid(pid, data, 1) && fake::sent == before);
            continue;
        }
        fake::response = rpm;
        fake::response.data[0] = 2 + len;
        fake::response.data[2] = pid;
        fake::hasResponse = true;
        assert(readEnginePid(pid, data, len));
        assert(!memcmp(data, fake::response.data + 3, len));
        const auto &m = fake::request;
        const uint8_t bytes[8] = {2, 1, static_cast<uint8_t>(pid)};
        assert(fake::sent == before + 1 && m.identifier == 0x7E0 && m.ss && !m.extd && !m.rtr && !m.self);
        assert(m.data_length_code == 8 && !memcmp(m.data, bytes, 8));
    }
    assert(fake::sent == 16 && fake::starts == 1 && nowUs == 15 * 60000);

    auto f = rpm; f.identifier = 0x7E9; reject(f);
    f = rpm; f.data_length_code = 4; reject(f);
    f = rpm; f.data_length_code = 9; reject(f);
    f = rpm; f.extd = true; reject(f);
    f = rpm; f.rtr = true; reject(f);
    f = rpm; f.dlc_non_comp = true; reject(f);
    f = rpm; f.data[0] = 0x14; reject(f);
    f = rpm; f.data[1] = 0x42; reject(f);
    f = rpm; f.data[2] = 0x05; reject(f);
    assert(nowUs - fake::lastTx == 180000 && fake::started);

    fake::onTx = TWAI_ALERT_TX_FAILED;
    const int before = fake::sent;
    reject(rpm);
    assert(fake::sent == before + 1 && fake::started);
    fake::onTx = TWAI_ALERT_BUS_OFF;
    reject(rpm);
    assert(!fake::installed && !txHigh);
    fake::onTx = TWAI_ALERT_TX_SUCCESS;
    reject(rpm);
    assert(fake::sent == before + 2);  // Fault remains latched until disconnect.
    stopEngineBus();
    fake::onRx = TWAI_ALERT_RX_QUEUE_FULL;
    reject(rpm);
    assert(!fake::installed && fake::starts == 2);
    stopEngineBus();
    fake::onRx = 0;
    fake::onTx = 0;
    reject(rpm);
    assert(!fake::installed && nowUs - fake::lastTx == 180000);
    stopEngineBus();
    fake::onTx = TWAI_ALERT_TX_SUCCESS;
    assert(readEnginePid(0x0C, data, 2));
    stopEngineBus();
    assert(!fake::installed && !txHigh);
    puts("CAN transport passed (mock TWAI, all 256 PID values, response validation, spacing and faults)");
    testDids();
    testDtcs();
}
