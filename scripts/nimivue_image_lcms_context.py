"""Preserve the Little CMS 2.16 context prefix in the isolated 2.20 build."""
from nimivue_native_backports import checked_file, edit_exact


def context_header(text):
    # HeaderPlugin is the first new index. Appending its slot *after* the
    # original allocator preserves every address in a 2.16 client context.
    text = edit_exact(text, "void* chunks[MemoryClientMax];", "void* chunks[HeaderPlugin];")
    return edit_exact(text, "Cannot be overridden\n};",
                      "Cannot be overridden\n    void* HeaderChunk;\n};")


def header_slot(text):
    return text.replace("->chunks[HeaderPlugin]", "->HeaderChunk")


def context_source(text):
    text = header_slot(text)
    text = edit_exact(text, "        NULL                             //  HeaderPlugin\n", "")
    text = edit_exact(text, "    ptr = ctx ->chunks[mc];", """    if (mc == HeaderPlugin)
        return ctx->HeaderChunk != NULL ? ctx->HeaderChunk : globalContext.HeaderChunk;
    ptr = ctx ->chunks[mc];""")
    return edit_exact(text, """    for (i=Logger; i < MemoryClientMax; i++) {

        if (i == HeaderPlugin) continue;""", "    for (i=Logger; i < HeaderPlugin; i++) {")


def guard_copy(text):
    allocation = "    cmsMHC2Type* mhc2 = (cmsMHC2Type*)_cmsDupMem(self->ContextID, Ptr, sizeof(cmsMHC2Type));"
    return edit_exact(text, allocation, allocation + """
    if (mhc2 == NULL) return NULL;
    if (mhc2->CurveEntries > 0xffffffffU / sizeof(cmsFloat64Number)) {
        _cmsFree(self->ContextID, mhc2);
        return NULL;
    }""")


def patch(source):
    checked_file(source, "src/cmserr.c", "66b6890a98986fd5aa4ceb8614c230c8cfdcb4fa", header_slot)
    checked_file(source, "src/cmsplugin.c", "68f64c129627e52788b6dc8313ca1a7576cfc686", context_source)
    checked_file(source, "src/cmstypes.c", "49eac6975363da2a859d0df2df8d4967bc26fd16", guard_copy)


def measurements():
    # These are prefixes, not entire structs. Only the library allocates
    # modern contexts/profiles, which own additional private trailing fields.
    expr = ["offsetof(struct _cmsContext_struct, " + name + ")"
            for name in ("Next", "MemPool", "chunks", "DefaultMemoryManager")]
    expr += ["offsetof(_cmsICCPROFILE, " + name + ")" for name in
             "IOhandler ContextID Created CMM Version DeviceClass ColorSpace PCS RenderingIntent "
             "platform flags manufacturer model attributes creator ProfileID TagCount TagNames "
             "TagLinked TagSizes TagOffsets TagSaveAsRaw TagPtrs TagTypeHandlers IsWrite UsrMutex".split()]
    expr += ("UserPtr Logger AlarmCodesContext AdaptationStateContext MemPlugin InterpPlugin "
             "CurvesPlugin FormattersPlugin TagTypePlugin TagPlugin IntentPlugin MPEPlugin "
             "OptimizationPlugin TransformPlugin MutexPlugin ParallelizationPlugin").split()
    for chunk in ("MemPlugin LogError AlarmCodes AdaptationState InterpPlugin CurvesPlugin "
                  "FormattersPlugin TagTypePlugin TagPlugin IntentsPlugin OptimizationPlugin "
                  "TransformPlugin MutexPlugin ParallelizationPlugin").split():
        expr += [f"sizeof(_cms{chunk}ChunkType)", f"_Alignof(_cms{chunk}ChunkType)"]
    return expr
