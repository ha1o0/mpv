#!/usr/bin/env python3
"""Measure the production cache using the floe-cache unit-test executable.

The executable uses deterministic HTTP input, not real libmpv playback. Reports
opening latency, delivery throughput, post-delivery publication and offline
integrity separately. It never treats skipped persistence as a performance win.
Run on Windows with the target-built test/floe-cache.exe after building mpv
with tests enabled. Use floe_cache_http.py for real curl/libmpv playback checks.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--files', type=int, nargs='+', default=[0, 1280, 12800, 25600])
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    results = []
    for count in args.files:
        if count < 0 or count > 25600:
            parser.error('file counts must be between 0 and 25600 (100 GiB sparse quota)')
        for full in (False, True):
            with tempfile.TemporaryDirectory(prefix='floe-cache-perf-') as directory:
                result = subprocess.run([str(args.binary.resolve()), '--benchmark',
                    directory, str(count), str(int(full))],
                    capture_output=True, text=True, timeout=120)
                if result.returncode:
                    raise RuntimeError(result.stdout + result.stderr)
                row = json.loads(result.stdout.splitlines()[-1])
                results.append(row)
                print(json.dumps(row), flush=True)
    if args.report:
        args.report.write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
