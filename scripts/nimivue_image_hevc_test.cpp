// Compile this consumer separately with the 1.0.9 declarations only.
#include <algorithm>
#include <cassert>
#include "libde265/threads.h"
#include "libde265/bitstream.h"
#include "libde265/fallback-motion.h"

static_assert(sizeof(bitreader) == 32 && offsetof(bitreader, data) == 0 &&
              offsetof(bitreader, bytes_remaining) == 8 && offsetof(bitreader, nextbits) == 16 &&
              offsetof(bitreader, nextbits_cnt) == 24);

static void bits() {
    bitreader r;
    uint8_t data[] = {0xaa, 0x55, 0x31, 1, 2, 3, 4, 5, 6, 7};
    bitreader_init(&r, data, sizeof data);
    assert(peek_bits(&r, 8) == 0xaa && get_bits(&r, 4) == 10);
    skip_bits_fast(&r, 4);
    assert(get_bits_fast(&r, 8) == 0x55);
    bitreader_refill(&r);
    assert(r.nextbits_cnt == 64 && r.bytes_remaining == 0);
    skip_bits(&r, 2);
    skip_to_byte_boundary(&r);
    assert(peek_bits(&r, 16) == 0x0102);
    prepare_for_CABAC(&r);
    assert(r.data == data+3 && r.bytes_remaining == 7 && r.nextbits_cnt == 0);
    assert(get_bits(&r, 32) == 0x01020304);
    uint8_t codes[] = {0xa6};
    bitreader_init(&r, codes, 1);
    assert(get_uvlc(&r) == 0 && get_svlc(&r) == 1 && get_svlc(&r) == -1);
    assert(get_uvlc(&r) == UVLC_ERROR);
    for (uint8_t v : {0x80, 0x81, 0x00}) {
        bitreader_init(&r, &v, 1);
        assert(check_rbsp_trailing_bits(&r) == (v == 0x80));
    }
}

struct Sync {
    de265_mutex mutex;
    de265_cond cond;
    bool ready = false;
};

static void threads() {
    Sync s;
    de265_thread t;
    de265_mutex_init(&s.mutex);
    de265_cond_init(&s.cond);
    de265_mutex_lock(&s.mutex);
    assert(de265_thread_create(&t, [](void* arg) -> void* {
        auto& q = *static_cast<Sync*>(arg);
        de265_mutex_lock(&q.mutex);
        q.ready = true;
        de265_cond_signal(&q.cond);
        de265_mutex_unlock(&q.mutex);
        return nullptr;
    }, &s) == 0);
    while (!s.ready) de265_cond_wait(&s.cond, &s.mutex);
    de265_cond_broadcast(&s.cond, &s.mutex);
    de265_mutex_unlock(&s.mutex);
    de265_thread_join(t);
    de265_cond_destroy(&s.cond);
    de265_mutex_destroy(&s.mutex);
}

// The original fractional template was instantiated in fallback-motion.cc.
template<class Pixel>
void put_qpel_fallback(int16_t*, ptrdiff_t, const Pixel*, ptrdiff_t,
                       int, int, int16_t*, int, int, int);

template<class T>
static void check(T (&block)[16], int value) {
    for (auto& v : block) {
        assert(v == value);
        v = 0;
    }
}

template<class Pixel>
static void predict(int depth) {
    Pixel src[256];
    std::fill_n(src, 256, 7);
    auto p = src + 6*16 + 6;
    int16_t out[16] = {}, tmp[4096] = {};
    int value = 7 << (14-depth);
    put_qpel_fallback(out, 4, p, 16, 4, 4, tmp, 1, 1, depth);
    check(out, value);
    put_epel_hv_fallback(out, 4, p, 16, 4, 4, 1, 1, tmp, depth);
    check(out, value);
    if constexpr (sizeof(Pixel) == 2) {
        put_epel_16_fallback(out, 4, p, 16, 4, 4, 1, 1, tmp, depth);
        check(out, value);
        put_qpel_0_0_fallback_16(out, 4, p, 16, 4, 4, tmp, depth);
        check(out, value);
        std::fill_n(out, 16, value);
        uint16_t dest[16] = {};
        put_unweighted_pred_16_fallback(dest, 4, out, 4, 4, 4, depth);
        check(dest, 7);
        put_weighted_pred_16_fallback(dest, 4, out, 4, 4, 4, 1, 0, 4, depth);
        check(dest, 7);
        put_weighted_pred_avg_16_fallback(dest, 4, out, out, 4, 4, 4, depth);
        check(dest, 7);
        put_weighted_bipred_16_fallback(dest, 4, out, out, 4, 4, 4, 1, 0, 1, 0, 4, depth);
        check(dest, 7);
    }
}

#include "libde265/cabac.h"
static_assert(sizeof(CABAC_decoder) == 40 && offsetof(CABAC_decoder, range) == 24 &&
              offsetof(CABAC_decoder, value) == 28 && offsetof(CABAC_decoder, bits_needed) == 32);
static_assert(sizeof(context_model) == 1 && sizeof(context_model_table) == 16);
static_assert(sizeof(CABAC_encoder_bitstream) == 56 && sizeof(CABAC_encoder_estim) == 24);
int decode_CABAC_FL_bypass_parallel(CABAC_decoder*, int);

static void entropy() {
    uint8_t data[32] = {};
    CABAC_decoder d;
    init_CABAC_decoder(&d, data, sizeof data);
    init_CABAC_decoder_2(&d);
    assert(d.bitstream_curr == data + 2 && d.range == 510 && d.value == 0 && d.bits_needed == -8);
    context_model m = {};
    assert(decode_CABAC_bit(&d, &m) == 0);
    assert(decode_CABAC_TU(&d, 3, &m) == 0);
    assert(decode_CABAC_bypass(&d) == 0);
    assert(decode_CABAC_TU_bypass(&d, 3) == 0);
    assert(decode_CABAC_FL_bypass(&d, 12) == 0);
    assert(decode_CABAC_FL_bypass_parallel(&d, 5) == 0);
    assert(decode_CABAC_TR_bypass(&d, 1, 4) == 0);
    assert(decode_CABAC_EGk_bypass(&d, 1) == 0);
    assert(decode_CABAC_term_bit(&d) == 0);

    struct Derived : context_model_table {};
    Derived derived;
    derived.init(1, 22);
    context_model_table table;
    table.init(1, 22);
    assert(derived == table);
    context_model_table copy = table;
    copy.decouple();
    assert(copy == table);
    copy[0].MPSbit ^= 1;
    assert(copy[0] != table[0]);
    auto moved = copy.transfer();
    assert(moved[0] != table[0]);
    moved.release();

    CABAC_encoder_bitstream stream;
    CABAC_encoder* enc = &stream;
    enc->reset();
    enc->write_startcode();
    enc->write_bits(0x5a, 8);
    enc->flush_VLC();
    assert(enc->size() == 4 && stream.data()[2] == 1 && stream.data()[3] == 0x5a);
    enc->init_CABAC();
    enc->set_context_models(&table);
    enc->write_CABAC_bit(0, 1);
    enc->write_CABAC_bypass(0);
    enc->write_CABAC_term_bit(1);
    enc->flush_CABAC();
    assert(enc->size() > 4);
    CABAC_encoder_estim_constant estimate;
    estimate.set_context_models(&table);
    estimate.write_CABAC_bit(0, 1);
    assert(estimate.getFracBits() > 0);
}

#include "libde265/legacy-state.h"
#include <cstring>

// Exercise base and complete constructor/destructor variants.
template<class T> struct Child : T { using T::T; };
static void state() {
    Child<de265_progress_lock> derived;
    de265_progress_lock lock;
    de265_thread thread;
    assert(de265_thread_create(&thread, [](void* arg) -> void* {
        auto* gate = static_cast<de265_progress_lock*>(arg);
        gate->wait_for_progress(2);
        gate->increase_progress(1);
        return nullptr;
    }, &lock) == 0);
    lock.set_progress(2);
    lock.wait_for_progress(3);
    lock.set_progress(1);
    de265_thread_join(thread);
    assert(lock.get_progress() == 3 && derived.get_progress() == 0);

    Child<error_queue> child_queue;
    error_queue queue;
    for (int i = 0; i < 2; ++i)
        queue.add_warning(DE265_WARNING_SPS_HEADER_INVALID, true);
    assert(queue.get_warning() == DE265_WARNING_SPS_HEADER_INVALID);
    assert(queue.get_warning() == DE265_OK && child_queue.get_warning() == DE265_OK);
    for (int i = 0; i <= MAX_WARNINGS; ++i)
        queue.add_warning(DE265_WARNING_SPS_HEADER_INVALID, false);
    for (int i = 1; i < MAX_WARNINGS; ++i)
        assert(queue.get_warning() == DE265_WARNING_SPS_HEADER_INVALID);
    assert(queue.get_warning() == DE265_WARNING_WARNING_BUFFER_FULL);

    raw_hash_data rows(2, 3);
    Child<raw_hash_data> child_rows(2, 3);
    uint8_t samples[12] = {1,2,3,4,5,6,7,8,9,10,11,12};
    auto bytes = rows.prepare_8bit(samples, 1);
    auto words = child_rows.prepare_16bit(samples, 1);
    assert(bytes.data == samples+3 && bytes.len == 2);
    assert(words.len == 4 && !std::memcmp(words.data, samples+6, 4));

    Child<NAL_unit> child_unit;
    NAL_unit unit;
    uint8_t packet[] = {0x42,1,0,0,3,3,0,0,3,2};
    assert(unit.resize(4) && unit.set_data(packet, 4) && unit.append(packet+4, 6));
    unit.remove_stuffing_bytes();
    assert(unit.size() == 8 && unit.data()[4] == 3 && unit.data()[7] == 2);
    assert(unit.num_skipped_bytes() == 2 && unit.num_skipped_bytes_before(3, 2) == 1);
    child_unit.insert_skipped_byte(2);
    assert(child_unit.num_skipped_bytes() == 1);
    bitreader reader;
    bitreader_init(&reader, unit.data(), unit.size());
    unit.header.read(&reader);
    assert(unit.header.nal_unit_type == 33 && unit.header.nuh_temporal_id == 0);
    CABAC_encoder_bitstream output;
    output.reset();
    unit.header.write(output);
    output.flush_VLC();
    assert(output.size() == 2 && !std::memcmp(output.data(), packet, 2));
    unit.clear();
    assert(unit.size() == 0 && unit.num_skipped_bytes() == 0 && !unit.header.nal_unit_type);
}

int main() {
    state();
    entropy();
    bits();
    threads();
    predict<uint8_t>(8);
    predict<uint16_t>(10);
}
