#!/usr/bin/env python3
"""Restore FFmpegKit 1.18 SAF callbacks and protocol from verified LGPL source."""
import pathlib
import subprocess
import sys
import tempfile

from nimivue_anet_compat import git_blob
from nimivue_native_backports import edit_exact, checked_file

FRAGMENTS = {
    "libavutil_file.h": "897290b1d23ad2313c19370f0143defb2d37b62f",
    "libavutil_file.c": "8430a1d299e826e97ab68311effb688d2acf80f8",
    "libavformat_file.c": "6114d23342cd806428f3c2d69b3add2c369f063c",
}

SAF_OPEN = r'''static int saf_open(URLContext *h, const char *filename, int flags)
{
    FileContext *c = h->priv_data;
    const char *p;
    int id = 0, fd, err;
    struct stat st;
    saf_open_function open_cb = av_get_saf_open();
    saf_close_function close_cb = av_get_saf_close();

    c->fd = -1;
    if (!av_strstart(filename, "saf:", &p) || *p < '0' || *p > '9')
        return AVERROR(EINVAL);
    do {
        int digit = *p++ - '0';
        if (id > (INT_MAX - digit) / 10)
            return AVERROR(EINVAL);
        id = id * 10 + digit;
    } while (*p >= '0' && *p <= '9');
    if (*p && *p != '.')
        return AVERROR(EINVAL);
    if (!open_cb || !close_cb)
        return AVERROR(EACCES);
    fd = open_cb(id);
    /* Java safOpen returns zero on error. Never use the ID as a raw fd. */
    if (fd <= 0)
        return AVERROR(EACCES);
    if (fstat(fd, &st) < 0) {
        err = errno;
        close_cb(fd);
        return AVERROR(err);
    }
    c->fd = fd;
    h->is_streamed = S_ISFIFO(st.st_mode);
    if (!h->is_streamed && (flags & AVIO_FLAG_WRITE))
        h->min_packet_size = h->max_packet_size = 262144;
    if (c->seekable >= 0)
        h->is_streamed = !c->seekable;
    return 0;
}

static int saf_close(URLContext *h)
{
    FileContext *c = h->priv_data;
    saf_close_function close_cb = av_get_saf_close();
    int fd = c->fd;
    c->fd = -1;
    if (fd < 0)
        return 0;
    /* Java returns 1 on successful ParcelFileDescriptor.close(). */
    return close_cb && close_cb(fd) == 1 ? 0 : AVERROR(EIO);
}

'''

def fragments():
    result = {}
    for name, sha in FRAGMENTS.items():
        data = (pathlib.Path(__file__).parent / "native-saf" / name).read_bytes()
        if git_blob(data) != sha:
            raise ValueError("Unexpected FFmpegKit source fragment: " + name)
        result[name] = data.decode("utf-8")
    return result


def hardened_protocol(source):
    start = source.index("static int saf_open(")
    end = source.index("static const AVClass saf_class")
    if source.count("static int saf_open(") != 1 or source.count("static int saf_close(") != 1:
        raise ValueError("Unexpected SAF protocol source")
    source = source[:start] + SAF_OPEN + source[end:]
    # Numeric SAF IDs are not local filesystem paths.
    for name in ("check", "delete", "move"):
        lines = [line for line in source.splitlines(keepends=True)
                 if line.strip().startswith(".url_" + name + " ")]
        if len(lines) != 1 or ("saf_" + name) not in lines[0]:
            raise ValueError("Unexpected SAF path operation: " + name)
        source = edit_exact(source, lines[0], "")
    return source


def apply(root):
    src = fragments()
    protocol = hardened_protocol(src["libavformat_file.c"])
    checked_file(root, "libavutil/file.h", "fced17010829b59a0d941ec0d85134299c2300b9",
                 lambda s: s + "\n" + src["libavutil_file.h"])
    checked_file(root, "libavutil/file.c", "4ef940a6c3ce9d490d0fd042f2ddcf083d22128a",
                 lambda s: s + "\n" + src["libavutil_file.c"])
    checked_file(root, "libavformat/file.c", "6d708bc218c54fab37f2b0cadf207610f24ad28e",
                 lambda s: s + "\n#if CONFIG_SAF_PROTOCOL\n" + protocol + "\n#endif\n")
    checked_file(root, "libavformat/protocols.c", "93a6d67261e8f95a2764ee8d21875a30a2e60003",
                 lambda s: edit_exact(s, "extern const URLProtocol ff_file_protocol;",
                                      "extern const URLProtocol ff_file_protocol;\nextern const URLProtocol ff_saf_protocol;"))
    checked_file(root, "libavformat/Makefile", "6b404659d65d4c49dec6b3af0720384f6d989b46",
                 lambda s: edit_exact(s, "OBJS-$(CONFIG_FILE_PROTOCOL)             += file.o",
                                      "OBJS-$(CONFIG_FILE_PROTOCOL)             += file.o\nOBJS-$(CONFIG_SAF_PROTOCOL)              += file.o"))


def self_test():
    src = fragments()
    protocol = hardened_protocol(src["libavformat_file.c"])
    functions = protocol[protocol.index("static int64_t saf_seek("):protocol.index("static const AVClass saf_class")]
    harness = r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define AVERROR(e) (-(e))
#define AVSEEK_SIZE 0x10000
#define AVIO_FLAG_WRITE 2
typedef struct { int fd, seekable; } FileContext;
typedef struct { void *priv_data; int is_streamed, min_packet_size, max_packet_size; } URLContext;
static int av_strstart(const char *s, const char *prefix, const char **out) {
    size_t n = strlen(prefix);
    if (strncmp(s, prefix, n)) return 0;
    *out = s+n; return 1;
}
'''
    tests = r'''
static int open_result, close_count, seen_id, closed_fd;
static int test_open(int id) { seen_id = id; return open_result; }
static int test_close(int fd) { close_count++; closed_fd=fd; return close(fd)==0; }
int main(void) {
    FileContext c = {.fd=-1,.seekable=-1};
    URLContext h = {.priv_data=&c};
    assert(!av_get_saf_open() && !av_get_saf_close());
    assert(saf_open(&h,"saf:123.mp4",0)==-EACCES);
    av_set_saf_open(test_open); av_set_saf_close(test_close);
    assert(av_get_saf_open()==test_open && av_get_saf_close()==test_close);
    assert(saf_open(&h,"saf:",0)==-EINVAL);
    assert(saf_open(&h,"saf:-1",0)==-EINVAL);
    assert(saf_open(&h,"saf:2147483648.mp4",0)==-EINVAL);
    assert(saf_open(&h,"saf:12/3",0)==-EINVAL);
    open_result=0; assert(saf_open(&h,"saf:123.mp4",0)==-EACCES && c.fd==-1);
    open_result=-1; assert(saf_open(&h,"saf:123.mp4",0)==-EACCES);
    FILE *f=tmpfile(); assert(f);
    open_result=dup(fileno(f)); assert(open_result>0);
    assert(saf_open(&h,"saf:123456789.mp4",AVIO_FLAG_WRITE)==0);
    assert(seen_id==123456789 && c.fd==open_result && !h.is_streamed);
    assert(write(c.fd,"abc",3)==3 && saf_seek(&h,0,AVSEEK_SIZE)==3);
    assert(saf_seek(&h,0,SEEK_SET)==0);
    char b[4]={0}; assert(read(c.fd,b,3)==3 && !strcmp(b,"abc"));
    assert(saf_close(&h)==0 && close_count==1 && closed_fd==open_result && c.fd==-1);
    assert(saf_close(&h)==0 && close_count==1);
    fclose(f);
    int p[2]; assert(pipe(p)==0);
    open_result=p[0]; assert(saf_open(&h,"saf:7",0)==0 && h.is_streamed);
    assert(saf_seek(&h,0,AVSEEK_SIZE)==0 && saf_close(&h)==0); close(p[1]);
    av_set_saf_open(NULL); av_set_saf_close(NULL);
    assert(!av_get_saf_open() && !av_get_saf_close());
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix="nimivue-saf-test-") as td:
        root = pathlib.Path(td)
        c = root / "test.c"
        c.write_text(harness + src["libavutil_file.h"] + src["libavutil_file.c"] + functions + tests)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(root/"test")], check=True)
        subprocess.run([str(root/"test")], check=True)
    print("SAF host callback fixtures passed; Android JNI/device tests still required.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 3 and sys.argv[1] == "apply":
        apply(pathlib.Path(sys.argv[2]))
    else:
        raise SystemExit("Usage: nimivue_saf_compat.py --self-test | apply FFMPEG_ROOT")
