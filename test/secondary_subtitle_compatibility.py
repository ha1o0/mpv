#!/usr/bin/env python3
"""Compare absolute-mode rendered pixels with a pre-change libmpv build.

Run: python3 test/secondary_subtitle_compatibility.py --baseline /path/to/old-libmpv \
    --library /path/to/new-libmpv
Both libraries must use the same dependencies/fonts. Each runs in its own process.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from floe_cache_preview import Player
from secondary_subtitle_style import black_video, screenshot, set_option
from secondary_subtitle_position import ass


def capture(library, directory):
    primary = directory / 'primary.ass'
    secondary = directory / 'secondary.srt'
    ass(primary, 'PRIMARY ABC xyz')
    secondary.write_text('1\n00:00:00,000 --> 00:00:10,000\nSECONDARY ABC xyz\n', encoding='utf8')
    for suffix in ('idx', 'sub'):
        shutil.copyfile(Path(__file__).parent / 'samples' / ('img_sub.' + suffix),
                        directory / ('bitmap.' + suffix))
    p = Player(library, **{'sub': 'auto', 'sub-ass-override': 'scale',
        'secondary-sub-ass-override': 'strip', 'secondary-sub-pos': '10'})
    result = {}
    try:
        p.frame('loadfile', str(black_video(directory)))
        p.command('sub-add', str(primary), 'select')
        p.command('sub-add', str(secondary), 'auto')
        p.command('sub-add', str(directory / 'bitmap.idx'), 'auto')
        set_option(p, 'secondary-sid', '2')
        def record(name, timestamp=1):
            p.frame('seek', str(timestamp), 'absolute+exact')
            pixels = b''.join(screenshot(p))
            result[name] = hashlib.sha256(pixels).hexdigest()
        record('mixed-default')
        record('multiline-default', 5)
        for mode in ('no', 'yes', 'scale', 'force', 'strip'):
            set_option(p, 'sub-ass-override', mode)
            record('ass-override-' + mode)
        set_option(p, 'secondary-sub-style', 'independent')
        for key, value in [('secondary-sub-font-size', '52'),
                           ('secondary-sub-scale', '1.6'),
                           ('secondary-sub-border-size', '3'),
                           ('secondary-sub-shadow-offset', '5'),
                           ('secondary-sub-color', '#FF00FF00'),
                           ('secondary-sub-pos', '70'),
                           ('sub-pos', '85'), ('sub-scale', '1.2'),
                           ('sub-delay', '0.2'), ('secondary-sub-delay', '-0.2')]:
            set_option(p, key, value)
            record(key)
        for slot in ('sid', 'secondary-sid'):
            set_option(p, 'sid', '1')
            set_option(p, 'secondary-sid', '2')
            set_option(p, slot, '3')
            record('bitmap-' + slot)
        set_option(p, 'sid', '1')
        set_option(p, 'secondary-sid', '2')
        set_option(p, 'sub-visibility', 'no')
        record('primary-hidden')
        set_option(p, 'sub-visibility', 'yes')
        set_option(p, 'secondary-sub-visibility', 'no')
        record('secondary-hidden')
        set_option(p, 'secondary-sid', 'no')
        record('secondary-disabled')
        set_option(p, 'sid', 'no')
        record('both-disabled')
        return result
    finally:
        p.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--capture', action='store_true')
    args = parser.parse_args()
    if args.capture:
        with tempfile.TemporaryDirectory(prefix='subtitle-compat-') as directory:
            print(json.dumps(capture(args.library.resolve(), Path(directory)), sort_keys=True))
        return
    if not args.baseline:
        parser.error('--baseline is required when comparing libraries')
    outputs = []
    for library in (args.baseline, args.library):
        run = subprocess.run([sys.executable, __file__, '--capture', '--library', str(library.resolve())],
                             check=True, capture_output=True, text=True, timeout=90)
        outputs.append(json.loads(run.stdout))
    failures = [name for name in outputs[0] if outputs[0][name] != outputs[1].get(name)]
    if failures:
        raise AssertionError('Absolute-mode rendering changed: ' + ', '.join(failures))
    print('PASS {} absolute-mode frames match the baseline byte-for-byte'.format(len(outputs[0])))


if __name__ == '__main__':
    main()
