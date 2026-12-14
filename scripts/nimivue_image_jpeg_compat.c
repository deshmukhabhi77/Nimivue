// ARM64 libjpeg-turbo 2.1.90 dispatch API backed by the pinned 3.2.1 kernels.
#include <stddef.h>
#include <stdio.h>
#ifdef LEGACY_LAYOUT
#include "legacy/jpeglib.h"
#else
#include "simd/jsimddct.h"
#include "simd/jsimd.h"
#include "simd/jsimdint.h"
#include "legacy/jsimd.h"
#include "legacy/jsimddct.h"

_Static_assert(JPEG_LIB_VERSION == 80 && BITS_IN_JSAMPLE == 8 && DCTSIZE == 8 &&
               sizeof(JDIMENSION) == 4 && sizeof(DCTELEM) == 2 && sizeof(JCOEF) == 2 &&
               sizeof(size_t) == 8, "Expected Android JPEG8 ABI");
#endif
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
    struct jpeg_decompress_struct ctx = {.master = &master, .is_decompressor = TRUE,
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
#endif
