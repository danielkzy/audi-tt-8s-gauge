#pragma once
#include "lvgl.h"

#ifdef __cplusplus
extern "C" {
#endif

extern lv_obj_t *ui_ScreenPagePerformance;
void ui_ScreenPagePerformance_screen_init(void);
void tt_performance_update(void);

#ifdef __cplusplus
}
#endif
