#!/usr/bin/env python3
"""Render real mixed-format dual subtitles and verify relative placement.

python3 test/secondary_subtitle_position.py --library /path/to/libmpv
Uses private players and generated media; never reads application settings.
"""
import argparse
import ctypes as C
from pathlib import Path
import tempfile
import shutil
import time
from floe_cache_preview import Player, Node
from secondary_subtitle_style import set_option, black_video


def bounds(player, primary_any=False):
    args = (C.c_char_p * 3)(b'screenshot-raw', b'subtitles', None)
    node = Node()
    assert player.lib.mpv_command_ret(player.handle, args, C.byref(node)) >= 0
    try:
        fields = node.u.list.contents
        values = {fields.keys[i].decode(): fields.values[i] for i in range(fields.num)}
        assert values['format'].u.string == b'bgr0'
        stride, width, height = (values[k].u.int64 for k in ('stride', 'w', 'h'))
        data = values['data'].u.bytes.contents
        pixels = C.string_at(data.data, data.size)
        rows = [[], []]
        for y in range(height):
            for x in range(width):
                b, g, r = pixels[y * stride + x * 4:y * stride + x * 4 + 3]
                if g > 30 and r < 10 and b < 10:
                    rows[1].append(y)  # secondary green
                elif (r > 30 and g > 30 and b < 10) or (primary_any and min(r, g, b) > 30 and max(r, g, b) - min(r, g, b) < 20):
                    rows[0].append(y)  # primary yellow, or bitmap pixels
        return [(min(row), max(row) + 1) if row else None for row in rows]
    finally:
        player.lib.mpv_free_node_contents(C.byref(node))


def frame(player, time=1):
    player.frame('seek', str(time), 'absolute+exact')
    return bounds(player)


def ass(path, text):
    path.write_text('''[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: 360
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,sans-serif,30,&H0000FFFF,&H0000FFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,10,10,10,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:03.00,Default,,0,0,0,,''' + text + '''
Dialogue: 0,0:00:04.00,0:00:08.00,Default,,0,0,0,,PRIMARY FIRST LINE\\NPRIMARY SECOND LINE
''', encoding='utf8')


def create_player(library, directory, primary_text='PRIMARY ABC xyz', secondary_ass=False):
    primary, secondary = directory / 'primary.ass', directory / ('secondary.ass' if secondary_ass else 'secondary.srt')
    ass(primary, primary_text)
    if secondary_ass:
        ass(secondary, r'{\pos(320,60)}SECONDARY SIGN')
    else:
        secondary.write_text('1\n00:00:00,000 --> 00:00:10,000\nSECONDARY ABC xyz\n', encoding='utf8')
    player = Player(library, **{'sub': 'auto', 'sub-ass-override': 'no',
        'secondary-sub-ass-override': 'no', 'sub-color': '#FFFFFF00',
        'sub-border-size': '0', 'sub-shadow-offset': '0', 'sub-back-color': '#00000000',
        'secondary-sub-style': 'independent', 'secondary-sub-color': '#FF00FF00',
        'secondary-sub-border-size': '0', 'secondary-sub-shadow-offset': '0',
        'secondary-sub-back-color': '#00000000', 'secondary-sub-font-size': '36',
        'secondary-sub-pos': '10'})
    player.frame('loadfile', str(black_video(directory)))
    player.command('sub-add', str(primary), 'select')
    player.command('sub-add', str(secondary), 'auto')
    set_option(player, 'secondary-sid', '2')
    return player


def check_gap(boxes, mode, gap, height=360):
    p, s = boxes
    assert p and s, boxes
    actual = p[0] - s[1] if mode == 'above' else s[0] - p[1]
    assert abs(actual - gap) <= 2, (mode, actual, gap, boxes)
    assert min(p[0], s[0]) >= 0 and max(p[1], s[1]) <= height, boxes


def test_position(library, directory):
    player = create_player(library, directory)
    try:
        assert player.get('secondary-sub-position') == 'absolute'
        original = frame(player)
        assert all(original), original
        for mode in ('above', 'below'):
            set_option(player, 'secondary-sub-position', mode)
            check_gap(frame(player), mode, 6)  # 12 reference pixels at 360/720
            check_gap(frame(player, 5), mode, 6)  # multiline ASS + SRT
            set_option(player, 'secondary-sub-gap', '24')
            check_gap(frame(player), mode, 12)
            set_option(player, 'secondary-sub-font-size', '55')
            check_gap(frame(player), mode, 12)
            set_option(player, 'secondary-sub-scale', '1.5')
            check_gap(frame(player), mode, 12)
            # Paused option changes must invalidate rendered-position caches.
            set_option(player, 'secondary-sub-gap', '12')
            check_gap(bounds(player), mode, 6)
            set_option(player, 'secondary-sub-font-size', '36')
            set_option(player, 'secondary-sub-scale', '1')
        set_option(player, 'secondary-sub-position', 'above')
        # Step across an ordinary primary cue gap without a seek/reset.
        before_gap = frame(player, 2.9)
        player.command('frame-step')
        deadline = time.monotonic() + 3
        while player.get('time-pos') < 3 and time.monotonic() < deadline:
            player.lib.mpv_wait_event(player.handle, 0.01)
        during_gap = bounds(player)
        assert during_gap == [None, before_gap[1]], (before_gap, during_gap)
        set_option(player, 'secondary-sub-position', 'absolute')
        assert frame(player) == original, 'absolute layout did not restore exactly'
        set_option(player, 'secondary-sub-position', 'above')
        set_option(player, 'sub-visibility', 'no')
        assert frame(player)[0] is None and frame(player)[1], 'hidden primary broke secondary'
        set_option(player, 'sub-visibility', 'yes')
        set_option(player, 'secondary-sub-visibility', 'no')
        assert frame(player) == [original[0], None], 'hidden secondary moved primary'
        assert player.get('sid') == 1 and player.get('secondary-sid') == 2
        print('PASS mixed ASS/SRT, multiline, both directions, gap, size, scale, resize, cue gaps, pause, visibility and absolute restore')
    finally:
        player.close()


def test_positioned(library, directory):
    player = create_player(library, directory, r'{\pos(320,60)}PRIMARY SIGN')
    try:
        baseline = frame(player)
        for mode in ('above', 'below'):
            set_option(player, 'secondary-sub-position', mode)
            assert frame(player) == baseline, 'positioned ASS must retain original layout'
            check_gap(frame(player, 5), mode, 6)
        print('PASS authored ASS positioning preserves both original layouts')
    finally:
        player.close()
    player = create_player(library, directory, secondary_ass=True)
    try:
        # Force colors to distinguish slots while retaining position tags.
        set_option(player, 'secondary-sub-ass-override', 'force')
        baseline = frame(player)
        for mode in ('above', 'below'):
            set_option(player, 'secondary-sub-position', mode)
            assert frame(player) == baseline, 'secondary ASS sign was relocated'
        set_option(player, 'secondary-sub-ass-override', 'strip')
        check_gap(frame(player), 'below', 6)
        print('PASS secondary ASS signs preserved, stripped text supports relative layout')
    finally:
        player.close()


def test_bitmap_position(library, directory):
    player = create_player(library, directory)
    samples = Path(__file__).resolve().parent / 'samples'
    for suffix in ('idx', 'sub'):
        shutil.copyfile(samples / ('img_sub.' + suffix), directory / ('bitmap.' + suffix))
    try:
        player.command('sub-add', str(directory / 'bitmap.idx'), 'select')
        set_option(player, 'sub-ass-override', 'force')
        def render():
            player.frame('seek', '1', 'absolute+exact')
            return bounds(player, primary_any=True)
        baseline = render()
        assert all(baseline), baseline
        for mode in ('above', 'below'):
            set_option(player, 'secondary-sub-position', mode)
            check_gap(render(), mode, 6)
        set_option(player, 'secondary-sub-position', 'absolute')
        assert render() == baseline
        print('PASS bitmap primary with SRT secondary: both directions and absolute restore')
    finally:
        player.close()


class RenderParam(C.Structure):
    _fields_ = [('type', C.c_int), ('data', C.c_void_p)]


def test_viewport(library, directory):
    # Exercise the actual libmpv canvas, rather than screenshot/video sizing.
    player = create_player(library, directory)
    lib = player.lib
    lib.mpv_render_context_create.argtypes = [C.POINTER(C.c_void_p), C.c_void_p, C.POINTER(RenderParam)]
    lib.mpv_render_context_create.restype = C.c_int
    lib.mpv_render_context_render.argtypes = [C.c_void_p, C.POINTER(RenderParam)]
    lib.mpv_render_context_render.restype = C.c_int
    lib.mpv_render_context_update.argtypes = [C.c_void_p]
    lib.mpv_render_context_update.restype = C.c_uint64
    lib.mpv_render_context_free.argtypes = [C.c_void_p]
    context = C.c_void_p()
    api = C.create_string_buffer(b'sw')
    params = (RenderParam * 2)(RenderParam(1, C.cast(api, C.c_void_p)), RenderParam())
    assert lib.mpv_render_context_create(C.byref(context), player.handle, params) >= 0
    try:
        set_option(player, 'secondary-sub-position', 'above')
        set_option(player, 'vo', 'libmpv')
        player.command('seek', '1', 'absolute+exact')
        for width, height in [(640, 360), (1280, 720), (640, 480), (640, 360)]:
            size = (C.c_int * 2)(width, height)
            stride = C.c_size_t(width * 4)
            raw = C.create_string_buffer(height * stride.value + 64)
            pointer = (C.addressof(raw) + 63) & ~63
            fmt = C.create_string_buffer(b'bgr0')
            block = C.c_int(0)
            params = (RenderParam * 6)(
                RenderParam(17, C.cast(size, C.c_void_p)),
                RenderParam(18, C.cast(fmt, C.c_void_p)),
                RenderParam(19, C.cast(C.byref(stride), C.c_void_p)),
                RenderParam(20, pointer),
                RenderParam(12, C.cast(C.byref(block), C.c_void_p)), RenderParam())
            deadline = time.monotonic() + 5
            result = [None, None]
            while time.monotonic() < deadline:
                lib.mpv_render_context_update(context)
                assert lib.mpv_render_context_render(context, params) >= 0
                pixels = C.string_at(pointer, height * stride.value)
                rows = [[], []]
                for y in range(height):
                    for x in range(width):
                        b, g, r = pixels[y * stride.value + x * 4:y * stride.value + x * 4 + 3]
                        if r > 30 and g > 30 and b < 10:
                            rows[0].append(y)
                        elif g > 30 and r < 10 and b < 10:
                            rows[1].append(y)
                result = [(min(row), max(row) + 1) if row else None for row in rows]
                if all(result):
                    break
                player.lib.mpv_wait_event(player.handle, 0.01)
            check_gap(result, 'above', round(12 * height / 720), height)
        print('PASS software render API: viewport resize, fullscreen-sized canvas and letterboxing')
    finally:
        lib.mpv_render_context_free(context)
        player.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='secondary-position-') as directory:
        test_position(args.library.resolve(), Path(directory))
        test_positioned(args.library.resolve(), Path(directory))
        test_viewport(args.library.resolve(), Path(directory))
        test_bitmap_position(args.library.resolve(), Path(directory))


if __name__ == '__main__':
    main()
