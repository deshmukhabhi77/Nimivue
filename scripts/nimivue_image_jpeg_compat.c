// ARM64 libjpeg-turbo 2.1.90 dispatch API backed by the pinned 3.2.1 kernels.
#include <stddef.h>
#include <stdio.h>
#ifdef LEGACY_LAYOUT
#include "legacy/jpeglib.h"
#include "legacy/jchuff.h"
#include "legacy/simd/arm/jchuff.h"
#else
#include "simd/jsimddct.h"
#include "simd/jsimd.h"
#define jsimd_huff_encode_one_block_neon nimivue_jsimd_huff_encode_one_block_neon
#include "simd/jsimdint.h"
#undef jsimd_huff_encode_one_block_neon
#include "simd/arm/jchuff.h"
#include "dispatch.h"
#include "legacy/jsimddct.h"
__typeof__(jsimd_huff_encode_one_block) jsimd_huff_encode_one_block_neon;

_Static_assert(JPEG_LIB_VERSION == 80 && BITS_IN_JSAMPLE == 8 && DCTSIZE == 8 &&
               sizeof(JDIMENSION) == 4 && sizeof(DCTELEM) == 2 && sizeof(JCOEF) == 2 &&
               sizeof(size_t) == 8, "Expected Android JPEG8 ABI");
#endif
_Static_assert(sizeof(jpeg_component_info) == 96 &&
               offsetof(jpeg_component_info, dct_table) == 88 &&
               offsetof(jpeg_component_info, downsampled_width) == 44 &&
               offsetof(jpeg_component_info, v_samp_factor) == 12 &&
               offsetof(jpeg_component_info, width_in_blocks) == 28 &&
               offsetof(struct jpeg_decompress_struct, max_v_samp_factor) == 412 &&
               offsetof(struct jpeg_compress_struct, max_v_samp_factor) == 352,
               "JPEG sampling fields changed");
_Static_assert(sizeof(c_derived_tbl) == 1280 && offsetof(c_derived_tbl, ehufco) == 0 &&
               offsetof(c_derived_tbl, ehufsi) == 1024 && sizeof(working_state) == 64 &&
               offsetof(working_state, cur.put_buffer) == 16 &&
               offsetof(working_state, cur.free_bits) == 24 && BIT_BUF_SIZE == 64,
               "JPEG Huffman state or table changed");
_Static_assert(JCS_RGB == 2 && JCS_EXT_RGB == 6 && JCS_EXT_RGBX == 7 && JCS_EXT_BGR == 8 &&
               JCS_EXT_BGRX == 9 && JCS_EXT_XBGR == 10 && JCS_EXT_XRGB == 11 &&
               JCS_EXT_RGBA == 12 && JCS_EXT_BGRA == 13 && JCS_EXT_ABGR == 14 &&
               JCS_EXT_ARGB == 15 && JCS_RGB565 == 16, "Color enum layout changed");
_Static_assert(sizeof(struct jpeg_compress_struct) == 584 &&
               offsetof(struct jpeg_compress_struct, in_color_space) == 60 &&
               offsetof(struct jpeg_compress_struct, image_width) == 48 &&
               sizeof(struct jpeg_decompress_struct) == 656 &&
               offsetof(struct jpeg_decompress_struct, out_color_space) == 64 &&
               offsetof(struct jpeg_decompress_struct, output_width) == 136,
               "Caller-visible JPEG fields changed");

#ifndef LEGACY_LAYOUT
// The former context-free queries now use the codec's actual selectors.
// Never share the caller's private converter or master with a new selector.
#define ENCODER_CONTEXT \
    struct jpeg_comp_master master = {.simd_support = JSIMD_UNDEFINED, .simd_huffman = 1}; \
    struct jpeg_compress_struct ctx = {.master = &master}

#define CAN_ENCODE(name, type) \
    int jsimd_can_##name(void) { \
        ENCODER_CONTEXT; \
        type fn = NULL; \
        return jsimd_set_##name(&ctx, &fn) == JSIMD_NEON && fn != NULL; \
    }
CAN_ENCODE(convsamp, convsamp_method_ptr)
CAN_ENCODE(convsamp_float, float_convsamp_method_ptr)
CAN_ENCODE(fdct_islow, forward_DCT_method_ptr)
CAN_ENCODE(fdct_ifast, forward_DCT_method_ptr)
CAN_ENCODE(fdct_float, float_DCT_method_ptr)
CAN_ENCODE(quantize, quantize_method_ptr)
CAN_ENCODE(quantize_float, float_quantize_method_ptr)
typedef __typeof__(&jsimd_encode_mcu_AC_first_prepare_neon) first_fn;
typedef __typeof__(&jsimd_encode_mcu_AC_refine_prepare_neon) refine_fn;
CAN_ENCODE(encode_mcu_AC_first_prepare, first_fn)
CAN_ENCODE(encode_mcu_AC_refine_prepare, refine_fn)

void jsimd_convsamp(JSAMPARRAY data, JDIMENSION col, DCTELEM *out) {
    jsimd_convsamp_neon(data, col, out);
}
void jsimd_fdct_ifast(DCTELEM *data) { jsimd_fdct_ifast_neon(data); }
void jsimd_fdct_islow(DCTELEM *data) { jsimd_fdct_islow_neon(data); }
void jsimd_quantize(JCOEFPTR block, DCTELEM *divisors, DCTELEM *work) {
    jsimd_quantize_neon(block, divisors, work);
}
void jsimd_encode_mcu_AC_first_prepare(const JCOEF *block, const int *order,
                                      int sl, int al, UJCOEF *values, size_t *bits) {
    jsimd_encode_mcu_AC_first_prepare_neon(block, order, sl, al, values, bits);
}
int jsimd_encode_mcu_AC_refine_prepare(const JCOEF *block, const int *order,
                                      int sl, int al, UJCOEF *values, size_t *bits) {
    return jsimd_encode_mcu_AC_refine_prepare_neon(block, order, sl, al, values, bits);
}

#define RGB_ENCODER(cs) \
    int jsimd_can_rgb_##cs(void) { \
        ENCODER_CONTEXT; \
        struct jpeg_color_converter converter = {0}; \
        ctx.cconvert = &converter; \
        return jsimd_set_rgb_##cs(&ctx) == JSIMD_NEON; \
    } \
    void jsimd_rgb_##cs##_convert(j_compress_ptr src, JSAMPARRAY in, JSAMPIMAGE out, \
                                  JDIMENSION row, int rows) { \
        struct jpeg_color_converter converter = {0}; \
        struct jpeg_compress_struct ctx = {.cconvert = &converter, \
                                            .in_color_space = src->in_color_space}; \
        j_compress_ptr cinfo = &ctx; \
        SET_SIMD_EXTRGB_COLOR_CONVERTER(cs, neon); \
        converter.color_convert_simd(src->image_width, in, out, row, rows); \
    }
RGB_ENCODER(ycc)
RGB_ENCODER(gray)

static int can_decode(unsigned int (*select_method)(j_decompress_ptr)) {
    struct jpeg_decomp_master master = {.simd_support = JSIMD_UNDEFINED, .simd_huffman = 1};
    struct jpeg_color_deconverter converter = {0};
    struct jpeg_upsampler up = {0};
    struct jpeg_inverse_dct idct = {0};
    struct jpeg_decompress_struct ctx = {.upsample = &up, .idct = &idct,
                                         .master = &master, .is_decompressor = TRUE,
                                         .cconvert = &converter};
    return select_method(&ctx) == JSIMD_NEON;
}
int jsimd_can_ycc_rgb(void) { return can_decode(jsimd_set_ycc_rgb); }
int jsimd_can_ycc_rgb565(void) { return can_decode(jsimd_set_ycc_rgb565); }

void jsimd_ycc_rgb_convert(j_decompress_ptr src, JSAMPIMAGE in, JDIMENSION row,
                           JSAMPARRAY out, int rows) {
    struct jpeg_color_deconverter converter = {0};
    struct jpeg_decompress_struct ctx = {.cconvert = &converter,
                                         .out_color_space = src->out_color_space};
    j_decompress_ptr cinfo = &ctx;
    SET_SIMD_EXTRGB_COLOR_DECONVERTER(neon);
    converter.color_convert_simd(src->output_width, in, row, out, rows);
}
void jsimd_ycc_rgb565_convert(j_decompress_ptr src, JSAMPIMAGE in, JDIMENSION row,
                              JSAMPARRAY out, int rows) {
    jsimd_ycc_rgb565_convert_neon(src->output_width, in, row, out, rows);
}

// The current archive's private dispatchers read function pointers from
// codec-owned state. A 2.1.90 caller supplies only the public fields below.
#define DOWNSAMPLE(samp) \
    int jsimd_can_##samp##_downsample(void) { \
        ENCODER_CONTEXT; \
        struct jpeg_downsampler down = {0}; \
        ctx.downsample = &down; \
        return jsimd_set_##samp##_downsample(&ctx) == JSIMD_NEON; \
    } \
    void jsimd_##samp##_downsample(j_compress_ptr c, jpeg_component_info *comp, \
                                   JSAMPARRAY in, JSAMPARRAY out) { \
        jsimd_##samp##_downsample_neon(c->image_width, c->max_v_samp_factor, \
                                        comp->v_samp_factor, comp->width_in_blocks, in, out); \
    }
DOWNSAMPLE(h2v1)
DOWNSAMPLE(h2v2)

#define CAN_DECODE(name) \
    int jsimd_can_##name(void) { return can_decode(jsimd_set_##name); }

#define UPSAMPLE(name, width) \
    CAN_DECODE(name) \
    void jsimd_##name(j_decompress_ptr c, jpeg_component_info *comp, \
                      JSAMPARRAY in, JSAMPARRAY *out) { \
        jsimd_##name##_neon(c->max_v_samp_factor, width, in, out); \
    }
UPSAMPLE(h2v1_upsample, c->output_width)
UPSAMPLE(h2v2_upsample, c->output_width)
UPSAMPLE(h1v2_fancy_upsample, comp->downsampled_width)
UPSAMPLE(h2v1_fancy_upsample, comp->downsampled_width)
UPSAMPLE(h2v2_fancy_upsample, comp->downsampled_width)

#define MERGED(samp) \
    CAN_DECODE(samp##_merged_upsample) \
    void jsimd_##samp##_merged_upsample(j_decompress_ptr src, JSAMPIMAGE in, \
                                        JDIMENSION group, JSAMPARRAY out) { \
        struct jpeg_upsampler up = {0}; \
        struct jpeg_decompress_struct ctx = {.upsample = &up, \
                                             .out_color_space = src->out_color_space}; \
        j_decompress_ptr cinfo = &ctx; \
        SET_SIMD_EXTRGB_MERGED_UPSAMPLER(samp, neon); \
        up.merged_upsample_simd(src->output_width, in, group, out); \
    }
MERGED(h2v1)
MERGED(h2v2)

#define IDCT(name) \
    CAN_DECODE(idct_##name) \
    void jsimd_idct_##name(j_decompress_ptr c, jpeg_component_info *comp, \
                           JCOEFPTR block, JSAMPARRAY out, JDIMENSION col) { \
        jsimd_idct_##name##_neon(comp->dct_table, block, out, col); \
    }
IDCT(2x2)
IDCT(4x4)
IDCT(ifast)
IDCT(islow)
CAN_DECODE(idct_float)

int jsimd_can_huff_encode_one_block(void) {
    ENCODER_CONTEXT;
    struct jpeg_entropy_encoder entropy = {0};
    ctx.entropy = &entropy;
    return jsimd_set_huff_encode_one_block(&ctx) == JSIMD_NEON;
}

// The current kernel converts its two void pointers back to c_derived_tbl.
// Keep the caller's typed prototype on both historical entry points.
JOCTET *jsimd_huff_encode_one_block_neon(void *state, JOCTET *buf, JCOEFPTR block,
                                         int dc, c_derived_tbl *dct, c_derived_tbl *act) {
    return nimivue_jsimd_huff_encode_one_block_neon(state, buf, block, dc, dct, act);
}
JOCTET *jsimd_huff_encode_one_block(void *state, JOCTET *buf, JCOEFPTR block,
                                    int dc, c_derived_tbl *dct, c_derived_tbl *act) {
    return jsimd_huff_encode_one_block_neon(state, buf, block, dc, dct, act);
}
#endif
