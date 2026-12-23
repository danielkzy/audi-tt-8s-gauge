# ESP32-C3 adapter · bench check

For the owner's configured kit, start with the [USB bench record](usb-bench.md). The procedure below is for identifying an unmodified adapter.

[Board mapping](../hardware/obd-c3.json) comes from the owner's copy of the seller's specification. Unknown values stay null. This mapping describes the OBD adapter only. Use the separate [V3 settings](../firmware/sdkconfig.tt-v3) for the ESP32-S3 screen. The original seller attachment remains outside version control.

## What the hardware tells us

| Feature | Seller specification | Meaning for this build |
| --- | --- | --- |
| Programming | On-board Micro USB | A desktop and a data-capable cable can be used for programming and debugging. The USB bridge, serial speed, power routing and availability of ELM over USB remain unknown. |
| Classic CAN | ESP32-C3 with 3.3 V SN65HVD230, RX GPIO6, TX GPIO7 | The listed 1 Mbps is a hardware specification. The actual speed is set by firmware. Verify 500 kbit/s support before an in-car test. |
| Voltage sensing | GPIO3, ADC1 channel 3, 10 to 1 divider | At 12 V and 14.4 V the ideal ADC inputs are 1.20 V and 1.44 V. The dashboard's ECU voltage comes from PID 0142. It does not read this pin. |
| Status and button | GPIO8 LED, GPIO9 button | Both are boot straps. Leave their reset levels and wiring alone. Active levels are unknown. |
| Protection | TVS installed by default, 0.1% resistor specification | Leave the TVS installed. The default input ceiling is unspecified. Do not apply 28 V. The theoretical 2.8 V at the ADC exceeds its documented 2.5 V effective measurement range at maximum attenuation. This is a measurement limit, not a safe board supply rating. |
| Termination | 120 Ω at both ends of a CAN network | Do not add a resistor to the car. Confirm whether the adapter has a fitted or switchable termination and how the seller configures it for a vehicle. |

## Check the adapter without sending an OBD request

1. Keep the adapter **out of the car**. Verify that the seller supports USB-only operation before using it for this bench check. The Micro USB specification alone does not establish that the whole board or its Bluetooth radio runs from USB. Avoid simultaneous USB and vehicle power until isolation is confirmed.
2. Leave the round gauge off. If USB-only operation is supported, connect the C3 to a computer using a Micro USB data cable. No flashing or driver-specific commands are needed for the BLE check.
3. Open the downloaded [TT8S.html](../TT8S.html) in a supported Chrome context on a Bluetooth-equipped phone or computer. Choose **Check adapter only** and select your own BLE OBD adapter. The host supplying USB power can be separate from the Bluetooth client.
4. Record the identity and protocol result. This path sends only the adapter information commands `ATI` and `ATDPN` over BLE, then disconnects. The **Connect to car** path is separate. It configures the adapter, including `ATSP6`, which can save a protocol preference on ELM implementations, then actively polls the engine.

| Report | Interpretation |
| --- | --- |
| 6 or A6 | Adapter reports protocol 6, ISO 15765-4 CAN with an 11-bit identifier at 500 kbit/s. A means automatic selection is enabled. Vehicle data remains unverified. |
| 0 or A0 | Automatic selection, no specific protocol identified. This can occur on the bench. |
| Any other protocol | Current selection differs. This does not establish which protocols the adapter supports. |
| Unknown, no answer, or no BLE service | Check the power source, firmware and BLE service. A missing command on a clone is inconclusive. |

An ELM version string alone cannot prove that the adapter switches CAN timing correctly. Confirm the seller's firmware supports protocol 6. If fixed at 1 Mbps, keep the adapter off the TT until an appropriate configuration is available. There is no need to change hardware or flash either board to inspect the documentation.

## References

- [Texas Instruments SN65HVD230](https://www.ti.com/product/SN65HVD230)
- [ESP32-C3 controller timing](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/twai.html)
- [ESP32-C3 GPIO](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html) and [ADC range](https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32c3/api-reference/peripherals/adc.html)
- [ELM327 protocol and adapter command reference](https://www.elmelectronics.com/wp-content/uploads/2017/01/ELM327DS.pdf)
- [TI CAN bus termination](https://software-dl.ti.com/jacinto7/esd/processor-sdk-rtos-j7200/11_01_00_02/exports/docs/pdk_j7200_11_01_00_17/docs/userguide/j7200/faq/faq_can.html)
