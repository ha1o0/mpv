#include <assert.h>
#include <stdio.h>
#include "sub/secondary_layout.h"

static struct subtitle_bounds box(int top, int bottom)
{
    return (struct subtitle_bounds){top, bottom, true};
}

int main(void)
{
    struct secondary_layout_state s = {0};
    struct subtitle_bounds p = box(600, 650), q = box(300, 340), empty = {0};
    struct secondary_layout_result r;
    r = secondary_layout(&s, SECONDARY_SUB_ABSOLUTE, 720, 12, p, q, p);
    assert(r.primary_dy == 0 && r.secondary_dy == 0);
    r = secondary_layout(&s, SECONDARY_SUB_ABOVE, 720, 12, p, q, p);
    assert(r.primary_dy == 0 && 340 + r.secondary_dy == 588);
    r = secondary_layout(&s, SECONDARY_SUB_BELOW, 720, 12, p, q, p);
    assert(r.primary_dy == 0 && 300 + r.secondary_dy == 662);

    // Two lines and a bottom-anchored primary move together only as needed.
    p = box(640, 700);
    q = box(300, 380);
    r = secondary_layout(&s, SECONDARY_SUB_BELOW, 720, 12, p, q, p);
    assert(r.primary_dy == -72 && 380 + r.secondary_dy == 720);
    assert(300 + r.secondary_dy - (700 + r.primary_dy) == 12);
    // An empty primary cue must not move the secondary back to its absolute position.
    struct secondary_layout_result held = secondary_layout(&s, SECONDARY_SUB_BELOW,
        720, 12, empty, q, box(200, 240));
    assert(held.secondary_dy == r.secondary_dy);
    held = secondary_layout(&s, SECONDARY_SUB_BELOW, 720, 12, p, empty, p);
    assert(held.primary_dy == r.primary_dy);

    r = secondary_layout(&s, SECONDARY_SUB_ABOVE, 720, 12, box(5, 65), q, p);
    assert(r.primary_dy == 87 && 300 + r.secondary_dy == 0);
    // Before any primary cue, the configured primary anchor is used.
    s = (struct secondary_layout_state){0};
    r = secondary_layout(&s, SECONDARY_SUB_ABOVE, 720, 12, empty, q, box(600, 650));
    assert(380 + r.secondary_dy == 588);
    // When only the gap prevents fitting, reduce the effective gap, not the saved value.
    r = secondary_layout(&s, SECONDARY_SUB_BELOW, 100, 50, box(0, 60), box(0, 30), p);
    assert(r.primary_dy == 0 && r.secondary_dy == 70);
    // Returning to absolute never retains a group translation.
    r = secondary_layout(&s, SECONDARY_SUB_ABSOLUTE, 100, 50, p, q, p);
    assert(r.primary_dy == 0 && r.secondary_dy == 0);
    puts("PASS secondary layout: both directions, multiline, edges, gaps, fallback, absolute");
    return 0;
}
