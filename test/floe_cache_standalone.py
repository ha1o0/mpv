#!/usr/bin/env python3
"""Run the production cache storage unit tests on macOS without building libmpv.

Uses the actual cache, locks, allocator and thread implementation. The tiny
FFmpeg utility shims use system CommonCrypto SHA256 and arc4random; HTTP is the
same deterministic lower-stream fixture as the Meson floe-cache unit test.
This does not validate the FFmpeg/curl ABI, Windows, or full playback. For those
run the Meson test and floe_cache_http.py against the packaged library.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

FIXTURES = {
    'config.h': r'''#define HAVE_POSIX 1
#define HAVE_DARWIN 1
#define HAVE_LIBCURL 1
#define HAVE_PTHREAD_DEBUG 0
#define HAVE_WIN32_THREADS 0
#define HAVE_WIN32_DESKTOP 0
#define HAVE_GLOB_POSIX 1
#define HAVE_STRNLEN 1
''',
    'libavutil/random_seed.h': r'''#include <stdint.h>
#include <stdlib.h>
static inline uint32_t av_get_random_seed(void) { return arc4random(); }
''',
    'libavutil/common.h': r'''#include <stdint.h>
#define PUT_UTF8(value, tmp, PUT_BYTE) do { \
 unsigned u = (value); \
 if (u < 0x80) {tmp = u; PUT_BYTE} \
 else {int n = u < 0x800 ? 2 : u < 0x10000 ? 3 : 4; \
 tmp = (0xff << (8-n)) | (u >> (6*(n-1))); PUT_BYTE \
 for (int j=n-2; j>=0; j--) {tmp = 0x80 | ((u >> (6*j)) & 63); PUT_BYTE}} \
} while(0)
''',
    'libavutil/error.h': r'''#include <string.h>
#include <stdio.h>
#define AVERROR(n) (-(n))
static inline int av_strerror(int n, char *b, size_t s) { snprintf(b,s,"%s",strerror(-n));return 0;}
''',
    'libavutil/mathematics.h': r'''#include <stdint.h>
static inline int64_t av_gcd(int64_t a,int64_t b){ while(b){int64_t r=a%b;a=b;b=r;}return a;}
''',
    'support.c': r'''#include <CommonCrypto/CommonDigest.h>
#include <stdarg.h>
#include "common/common.h"
#include "common/msg.h"
#include "misc/hash.h"
void mp_msg(struct mp_log *log, int lev, const char *format, ...) {}
int mp_msg_level(struct mp_log *log) {return 0;}
bstr mp_hash_to_bstr(void *ctx, const uint8_t *data, size_t len, const char *algorithm) {
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    mp_require(!strcmp(algorithm, "SHA256"));
    CC_SHA256(data, (CC_LONG)len, digest);
    bstr result = {0};
    for (int i = 0; i < sizeof(digest); i++) bstr_xappend_asprintf(ctx, &result, "%02X", digest[i]);
    return result;
}
''',
}

SOURCES = (
    'test/floe_cache.c', 'stream/stream_floe_cache.c', 'common/common.c',
    'misc/node.c', 'misc/bstr.c', 'misc/json.c', 'misc/path_utils.c',
    'misc/thread_tools.c', 'osdep/io.c', 'osdep/timer.c', 'osdep/timer-darwin.c',
    'ta/ta.c', 'ta/ta_talloc.c', 'ta/ta_utils.c',
)


def run(directory, sanitizer):
    repo = Path(__file__).resolve().parents[1]
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in FIXTURES.items():
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    binary = directory / 'floe-cache'
    command = ['clang', '-std=c11', '-D_DARWIN_C_SOURCE', '-g', '-O1',
        '-fno-omit-frame-pointer', '-Wno-deprecated-declarations',
        '-Wno-pointer-sign', '-Wno-switch', '-Werror=incompatible-pointer-types',
        '-I' + str(directory), '-I' + str(repo), '-I' + str(repo / 'include')]
    if sanitizer != 'none':
        command += ['-fsanitize=' + sanitizer]
    subprocess.run(command + [str(repo / path) for path in SOURCES] +
                   [str(directory / 'support.c'), '-o', str(binary)], check=True)
    subprocess.run([str(binary), str(directory)], check=True, timeout=90)
    print('Standalone storage tests passed; libmpv was not built: ' + str(binary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='retain test binary for Dart interoperability tests')
    parser.add_argument('--sanitizer', choices=('address,undefined', 'thread', 'none'), default='address,undefined')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('this dependency-free harness requires macOS; use Meson elsewhere')
    if args.output:
        run(args.output.resolve(), args.sanitizer)
    else:
        with tempfile.TemporaryDirectory(prefix='floe-storage-tests-') as directory:
            run(Path(directory), args.sanitizer)
