#pragma once

#include <stdbool.h>
#include <stdint.h>

/* This HW3 has two 360x360 RGB565 paths, LVGL and direct fullscreen video. */
enum { TT_SIDE = 360 };
void tt_rotation_init(void);
bool tt_rotation_is_180(void);
uint32_t tt_rotation_saved_degrees(void);
bool tt_rotation_set(bool rotated);  /* LVGL task only, on release */

/* Raw touch and logical pixel coordinates are both zero-based. */
static inline bool tt_rotation_touch(uint16_t *x, uint16_t *y)
{
    if (*x >= TT_SIDE || *y >= TT_SIDE) return false;
    if (tt_rotation_is_180()) {
        *x = TT_SIDE - 1 - *x;
        *y = TT_SIDE - 1 - *y;
    }
    return true;
}

/* The caller owns this tightly packed, 16-bit aligned DMA strip until submit.
 * Move its top left to the opposite corner and reverse whole pixels. Keep
 * both bytes together, including LVGL's configured RGB565 byte swap. */
static inline void tt_rotation_strip(int *x, int *y, int w, int h, void *pixels)
{
    if (!tt_rotation_is_180()) return;
    *x = TT_SIDE - *x - w;
    *y = TT_SIDE - *y - h;
    /* Decode strips and most gauge strips are aligned. Exchange four pairs
     * of words at a time, rotating each word by one complete pixel. */
    const int count = w * h;
    if ((count & 15) == 0 && ((uintptr_t)pixels & 3) == 0) {
        typedef uint32_t pair_t __attribute__((__may_alias__));
        pair_t *words = pixels;
        for (int lo = 0, hi = count / 2 - 1; lo < hi; lo += 4, hi -= 4) {
            #pragma GCC unroll 4
            for (int k = 0; k < 4; ++k) {
                uint32_t a = words[lo+k], b = words[hi-k];
                words[lo+k] = (b << 16) | (b >> 16);
                words[hi-k] = (a << 16) | (a >> 16);
            }
        }
        return;
    }
    typedef uint16_t pixel_t __attribute__((__may_alias__));
    pixel_t *p = pixels;
    for (int i = 0, j = count - 1; i < j; ++i, --j) {
        pixel_t tmp = p[i];
        p[i] = p[j];
        p[j] = tmp;
    }
}
