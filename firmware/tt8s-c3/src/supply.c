#include "elm.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali_scheme.h"

// GPIO3 = ADC1 channel 3 on this ESP32-C3. No calibration fallback or guessed voltage.
int supply_pin_millivolts(void) {
    static adc_oneshot_unit_handle_t adc;
    static adc_cali_handle_t calibration;
    static bool tried;
    if (!tried) {
        tried = true;
        const adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
        const adc_oneshot_chan_cfg_t chan = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
        const adc_cali_curve_fitting_config_t cal = {
            .unit_id = ADC_UNIT_1, .chan = ADC_CHANNEL_3,
            .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT
        };
        if (adc_oneshot_new_unit(&unit, &adc) != ESP_OK ||
            adc_oneshot_config_channel(adc, ADC_CHANNEL_3, &chan) != ESP_OK ||
            adc_cali_create_scheme_curve_fitting(&cal, &calibration) != ESP_OK)
            calibration = NULL;
    }
    if (!calibration) return -1;
    int sum = 0, lo = 4096, hi = 0;
    for (int i = 0; i < 16; ++i) {
        int raw, mv;
        if (adc_oneshot_read(adc, ADC_CHANNEL_3, &raw) != ESP_OK ||
            adc_cali_raw_to_voltage(calibration, raw, &mv) != ESP_OK)
            return -1;
        sum += mv;
        if (mv < lo) lo = mv;
        if (mv > hi) hi = mv;
    }
    return hi - lo <= 50 ? (sum + 8) / 16 : -1;
}
