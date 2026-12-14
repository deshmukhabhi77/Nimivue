// Compile this client against the original headers and link current Little CMS.
#include "lcms2_internal.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

void current_header_test(void);
void *Type_VideoSignal_Dup(cmsTagTypeHandler *, const void *, cmsUInt32Number);
void *Type_MHC2_Dup(cmsTagTypeHandler *, const void *, cmsUInt32Number);

static void plugin_test(void) {
    struct _cmsContext_struct a = {0}, b = {0};
    a.MemPool = _cmsCreateSubAlloc(NULL, 4096);
    b.MemPool = _cmsCreateSubAlloc(NULL, 4096);
    assert(a.MemPool && b.MemPool && _cmsSubAlloc(a.MemPool, 16));
    assert(!strcmp(_cmsSubAllocDup(a.MemPool, "copy", 5), "copy"));
    _cmsInstallAllocFunctions(NULL, &a.DefaultMemoryManager);
#define CHECK_CHUNK(name, index) do { \
    assert(_cmsContextGetClientChunk(NULL, index) == &_cms##name##Chunk); \
    _cmsAlloc##name##Chunk(&a, NULL); \
    _cmsAlloc##name##Chunk(&b, &a); \
    assert(a.chunks[index] && b.chunks[index] && a.chunks[index] != b.chunks[index]); \
} while (0)
    CHECK_CHUNK(MemPlugin, MemPlugin);
    assert(a.chunks[MemPlugin] == &a.DefaultMemoryManager);
    CHECK_CHUNK(LogError, Logger);
    CHECK_CHUNK(AlarmCodes, AlarmCodesContext);
    CHECK_CHUNK(AdaptationState, AdaptationStateContext);
    CHECK_CHUNK(InterpPlugin, InterpPlugin);
    CHECK_CHUNK(CurvesPlugin, CurvesPlugin);
    CHECK_CHUNK(FormattersPlugin, FormattersPlugin);
    CHECK_CHUNK(TagTypePlugin, TagTypePlugin);
    CHECK_CHUNK(TagPlugin, TagPlugin);
    CHECK_CHUNK(IntentsPlugin, IntentPlugin);
    CHECK_CHUNK(MPETypePlugin, MPEPlugin);
    CHECK_CHUNK(OptimizationPlugin, OptimizationPlugin);
    CHECK_CHUNK(TransformPlugin, TransformPlugin);
    CHECK_CHUNK(MutexPlugin, MutexPlugin);
    CHECK_CHUNK(ParallelizationPlugin, ParallelizationPlugin);
#undef CHECK_CHUNK
    _cmsSubAllocDestroy(b.MemPool);
    _cmsSubAllocDestroy(a.MemPool);

    cmsContext ctx = cmsCreateContext(NULL, NULL);
    assert(ctx && _cmsGetContext(ctx) == ctx && _cmsPluginMalloc(ctx, 32));
    assert(_cmsRegisterMemHandlerPlugin(ctx, NULL));
    assert(ctx->chunks[MemPlugin] == &ctx->DefaultMemoryManager);
    assert(_cmsRegisterInterpPlugin(ctx, NULL));
    assert(_cmsRegisterParametricCurvesPlugin(ctx, NULL));
    assert(_cmsRegisterFormattersPlugin(ctx, NULL));
    assert(_cmsRegisterTagTypePlugin(ctx, NULL));
    assert(_cmsRegisterTagPlugin(ctx, NULL));
    assert(_cmsRegisterRenderingIntentPlugin(ctx, NULL));
    assert(_cmsRegisterMultiProcessElementPlugin(ctx, NULL));
    assert(_cmsRegisterOptimizationPlugin(ctx, NULL));
    assert(_cmsRegisterTransformPlugin(ctx, NULL));
    assert(_cmsRegisterMutexPlugin(ctx, NULL));
    assert(_cmsRegisterParallelizationPlugin(ctx, NULL));
    assert(_cmsGetTagDescriptor(ctx, cmsSigMediaWhitePointTag)->ElemCount == 1);
    assert(_cmsGetTagTypeHandler(ctx, cmsSigXYZType)->Signature == cmsSigXYZType);

    cmsUInt32Number samples[] = {2};
    cmsUInt16Number table[] = {0, 65535}, in = 23000, out = 0;
    cmsInterpParams *params = _cmsComputeInterpParamsEx(ctx, samples, 1, 1, table, 0);
    assert(params && _cmsSetInterpolationRoutine(ctx, params));
    params->Interpolation.Lerp16(&in, &out, params);
    assert(out == in);
    _cmsFreeInterpParams(params);

    cmsTagTypeHandler handler = {.ContextID = ctx};
    cmsVideoSignalType video = {1, 2, 3, 1};
    void *dup = Type_VideoSignal_Dup(&handler, &video, 1);
    assert(dup && dup != &video && !memcmp(dup, &video, sizeof video));
    _cmsFree(ctx, dup);
    double curve[] = {0, 1};
    cmsMHC2Type mhc = {2, curve, curve, curve};
    cmsMHC2Type *copy = Type_MHC2_Dup(&handler, &mhc, 1);
    assert(copy && copy->RedCurve != curve && copy->GreenCurve != curve && copy->BlueCurve != curve);
    assert(copy->RedCurve[1] == 1 && copy->GreenCurve[1] == 1 && copy->BlueCurve[1] == 1);
    _cmsGetTagTypeHandler(ctx, cmsSigMHC2Type)->FreePtr(&handler, copy);
    cmsDeleteContext(ctx);
}

static void profile_test(cmsHPROFILE *p, cmsBool *bpc, cmsUInt32Number *intents, double *adaptation) {
    cmsHTRANSFORM t = _cmsChain2Lab(NULL, 1, TYPE_RGB_8, TYPE_Lab_16, intents, p, bpc, adaptation, 0);
    assert(t);
    cmsDeleteTransform(t);
    cmsPipeline *gamut = _cmsCreateGamutCheckPipeline(NULL, p, bpc, intents, adaptation, 1, p[0]);
    assert(gamut && cmsPipelineInputChannels(gamut) == 3);
    cmsPipelineFree(gamut);
    _cmsTRANSFORM alpha = {.InputFormat = TYPE_RGBA_8, .OutputFormat = TYPE_RGBA_8,
                           .dwOriginalFlags = cmsFLAGS_COPY_ALPHA};
    cmsStride stride = {8, 8, 0, 0};
    unsigned char src[8] = {1,2,3,4,5,6,7,8}, dst[8] = {0};
    _cmsHandleExtraChannels(&alpha, src, dst, 2, 1, &stride);
    assert(!dst[0] && dst[3] == 4 && dst[7] == 8);

    unsigned char data[8192];
    cmsUInt32Number size = sizeof data;
    assert(cmsSaveProfileToMem(p[0], data, &size));
    _cmsICCPROFILE icc = {0};
    icc.IOhandler = cmsOpenIOhandlerFromMem(NULL, data, size, "r");
    assert(icc.IOhandler && _cmsReadHeader(&icc));
    assert(_cmsSearchTag(&icc, cmsSigMediaWhitePointTag, TRUE) >= 0);
    assert(cmsCloseIOhandler(icc.IOhandler));
    icc.IOhandler = cmsOpenIOhandlerFromMem(NULL, data, sizeof data, "w");
    assert(icc.IOhandler && _cmsWriteHeader(&icc, size));
    assert(cmsCloseIOhandler(icc.IOhandler) && !memcmp(data + 36, "acsp", 4));
}

int main(void) {
    plugin_test();
    current_header_test();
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
    profile_test(p, bpc, intents, adaptation);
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
