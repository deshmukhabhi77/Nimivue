#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <jxl/decode.h>
#include <libde265/de265.h>
#include <libheif/heif.h>
#include <libheif/heif_encoding.h>
#include <vector>

// Ordinary synthetic media for the four source-review paths.
// The raw OSV and ABI checks are independent of these regressions.
#ifdef NDEBUG
#error Regression tests require assertions
#endif
void ok(heif_error e) {
    if (e.code != heif_error_Ok) {
        fprintf(stderr, "%s\n", e.message);
        abort();
    }
}
std::vector<unsigned char> decode(heif_image_handle *handle, int w, int h) {
    heif_image *decoded = nullptr;
    ok(heif_decode_image(handle, &decoded, heif_colorspace_RGB, heif_chroma_interleaved_RGB,
                         nullptr));
    assert(heif_image_get_width(decoded, heif_channel_interleaved) == w);
    assert(heif_image_get_height(decoded, heif_channel_interleaved) == h);
    size_t stride = 0;
    auto p = heif_image_get_plane_readonly2(decoded, heif_channel_interleaved, &stride);
    assert(p && stride >= w * 3);
    std::vector<unsigned char> result;
    for (int i = 0; i < h; i++)
        result.insert(result.end(), p + stride * i, p + stride * i + 3 * w);
    heif_image_release(decoded);
    return result;
}
static void overlays() {
    ok(heif_init(nullptr));
    for (int x : {0, 5, -3}) {
        auto ctx = heif_context_alloc();
        heif_image_handle *base = nullptr, *overlay = nullptr;
        heif_encoder *enc = nullptr;
        ok(heif_context_get_encoder_for_format(ctx, heif_compression_mask, &enc));
        heif_image *img = nullptr;
        ok(heif_image_create(65, 49, heif_colorspace_monochrome, heif_chroma_monochrome, &img));
        ok(heif_image_add_plane(img, heif_channel_Y, 65, 49, 8));
        size_t stride = 0;
        auto m = heif_image_get_plane2(img, heif_channel_Y, &stride);
        for (int j = 0; j < 49; j++)
            for (int i = 0; i < 65; i++)
                m[stride * j + i] = (i + j) % 64 + 80;
        ok(heif_context_encode_image(ctx, img, enc, nullptr, &base));
        heif_image_release(img);
        heif_encoder_release(enc);
        heif_item_id id = heif_image_handle_get_item_id(base);
        int32_t offset[] = {x, 2};
        uint16_t bg[] = {0, 0, 0, 65535};
        ok(heif_context_add_overlay_image(ctx, 72, 54, 1, &id, offset, bg, &overlay));
        ok(heif_context_set_primary_image(ctx, overlay));
        ok(heif_context_write_to_file(ctx, "composite.heif"));
        heif_image_handle_release(overlay);
        heif_image_handle_release(base);
        heif_context_free(ctx);
        ctx = heif_context_alloc();
        ok(heif_context_read_from_file(ctx, "composite.heif", nullptr));
        ok(heif_context_get_primary_image_handle(ctx, &overlay));
        ok(heif_context_get_image_handle(ctx, id, &base));
        auto src = decode(base, 65, 49);
        heif_image_handle_release(base);
        auto result = decode(overlay, 72, 54);
        int total = 0;
        for (int j = 0; j < 49; j++)
            for (int i = 0; i < 65; i++)
                if (i + x >= 0 && i + x < 72) {
                    for (int k = 0; k < 3; k++)
                        assert(abs(int(src[(j * 65 + i) * 3 + k]) -
                                   int(result[((j + 2) * 72 + x + i) * 3 + k])) <= 2);
                    total++;
                }
        assert(total == 49 * (65 + std::min(x, 0)));
        printf("pass offset %d,2, %d placed pixels\n", x, total);
        heif_image_handle_release(overlay);
        heif_context_free(ctx);
    }
    heif_deinit();
}

struct Output {
    size_t pixel;
    std::vector<unsigned char> data, coverage;
};
static void row(void *opaque, size_t x, size_t y, size_t n, const void *ptr) {
    auto &out = *static_cast<Output *>(opaque);
    assert(y < 49 && x < 65 && n <= 65 - x);
    assert(n > 0);
    memcpy(&out.data[out.pixel * (65 * y + x)], ptr, n * out.pixel);
    for (size_t i = 0; i < n; i++)
        out.coverage[y * 65 + x + i]++;
}
std::vector<unsigned char> decode(const std::vector<unsigned char> &input, bool alpha,
                                  bool callback, JxlDataType type, bool unpremul) {
    auto d = JxlDecoderCreate(nullptr);
    assert(JxlDecoderSetUnpremultiplyAlpha(d, unpremul) == JXL_DEC_SUCCESS);
    assert(JxlDecoderSubscribeEvents(d, JXL_DEC_BASIC_INFO | JXL_DEC_FULL_IMAGE) ==
           JXL_DEC_SUCCESS);
    assert(JxlDecoderSetInput(d, input.data(), input.size()) == JXL_DEC_SUCCESS);
    JxlDecoderCloseInput(d);
    JxlPixelFormat fmt = {4, type, JXL_NATIVE_ENDIAN, 0};
    Output out;
    bool full = false, ready = false;
    for (;;) {
        auto ret = JxlDecoderProcessInput(d);
        if (ret == JXL_DEC_BASIC_INFO) {
            JxlBasicInfo b;
            assert(!JxlDecoderGetBasicInfo(d, &b));
            assert(b.xsize == 65 && b.ysize == 49);
            if (alpha)
                assert(b.alpha_bits == 8 && b.alpha_premultiplied);
            ready = true;
        } else if (ret == JXL_DEC_NEED_IMAGE_OUT_BUFFER) {
            assert(ready);
            size_t size = 0;
            assert(!JxlDecoderImageOutBufferSize(d, &fmt, &size));
            out.pixel = 4 * (type == JXL_TYPE_UINT8 ? 1 : type == JXL_TYPE_FLOAT ? 4 : 2);
            assert(size == 65 * 49 * out.pixel);
            out.data.resize(size);
            out.coverage.resize(65 * 49);
            if (callback)
                assert(!JxlDecoderSetImageOutCallback(d, &fmt, row, &out));
            else
                assert(!JxlDecoderSetImageOutBuffer(d, &fmt, out.data.data(), size));
        } else if (ret == JXL_DEC_FULL_IMAGE) {
            full = true;
        } else {
            assert(ret == JXL_DEC_SUCCESS && full);
            break;
        }
    }
    JxlDecoderDestroy(d);
    if (callback)
        for (auto count : out.coverage)
            assert(count == 1);
    return out.data;
}
static void callbacks() {
    // alpha.jxl is a 65x49 lossless sRGB image with associated alpha.
    // At (x,y), a = 64 + (x+y)%155 and RGBA = (a/2,a/4,a/8,a).
    for (bool alpha : {false, true}) {
        std::ifstream file(alpha ? "alpha.jxl" : "image.jxl", std::ios::binary);
        std::vector<unsigned char> input{std::istreambuf_iterator<char>(file), {}};
        for (auto type : {JXL_TYPE_UINT8, JXL_TYPE_UINT16, JXL_TYPE_FLOAT16, JXL_TYPE_FLOAT}) {
            for (bool unpremul : {false, true}) {
                auto a = decode(input, alpha, false, type, unpremul),
                     b = decode(input, alpha, true, type, unpremul);
                assert(a == b);
                if (alpha && type == JXL_TYPE_UINT8) {
                    assert(a[3] == 64);
                    assert(unpremul ? (a[0] >= 127 && a[0] <= 128) : (a[0] == 32));
                }
                printf("pass alpha=%d type=%d unpremul=%d bytes=%zu\n", alpha, type, unpremul,
                       a.size());
            }
        }
    }
}

std::vector<unsigned char> readfile(const char *path) {
    std::ifstream f(path, std::ios::binary);
    return std::vector<unsigned char>(std::istreambuf_iterator<char>(f), {});
}
static void motion() {
    // Six lossless YUV420 frames encoded with x265. Generate expected
    // samples independently, including both chroma planes.
    auto bytes = readfile("square.hevc");
    std::vector<unsigned char> reference;
    for (int frame = 0; frame < 6; ++frame) {
        int left = 12 + frame * 3;
        for (int y = 0; y < 64; ++y)
            for (int x = 0; x < 96; ++x)
                reference.push_back(x >= left && x < left + 24 && y >= 14 && y < 38 ? 180 : 42);
        reference.insert(reference.end(), 48 * 32, 96);
        reference.insert(reference.end(), 48 * 32, 128);
    }
    assert(bytes.size() > 0 && reference.size() == 55296);
    for (int workers : {0, 2}) {
        auto d = de265_new_decoder();
        if (workers)
            assert(de265_isOK(de265_start_worker_threads(d, workers)));
        assert(de265_isOK(de265_push_data(d, bytes.data(), bytes.size(), 0, nullptr)));
        assert(de265_isOK(de265_flush_data(d)));
        size_t offset = 0;
        int count = 0, more = 1;
        while (more) {
            auto err = de265_decode(d, &more);
            assert(de265_isOK(err) || err == DE265_ERROR_IMAGE_BUFFER_FULL);
            while (auto im = de265_peek_next_picture(d)) {
                for (int k = 0; k < 3; k++) {
                    int stride = 0;
                    auto p = de265_get_image_plane(im, k, &stride);
                    int w = de265_get_image_width(im, k), h = de265_get_image_height(im, k);
                    assert(w == (k ? 48 : 96) && h == (k ? 32 : 64));
                    for (int i = 0; i < h; i++) {
                        assert(offset + w <= reference.size() &&
                               !memcmp(&reference[offset], p + i * stride, w));
                        offset += w;
                    }
                }
                count++;
                de265_release_next_picture(d);
            }
        }
        assert(count == 6 && offset == reference.size());
        assert(de265_isOK(de265_free_decoder(d)));
        printf("matched %d frames (%zd bytes), %d worker threads\n", count, offset, workers);
    }
}

int main() {
    motion();
    overlays();
    callbacks();
    puts("CODEC_PATHS_OK");
}
