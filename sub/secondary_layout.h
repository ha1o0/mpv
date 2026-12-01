#ifndef MP_SECONDARY_LAYOUT_H
#define MP_SECONDARY_LAYOUT_H

#include <stdbool.h>

enum secondary_sub_position {
    SECONDARY_SUB_ABSOLUTE,
    SECONDARY_SUB_ABOVE,
    SECONDARY_SUB_BELOW,
};

struct subtitle_bounds {
    int top, bottom;
    bool valid;
};

struct secondary_layout_state {
    struct subtitle_bounds primary;
    int secondary_height;
};

struct secondary_layout_result {
    int primary_dy, secondary_dy;
};

// Coordinates are output pixels. Missing cues retain their previous space.
// The caller resets state on seek, track, viewport, and style changes.
struct secondary_layout_result secondary_layout(
    struct secondary_layout_state *state, int mode, int height, int gap,
    struct subtitle_bounds primary, struct subtitle_bounds secondary,
    struct subtitle_bounds fallback);

#endif
