// Compile this client against the original headers and link current Little CMS.
#include "lcms2_internal.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    cmsHPROFILE p[] = {cmsCreate_sRGBProfile(), cmsCreate_sRGBProfile()};
    assert(p[0] && p[1]);
    cmsCIEXYZ white;
    cmsMAT3 m;
    const cmsCIExyYTRIPLE rgb = {{.64, .33, 1}, {.30, .60, 1}, {.15, .06, 1}};
    assert(_cmsReadMediaWhitePoint(&white, p[0]) && fabs(white.Y - 1) < 1e-5);
    assert(_cmsReadCHAD(&m, p[0]));
    assert(_cmsAdaptationMatrix(&m, NULL, &white, &white) && _cmsMAT3isIdentity(&m));
    assert(_cmsBuildRGB2XYZtransferMatrix(&m, cmsD50_xyY(), &rgb));
    cmsUInt16Number *hi, *lo;
    cmsUInt32Number count;
    assert(_cmsEndPointsBySpace(cmsSigRgbData, &hi, &lo, &count));
    assert(count == 3 && hi[0] == 65535 && lo[2] == 0);
    assert(_cmsFormatterIs8bit(TYPE_RGB_8) && !_cmsFormatterIs8bit(TYPE_RGB_16));
    assert(_cmsFormatterIsFloat(TYPE_RGB_FLT) && !_cmsFormatterIsFloat(TYPE_RGB_8));
    char tag[5];
    _cmsTagSignature2String(tag, cmsSigMediaWhitePointTag);
    assert(strcmp(tag, "wtpt") == 0);
    assert(_cmsGetTagTrueType(p[0], cmsSigMediaWhitePointTag) == cmsSigXYZType);

    cmsUInt32Number intents[2] = {INTENT_PERCEPTUAL, INTENT_PERCEPTUAL};
    cmsBool bpc[2] = {0, 0};
    cmsFloat64Number adaptation[2] = {1, 1};
    cmsPipeline *pipe = _cmsLinkProfiles(NULL, 2, intents, p, bpc, adaptation, 0);
    assert(pipe && cmsPipelineInputChannels(pipe) == 3 && cmsPipelineOutputChannels(pipe) == 3);
    cmsPipelineFree(pipe);
    // A black-channel curve requires CMYK, so the RGB pair must be rejected.
    assert(!_cmsBuildKToneCurve(NULL, 16, 2, intents, p, bpc, adaptation, 0));

    cmsSEQ *seq = _cmsCompileProfileSequence(NULL, 2, p);
    assert(seq && seq->n == 2 && _cmsWriteProfileSequence(p[1], seq));
    cmsFreeProfileSequenceDescription(seq);
    seq = _cmsReadProfileSequence(p[1]);
    assert(seq && seq->n == 2);
    cmsFreeProfileSequenceDescription(seq);
    cmsCloseProfile(p[0]);
    cmsCloseProfile(p[1]);

    cmsStage *stages[] = {
        _cmsStageAllocLabV2ToV4curves(NULL), _cmsStageAllocLabPrelin(NULL),
        _cmsStageClipNegatives(NULL, 3), _cmsStageNormalizeToLabFloat(NULL),
        _cmsStageNormalizeFromLabFloat(NULL), _cmsStageNormalizeToXyzFloat(NULL),
        _cmsStageNormalizeFromXyzFloat(NULL)
    };
    assert(stages[0] && _cmsStageGetPtrToCurveSet(stages[0])[0]);
    for (size_t i = 0; i < sizeof stages / sizeof stages[0]; ++i) {
        assert(stages[i] && cmsStageInputChannels(stages[i]) == 3);
        cmsStageFree(stages[i]);
    }
    puts("LCMS_CLIENT_OK");
}
