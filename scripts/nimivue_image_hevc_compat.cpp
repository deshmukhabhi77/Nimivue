// Compatibility entry points for the isolated Android image trial.
// Only the current libde265 kernels are linked. The decoder itself keeps
// its current thread pool, bitstream parser and high bit depth dispatch.
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <pthread.h>
#include "fallback-motion.h"

int de265_thread_create(pthread_t* t, void* (*start)(void*), void* arg) {
    return pthread_create(t, nullptr, start, arg);
}
void de265_thread_join(pthread_t t) { pthread_join(t, nullptr); }
void de265_mutex_init(pthread_mutex_t* m) { pthread_mutex_init(m, nullptr); }
void de265_mutex_destroy(pthread_mutex_t* m) { pthread_mutex_destroy(m); }
void de265_mutex_lock(pthread_mutex_t* m) { pthread_mutex_lock(m); }
void de265_mutex_unlock(pthread_mutex_t* m) { pthread_mutex_unlock(m); }
void de265_cond_init(pthread_cond_t* c) { pthread_cond_init(c, nullptr); }
void de265_cond_destroy(pthread_cond_t* c) { pthread_cond_destroy(c); }
void de265_cond_broadcast(pthread_cond_t* c, pthread_mutex_t*) { pthread_cond_broadcast(c); }
void de265_cond_wait(pthread_cond_t* c, pthread_mutex_t* m) { pthread_cond_wait(c, m); }
void de265_cond_signal(pthread_cond_t* c) { pthread_cond_signal(c); }

// The 1.0.9 caller owns this storage. Use its byte representation without
// creating a conflicting definition of the current bitreader class.
class bitreader;
namespace {
struct Bits {
    uint8_t* data;
    int remaining;
    uint64_t cache;
    int count;

    bool fill() {
        if (count < 0 || count > 64 || remaining < 0 || (remaining && !data)) return false;
        while (count <= 56 && remaining) {
            cache |= uint64_t(*data++) << (56 - count);
            --remaining;
            count += 8;
        }
        return true;
    }
    int take(int n, bool consume = true) {
        if (n < 1 || n > 32 || (n > count && !fill()) || count < n || count > 64)
            return 0;
        int out = int(cache >> (64 - n));
        if (consume) {
            cache <<= n;
            count -= n;
        }
        return out;
    }
};
static_assert(sizeof(Bits) == 32 && offsetof(Bits, remaining) == 8 &&
              offsetof(Bits, cache) == 16 && offsetof(Bits, count) == 24);
struct State : Bits {
    bitreader* address;
    explicit State(bitreader* p) : address(p) {
        std::memcpy(static_cast<Bits*>(this), p, sizeof(Bits));
    }
    ~State() { std::memcpy(address, static_cast<Bits*>(this), sizeof(Bits)); }
};
constexpr int invalid_code = -99999;
}

void bitreader_init(bitreader* p, uint8_t* data, int len) {
    Bits b{data, data && len > 0 ? len : 0, 0, 0};
    b.fill();
    std::memcpy(p, &b, sizeof b);
}
void bitreader_refill(bitreader* p) { State(p).fill(); }
int get_bits(bitreader* p, int n) { return State(p).take(n); }
int get_bits_fast(bitreader* p, int n) { return get_bits(p, n); }
int peek_bits(bitreader* p, int n) { return State(p).take(n, false); }
void skip_bits(bitreader* p, int n) {
    State b(p);
    if (n > 0 && n < 64 && (n <= b.count || b.fill()) && n <= b.count) {
        b.cache <<= n;
        b.count -= n;
    }
}
void skip_bits_fast(bitreader* p, int n) { skip_bits(p, n); }
void skip_to_byte_boundary(bitreader* p) {
    State b(p);
    int skip = b.count & 7;
    b.cache <<= skip;
    b.count -= skip;
}
void prepare_for_CABAC(bitreader* p) {
    skip_to_byte_boundary(p);
    State b(p);
    if (b.count > 0 && b.count <= 64 && b.data) {
        b.data -= b.count / 8;
        b.remaining += b.count / 8;
    }
    b.count = 0;
    b.cache = 0;
}
int get_uvlc(bitreader* p) {
    State b(p);
    int zeros = 0;
    while (!b.take(1)) if (++zeros > 20) return invalid_code;
    if (!zeros) return 0;
    if (b.count < zeros && (!b.fill() || b.count < zeros)) return invalid_code;
    return (1 << zeros) - 1 + b.take(zeros);
}
int get_svlc(bitreader* p) {
    int v = get_uvlc(p);
    if (v == invalid_code) return v;
    return (v & 1) ? (v + 1) / 2 : -(v / 2);
}
bool check_rbsp_trailing_bits(bitreader* p) {
    State b(p);
    if (!b.fill() || !b.take(1)) return false;
    while (b.count > 0 || b.remaining > 0) if (b.take(1)) return false;
    return true;
}

// 1.1.x templates the intermediate pixel type. Old callers supply int16_t.
void put_unweighted_pred_16_fallback(uint16_t* d, ptrdiff_t ds, const int16_t* s,
                                     ptrdiff_t ss, int w, int h, int depth) {
    put_unweighted_pred_16_fallback<int16_t>(d, ds, s, ss, w, h, depth);
}
void put_weighted_pred_16_fallback(uint16_t* d, ptrdiff_t ds, const int16_t* s,
                                   ptrdiff_t ss, int w, int h, int weight,
                                   int offset, int shift, int depth) {
    put_weighted_pred_16_fallback<int16_t>(d, ds, s, ss, w, h, weight, offset, shift, depth);
}
void put_weighted_pred_avg_16_fallback(uint16_t* d, ptrdiff_t ds, const int16_t* a,
                                       const int16_t* b, ptrdiff_t ss, int w, int h, int depth) {
    put_weighted_pred_avg_16_fallback<int16_t>(d, ds, a, b, ss, w, h, depth);
}
void put_weighted_bipred_16_fallback(uint16_t* d, ptrdiff_t ds, const int16_t* a,
                                     const int16_t* b, ptrdiff_t ss, int w, int h,
                                     int wa, int oa, int wb, int ob, int shift, int depth) {
    put_weighted_bipred_16_fallback<int16_t>(d, ds, a, b, ss, w, h, wa, oa, wb, ob, shift, depth);
}
void put_epel_16_fallback(int16_t* d, ptrdiff_t ds, const uint16_t* s, ptrdiff_t ss,
                          int w, int h, int x, int y, int16_t* tmp, int depth) {
    put_epel_16_fallback<int16_t>(d, ds, s, ss, w, h, x, y, tmp, depth);
}
void put_qpel_0_0_fallback_16(int16_t* d, ptrdiff_t ds, const uint16_t* s, ptrdiff_t ss,
                              int w, int h, int16_t* tmp, int depth) {
    put_qpel_0_0_fallback_16<int16_t>(d, ds, s, ss, w, h, tmp, depth);
}

// The two fractional-pixel templates gained a second template argument.
template<class Pixel, class Intermediate>
void put_qpel_fallback(Intermediate*, ptrdiff_t, const Pixel*, ptrdiff_t,
                       int, int, Intermediate*, int, int, int);

template<class Pixel>
void put_qpel_fallback(int16_t* d, ptrdiff_t ds, const Pixel* s, ptrdiff_t ss,
                       int w, int h, int16_t* tmp, int x, int y, int depth) {
    put_qpel_fallback<Pixel, int16_t>(d, ds, s, ss, w, h, tmp, x, y, depth);
}
template<class Pixel>
void put_epel_hv_fallback(int16_t* d, ptrdiff_t ds, const Pixel* s, ptrdiff_t ss,
                          int w, int h, int x, int y, int16_t* tmp, int depth) {
    put_epel_hv_fallback<Pixel, int16_t>(d, ds, s, ss, w, h, x, y, tmp, depth);
}
template void put_qpel_fallback<uint8_t>(int16_t*, ptrdiff_t, const uint8_t*, ptrdiff_t,
                                         int, int, int16_t*, int, int, int);
template void put_qpel_fallback<uint16_t>(int16_t*, ptrdiff_t, const uint16_t*, ptrdiff_t,
                                          int, int, int16_t*, int, int, int);
template void put_epel_hv_fallback<uint8_t>(int16_t*, ptrdiff_t, const uint8_t*, ptrdiff_t,
                                            int, int, int, int, int16_t*, int);
template void put_epel_hv_fallback<uint16_t>(int16_t*, ptrdiff_t, const uint16_t*, ptrdiff_t,
                                             int, int, int, int, int16_t*, int);

// The old CABAC decoder was a caller-owned record. Run the current
// implementation on a local copy and preserve its updated state.
#include "libde265/cabac.h"
#include <type_traits>
static_assert(std::is_trivially_copyable_v<CABAC_decoder> && sizeof(CABAC_decoder) == 40);
static_assert(sizeof(context_model) == 1 && sizeof(context_model_table) == 16);
static_assert(sizeof(CABAC_encoder_bitstream) == 56 && sizeof(CABAC_encoder_estim) == 24);

namespace {
struct DecoderState {
    CABAC_decoder value;
    CABAC_decoder* caller;
    explicit DecoderState(CABAC_decoder* p) : caller(p) {
        std::memcpy(&value, p, sizeof value);
    }
    ~DecoderState() { std::memcpy(caller, &value, sizeof value); }
};
}

void init_CABAC_decoder(CABAC_decoder* p, uint8_t* data, int len) {
    CABAC_decoder d;
    d.init(data, len);
    std::memcpy(p, &d, sizeof d);
}
void init_CABAC_decoder_2(CABAC_decoder* p) { DecoderState(p).value.init_CABAC(); }
int decode_CABAC_bit(CABAC_decoder* p, context_model* m) {
    return DecoderState(p).value.decode_bit(m);
}
int decode_CABAC_TU(CABAC_decoder* p, int max, context_model* m) {
    return DecoderState(p).value.decode_TU(max, m);
}
int decode_CABAC_term_bit(CABAC_decoder* p) { return DecoderState(p).value.decode_term_bit(); }
int decode_CABAC_bypass(CABAC_decoder* p) { return DecoderState(p).value.decode_bypass(); }
int decode_CABAC_TU_bypass(CABAC_decoder* p, int max) {
    return DecoderState(p).value.decode_TU_bypass(max);
}
int decode_CABAC_FL_bypass(CABAC_decoder* p, int n) {
    return static_cast<int>(DecoderState(p).value.decode_FL_bypass(n));
}
int decode_CABAC_FL_bypass_parallel(CABAC_decoder* p, int n) {
    // The current selector uses the parallel kernel for groups of 1..8 bits.
    return decode_CABAC_FL_bypass(p, n);
}
int decode_CABAC_TR_bypass(CABAC_decoder* p, int rice, int max) {
    return DecoderState(p).value.decode_TR_bypass(rice, max);
}
int decode_CABAC_EGk_bypass(CABAC_decoder* p, int k) {
    return static_cast<int>(DecoderState(p).value.decode_EGk_bypass(k));
}
