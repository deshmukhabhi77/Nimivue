// Provide the out-of-line constructors declared by the original client.
// Only the declarations come from the historical header. The 1.1.3 table
// has the same two pointer fields with these initializers in its class body.
#include "libde265/cabac.h"
static_assert(sizeof(context_model_table) == 2 * sizeof(void*));
context_model_table::context_model_table() : model(nullptr), refcnt(nullptr) {}
