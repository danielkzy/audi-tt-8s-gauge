#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TT_PERF_NA INT32_MIN

/* Each field can independently be TT_PERF_NA. Zero and negative values
 * (including vacuum) are real readings, never placeholders. */
typedef struct {
    int32_t map, baro;     /* absolute kPa */
    int32_t boost;         /* MAP minus BARO, signed kPa */
    int32_t spark;         /* whole degrees of ignition advance */
    int32_t stft, ltft;    /* whole percent, bank 1 */
    int32_t rpm, iat;      /* rpm and degrees Celsius */
} tt_perf_data_t;

/* Read the existing CHHC signal store on the UI task. No bus requests. */
tt_perf_data_t tt_perf_read(void);

#ifdef __cplusplus
}
#endif
