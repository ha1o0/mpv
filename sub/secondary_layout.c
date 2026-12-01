#include "secondary_layout.h"

static int min(int a, int b) { return a < b ? a : b; }
static int max(int a, int b) { return a > b ? a : b; }

struct secondary_layout_result secondary_layout(
    struct secondary_layout_state *state, int mode, int height, int gap,
    struct subtitle_bounds primary, struct subtitle_bounds secondary,
    struct subtitle_bounds fallback)
{
    struct secondary_layout_result result = {0};
    if (mode == SECONDARY_SUB_ABSOLUTE || height <= 0)
        return result;

    if (primary.valid)
        state->primary = primary;
    if (secondary.valid)
        state->secondary_height = secondary.bottom - secondary.top;
    primary = state->primary.valid ? state->primary : fallback;
    int sh = state->secondary_height;
    if (!primary.valid || sh <= 0)
        return result;

    // Reduce only the gap when both blocks cannot otherwise fit. Keep the
    // requested gap in options, so it returns when space becomes available.
    int ph = primary.bottom - primary.top;
    gap = max(0, min(gap, height - ph - sh));
    int top = mode == SECONDARY_SUB_ABOVE
        ? primary.top - gap - sh : primary.bottom + gap;
    int group_top = min(primary.top, top);
    int group_bottom = max(primary.bottom, top + sh);
    int shift = group_bottom > height ? height - group_bottom : 0;
    if (group_top + shift < 0)
        shift = -group_top;
    result.primary_dy = shift;
    if (secondary.valid)
        result.secondary_dy = top + shift - secondary.top;
    return result;
}
