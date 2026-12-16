#include "libtorrserver.h"
#define TYPECHECK(fn, type) _Static_assert(__builtin_types_compatible_p(__typeof__(&fn), type), #fn)
TYPECHECK(freeStr, void (*)(char*));
TYPECHECK(tsAddTrackers, void (*)(char*));
TYPECHECK(tsInitLogCallback, void (*)(LogCallback));
TYPECHECK(tsStart, int (*)(char*, char*, char*, char*));
TYPECHECK(tsStop, void (*)(void));
TYPECHECK(tsWait, char* (*)(void));
_Static_assert(__builtin_types_compatible_p(LogCallback, void (*)(const char*)), "LogCallback");