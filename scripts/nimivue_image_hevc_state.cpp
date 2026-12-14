// Provide the out-of-line constructors declared by the original client.
// Only the declarations come from the historical header. The 1.1.3 table
// has the same two pointer fields with these initializers in its class body.
#include "libde265/cabac.h"
static_assert(sizeof(context_model_table) == 2 * sizeof(void*));
context_model_table::context_model_table() : model(nullptr), refcnt(nullptr) {}

// These objects belong to old callers. Never pass them to the current
// decoder, whose queues, locks, offsets and storage have changed.
#include "libde265/legacy-state.h"
#include <climits>
#include <cstdlib>
#include <cstring>
#include <new>

static_assert(sizeof(nal_header) == 3 && sizeof(NAL_unit) == 64);
static_assert(sizeof(raw_hash_data) == 16 && sizeof(error_queue) == 168);
static_assert(sizeof(de265_progress_lock) == alignof(pthread_mutex_t) + sizeof(pthread_mutex_t) + sizeof(pthread_cond_t));

de265_progress_lock::de265_progress_lock() : mProgress(0) {
    pthread_mutex_init(&mutex, nullptr);
    pthread_cond_init(&cond, nullptr);
}
de265_progress_lock::~de265_progress_lock() {
    pthread_cond_destroy(&cond);
    pthread_mutex_destroy(&mutex);
}
int de265_progress_lock::get_progress() const {
    return __atomic_load_n(&mProgress, __ATOMIC_ACQUIRE);
}
void de265_progress_lock::wait_for_progress(int goal) {
    if (get_progress() >= goal) return;
    pthread_mutex_lock(&mutex);
    while (get_progress() < goal) pthread_cond_wait(&cond, &mutex);
    pthread_mutex_unlock(&mutex);
}
void de265_progress_lock::set_progress(int value) {
    pthread_mutex_lock(&mutex);
    if (value > get_progress()) {
        __atomic_store_n(&mProgress, value, __ATOMIC_RELEASE);
        pthread_cond_broadcast(&cond);
    }
    pthread_mutex_unlock(&mutex);
}
void de265_progress_lock::increase_progress(int delta) {
    pthread_mutex_lock(&mutex);
    __atomic_add_fetch(&mProgress, delta, __ATOMIC_RELEASE);
    pthread_cond_broadcast(&cond);
    pthread_mutex_unlock(&mutex);
}

// The historical object has no space for a mutex. Serialize the small
// bounded queues separately from the decoder's modern vector storage.
static pthread_mutex_t queue_lock = PTHREAD_MUTEX_INITIALIZER;
error_queue::error_queue() : nWarnings(0), nWarningsShown(0) {}
void error_queue::add_warning(de265_error warning, bool once) {
    pthread_mutex_lock(&queue_lock);
    bool seen = false;
    if (once) {
        for (int i = 0; i < nWarningsShown; ++i) seen |= warnings_shown[i] == warning;
        if (!seen && nWarningsShown < MAX_WARNINGS) warnings_shown[nWarningsShown++] = warning;
    }
    if (!seen) {
        if (nWarnings < MAX_WARNINGS) warnings[nWarnings++] = warning;
        else warnings[MAX_WARNINGS-1] = DE265_WARNING_WARNING_BUFFER_FULL;
    }
    pthread_mutex_unlock(&queue_lock);
}
de265_error error_queue::get_warning() {
    pthread_mutex_lock(&queue_lock);
    de265_error result = DE265_OK;
    if (nWarnings) {
        result = warnings[0];
        --nWarnings;
        std::memmove(warnings, warnings + 1, nWarnings * sizeof(*warnings));
    }
    pthread_mutex_unlock(&queue_lock);
    return result;
}

raw_hash_data::raw_hash_data(int width, int stride)
    : mWidth(width), mStride(stride), mMem(nullptr) {}
raw_hash_data::~raw_hash_data() { delete[] mMem; }
raw_hash_data::data_chunk raw_hash_data::prepare_8bit(const uint8_t* src, int row) {
    if (!src || row < 0 || mWidth <= 0 || mStride < mWidth) return {nullptr, 0};
    return {src + size_t(row)*mStride, mWidth};
}
raw_hash_data::data_chunk raw_hash_data::prepare_16bit(const uint8_t* src, int row) {
    if (!src || row < 0 || mWidth <= 0 || mWidth > INT_MAX/2 || mStride < mWidth)
        return {nullptr, 0};
    static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__);
    if (!mMem) mMem = new (std::nothrow) uint8_t[2*mWidth];
    if (!mMem) return {nullptr, 0};
    std::memcpy(mMem, src + size_t(row)*mStride*2, 2*mWidth);
    return {mMem, 2*mWidth};
}

void nal_header::read(bitreader* reader) {
    const unsigned fields = get_bits(reader, 16);
    nal_unit_type = (fields >> 9) & 63;
    nuh_layer_id = (fields >> 3) & 63;
    nuh_temporal_id = (fields & 7) - 1;
}
void nal_header::write(CABAC_encoder& writer) const {
    writer.skip_bits(1);
    writer.write_bits(nal_unit_type, 6);
    writer.write_bits(nuh_layer_id, 6);
    writer.write_bits(nuh_temporal_id + 1, 3);
}

NAL_unit::NAL_unit() : pts(0), user_data(nullptr), nal_data(nullptr), data_size(0), capacity(0) {}
NAL_unit::~NAL_unit() { std::free(nal_data); }
void NAL_unit::clear() {
    header = {};
    pts = 0;
    user_data = nullptr;
    data_size = 0;
    skipped_bytes.clear();
}
bool NAL_unit::resize(int size) {
    if (size < 0) return false;
    if (size <= capacity) return true;
    const int64_t growth = int64_t(capacity) + capacity/2;
    const int target = growth > size && growth <= INT_MAX ? int(growth) : size;
    auto* buffer = static_cast<unsigned char*>(std::realloc(nal_data, target));
    if (!buffer) return false;
    nal_data = buffer;
    capacity = target;
    return true;
}
bool NAL_unit::append(const unsigned char* bytes, int count) {
    if (count < 0 || data_size < 0 || data_size > capacity || count > INT_MAX-data_size ||
        (count && !bytes)) return false;
    const uintptr_t offset = uintptr_t(bytes) - uintptr_t(nal_data);
    const bool internal = offset < uintptr_t(capacity);
    if (internal && size_t(count) > capacity-offset) return false;
    if (!resize(data_size + count)) return false;
    if (count) std::memmove(nal_data + data_size, internal ? nal_data + offset : bytes, count);
    data_size += count;
    return true;
}
bool NAL_unit::set_data(const unsigned char* bytes, int count) {
    const int previous = data_size;
    data_size = 0;
    if (append(bytes, count)) return true;
    data_size = previous;
    return false;
}
void NAL_unit::insert_skipped_byte(int pos) { skipped_bytes.push_back(pos); }
int NAL_unit::num_skipped_bytes_before(int pos, int header_size) const {
    for (size_t i = skipped_bytes.size(); i; --i)
        if (skipped_bytes[i-1] <= int64_t(pos) + header_size) return int(i);
    return 0;
}
void NAL_unit::remove_stuffing_bytes() {
    if (data_size < 0 || data_size > capacity) return;
    int out = 0, zeros = 0;
    const size_t prior = skipped_bytes.size();
    for (int i = 0; i < data_size; ++i) {
        const unsigned char value = nal_data[i];
        if (zeros >= 2 && value == 3) {
            if (prior + i <= INT_MAX) insert_skipped_byte(int(prior + i));
            zeros = 0;
        } else {
            nal_data[out++] = value;
            zeros = value ? 0 : zeros + 1;
        }
    }
    data_size = out;
}
