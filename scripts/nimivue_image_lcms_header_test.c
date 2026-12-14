// Compiled with the current headers. The old context prefix must coexist
// with the new header callbacks, including after a context is duplicated.
#include "lcms2_plugin.h"
#include <assert.h>

static unsigned reads, writes;
static cmsBool read_header(cmsContext ctx, cmsHPROFILE p, cmsIOHANDLER *io) {
    assert(ctx && p && io);
    ++reads;
    return TRUE;
}
static cmsBool write_header(cmsContext ctx, cmsHPROFILE p, cmsIOHANDLER *io) {
    assert(ctx && p && io);
    ++writes;
    return TRUE;
}

void current_header_test(void) {
    cmsPluginHeader plugin = {{cmsPluginMagicNumber, LCMS_VERSION, cmsPluginHeaderSig, NULL},
                              0x04400000, read_header, write_header};
    cmsContext ctx = cmsCreateContext(&plugin, NULL);
    assert(ctx);
    cmsContext copy = cmsDupContext(ctx, NULL);
    assert(copy);
    cmsDeleteContext(ctx);
    cmsHPROFILE p = cmsCreate_sRGBProfileTHR(copy);
    unsigned char data[8192];
    cmsUInt32Number size = sizeof data;
    assert(p && cmsSaveProfileToMem(p, data, &size) && writes);
    cmsCloseProfile(p);
    p = cmsOpenProfileFromMemTHR(copy, data, size);
    assert(p && reads);
    cmsCloseProfile(p);
    cmsUnregisterPluginsTHR(copy);
    unsigned before = reads;
    p = cmsOpenProfileFromMemTHR(copy, data, size);
    assert(p && reads == before);
    cmsCloseProfile(p);
    cmsDeleteContext(copy);
}
