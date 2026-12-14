// A separate ARM64 caller built from the pinned 2.1.90 declarations.
// Link against the actual Android adapters and archive, with Linux libc for QEMU.
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#define JPEG_INTERNAL_OPTIONS
#include "jpeglib.h"
#include "jsimd.h"
#include "jdct.h"
#include "jsimddct.h"
#include "simd/jsimd.h"
#include "simd/arm/jchuff.h"

#define CHECK(expr) do { if (!(expr)) { puts(#expr); return 1; } } while (0)

static int constant(const unsigned char *p, int size, unsigned char value) {
    for (int i = 0; i < size; ++i) if (p[i] != value) return 0;
    return 1;
}

int main(int argc, char **argv) {
    int neon = argc == 1;
    CHECK(jsimd_can_convsamp() == neon && jsimd_can_fdct_ifast() == neon);
    CHECK(jsimd_can_fdct_islow() == neon && jsimd_can_quantize() == neon);
    CHECK(jsimd_can_encode_mcu_AC_first_prepare() == neon);
    CHECK(jsimd_can_encode_mcu_AC_refine_prepare() == neon);
    CHECK(jsimd_can_rgb_gray() == neon && jsimd_can_rgb_ycc() == neon);
    CHECK(jsimd_can_ycc_rgb() == neon && jsimd_can_ycc_rgb565() == neon);
    CHECK(jsimd_can_h2v1_upsample() == neon && jsimd_can_h2v2_upsample() == neon);
    CHECK(jsimd_can_h2v1_downsample() == neon && jsimd_can_h2v2_downsample() == neon);
    CHECK(jsimd_can_h2v1_fancy_upsample() == neon && jsimd_can_h2v2_fancy_upsample() == neon);
    CHECK(jsimd_can_h1v2_fancy_upsample() == neon);
    CHECK(jsimd_can_h2v1_merged_upsample() == neon && jsimd_can_h2v2_merged_upsample() == neon);
    CHECK(jsimd_can_idct_islow() == neon && jsimd_can_idct_ifast() == neon);
    CHECK(jsimd_can_idct_2x2() == neon && jsimd_can_idct_4x4() == neon);
    CHECK(jsimd_can_huff_encode_one_block() == neon);
    CHECK(!jsimd_can_convsamp_float() && !jsimd_can_fdct_float());
    CHECK(!jsimd_can_quantize_float() && !jsimd_can_idct_float());
    if (!neon) return 0;

    unsigned char data[8][128], result[8][128] = {0};
    JSAMPROW in[8], rows[8];
    JSAMPARRAY out = rows, planes[] = {in, in+2, in+4};
    memset(data, 128, sizeof data);
    for (int i = 0; i < 8; ++i) {
        in[i] = data[i];
        rows[i] = result[i];
    }
    struct jpeg_compress_struct c = {.image_width = 16, .in_color_space = JCS_RGB};
    struct jpeg_decompress_struct d = {.output_width = 16, .out_color_space = JCS_RGB};
    JSAMPARRAY channels[] = {rows, rows+1, rows+2};
    jsimd_rgb_gray_convert(&c, in, channels, 0, 1);
    CHECK(constant(rows[0], 16, 128));
    memset(result, 0, sizeof result);
    jsimd_rgb_ycc_convert(&c, in, channels, 0, 1);
    for (int i = 0; i < 3; ++i) CHECK(constant(rows[i], 16, 128));
    jsimd_ycc_rgb_convert(&d, channels, 0, rows+3, 1);
    CHECK(constant(rows[3], 48, 128));
    jsimd_ycc_rgb565_convert(&d, channels, 0, rows+3, 1);
    CHECK(rows[3][0] == 0x10 && rows[3][1] == 0x84);

    DCTELEM work[64], divisors[256] = {0};
    jsimd_convsamp(in, 0, work);
    for (int i = 0; i < 64; ++i) CHECK(work[i] == 0);
    jsimd_fdct_ifast(work);
    jsimd_fdct_islow(work);
    for (int i = 0; i < 64; ++i) CHECK(work[i] == 0);
    JCOEF block[64] = {0};
    jsimd_quantize(block, divisors, work);
    int order[80] = {0};
    for (int i = 0; i < 63; ++i) order[i] = i+1;
    UJCOEF values[128] = {0};
    size_t bits[4] = {0};
    jsimd_encode_mcu_AC_first_prepare(block, order, 63, 0, values, bits);
    CHECK(bits[0] == 0);
    CHECK(jsimd_encode_mcu_AC_refine_prepare(block, order, 63, 0, values, bits) == 0);

    jpeg_component_info comp = {.v_samp_factor = 1, .width_in_blocks = 1,
                                .downsampled_width = 8, .dct_table = divisors};
#define SAMPLE(method, width, height, ...) do { \
        memset(result, 0, sizeof result); \
        jsimd_##method(__VA_ARGS__); \
        for (int i = 0; i < height; ++i) CHECK(constant(rows[i], width, 128)); \
    } while (0)
    c.max_v_samp_factor = d.max_v_samp_factor = 1;
    SAMPLE(h2v1_downsample, 8, 1, &c, &comp, in, rows);
    SAMPLE(h2v1_upsample, 16, 1, &d, &comp, in, &out);
    SAMPLE(h2v1_fancy_upsample, 16, 1, &d, &comp, in, &out);
    SAMPLE(h2v1_merged_upsample, 48, 1, &d, planes, 0, rows);
    c.max_v_samp_factor = d.max_v_samp_factor = 2;
    SAMPLE(h2v2_downsample, 8, 1, &c, &comp, in, rows);
    SAMPLE(h2v2_upsample, 16, 2, &d, &comp, in, &out);
    SAMPLE(h2v2_fancy_upsample, 16, 2, &d, &comp, in+1, &out);
    SAMPLE(h2v2_merged_upsample, 48, 2, &d, planes, 0, rows);
    comp.downsampled_width = 16;
    SAMPLE(h1v2_fancy_upsample, 16, 2, &d, &comp, in+1, &out);
    SAMPLE(idct_2x2, 2, 2, &d, &comp, block, rows, 0);
    SAMPLE(idct_4x4, 4, 4, &d, &comp, block, rows, 0);
    SAMPLE(idct_ifast, 8, 8, &d, &comp, block, rows, 0);
    SAMPLE(idct_islow, 8, 8, &d, &comp, block, rows, 0);

    // A zero block emits the DC category zero (00) and end-of-block (1010).
    working_state state = {.cur.free_bits = 64};
    c_derived_tbl dc = {0}, ac = {0};
    dc.ehufsi[0] = 2;
    ac.ehufsi[0] = 4;
    ac.ehufco[0] = 10;
    JOCTET buf[512] = {0};
    CHECK(jsimd_huff_encode_one_block(&state, buf, block, 0, &dc, &ac) == buf);
    CHECK(state.cur.free_bits == 58 && state.cur.put_buffer == 10);
    CHECK(jsimd_huff_encode_one_block_neon(&state, buf, block, 0, &dc, &ac) == buf);
    CHECK(state.cur.free_bits == 52 && state.cur.put_buffer == 650);
    return 0;
}
