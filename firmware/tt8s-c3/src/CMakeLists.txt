idf_component_register(SRCS "main.c" "elm.cpp" "can_transport.cpp" "supply.c" "update.c"
                       INCLUDE_DIRS "."
                       REQUIRES bt driver esp_driver_gpio esp_timer esp_adc esp_driver_usb_serial_jtag
                                app_update bootloader_support mbedtls esp_partition esp_hw_support)
