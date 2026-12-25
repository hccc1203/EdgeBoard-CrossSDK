#pragma once

#include <stddef.h>
#include <stdint.h>

// Find the longest bright segment in a grayscale scanline. The origin is
// floor(width/2); a positive offset means right. Never reuse stale steering.
static inline int lane_offset(const uint8_t *row, int width, int *offset_px) {
    if (offset_px == NULL) return 0;
    *offset_px = 0;
    if (row == NULL || width < 8) return 0;

    int run = 0, best = 0, start = 0;
    for (int x = 0; x < width; ++x) {
        run = row[x] >= 180 ? run + 1 : 0;
        if (run > best) {
            best = run;
            start = x + 1 - run;
        }
    }
    // Reject isolated highlights and nearly uniform overexposure.
    if (best < 5 || best >= width - width / 10) return 0;
    *offset_px = start + best / 2 - width / 2;
    return 1;
}
