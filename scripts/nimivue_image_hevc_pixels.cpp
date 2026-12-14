// Exercise the exported specializations from the same NDK archive used in
// the trial. Use declarations only so no local templates can satisfy calls.
#include <stddef.h>
#include <stdint.h>

enum IntraPredMode { INTRA_ANGULAR_26 = 26 };
template<class T> void transform_idct_add(T *, ptrdiff_t, int, const int16_t *, int);
template<class T> void add_residual_fallback(T *, ptrdiff_t, const int32_t *, int, int);
template<class T> void intra_prediction_DC(T *, int, int, int, T *);
template<class T> void intra_prediction_angular(T *, int, int, bool, int, int, IntraPredMode, int, int, T *);
extern const int intraPredAngle_table[35], invAngle_table[15], tab8_22[13];

template<class T> bool block(int depth) {
    T pixels[16] = {}, border[17];
    for (T &value : border) value = 91;
    intra_prediction_DC(pixels, 4, 4, 0, border + 8);
    for (T value : pixels) if (value != 91) return false;
    for (int i = 0; i < 4; ++i) border[9+i] = 30+i;
    intra_prediction_angular(pixels, 4, depth, true, 0, 0, INTRA_ANGULAR_26, 4, 0, border + 8);
    for (int i = 0; i < 16; ++i) if (pixels[i] != 30+i%4) return false;
    int16_t coeffs[16] = {128};
    transform_idct_add(pixels, 4, 4, coeffs, depth);
    for (int i = 0; i < 16; ++i) if (pixels[i] != 30+i%4+(1 << (depth-8))) return false;
    int32_t residual[16] = {-100, 1024, 1};
    add_residual_fallback(pixels, 4, residual, 4, depth);
    return pixels[0] == 0 && pixels[1] == (1 << depth)-1 && pixels[2] == 33+(1 << (depth-8));
}

int main() {
    return !(intraPredAngle_table[2] == 32 && invAngle_table[7] == -256 &&
             tab8_22[12] == 37 && block<uint8_t>(8) && block<uint16_t>(10));
}
