"""Strip only non-runtime debug information from the verified 17.8.4 image candidates."""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys

EXPECTED={
    "arm64-v8a":"8a2ddae0f3d17ab9aa3411dbd26e809b17daec51cd9a8046067e4be2a32c3637",
    "armeabi-v7a":"662ef321ffcb0ca38dbdfb09b9562fd86dcab7743eab980179cc4ea3aededf41",
    "x86":"36be6885eb284c90581390df98dcb32662cd2b116fc4bc2f611ba419bb388ac6",
    "x86_64":"b1dd3f22d3a3128fdb2b3a9acfd42665e3b83b9237f0e099ddd212955dabfca9",
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def details(data):
    """Read ordinary little-endian ELF section and program records for these pinned files."""
    assert data[:4]==b"\x7fELF" and data[5]==1 and data[4] in (1,2)
    bits=data[4]
    fmt="<HHIIIIIHHHHHH" if bits==1 else "<HHIQQQIHHHHHH"
    h=struct.unpack_from(fmt,data,16)
    typ,machine,version,entry,phoff,shoff,flags,ehsize,phentsize,phnum,shentsize,shnum,shstrndx=h
    assert typ==3 and version==1 and 0<phnum<100 and 0<shnum<1000 and 0<shstrndx<shnum
    assert phoff+phentsize*phnum<=len(data)
    assert shoff+shentsize*shnum<=len(data)
    section_fmt="<IIIIIIIIII" if bits==1 else "<IIQQQQIIQQ"
    assert struct.calcsize(section_fmt)==shentsize
    sections=[struct.unpack_from(section_fmt,data,shoff+i*shentsize) for i in range(shnum)]
    name_table=sections[shstrndx]
    offset,size=name_table[4:6]
    assert offset+size<=len(data)
    strings=data[offset:offset+size]
    names=[]
    for section in sections:
        idx=section[0]
        assert idx<len(strings)
        end=strings.index(b"\0",idx)
        names.append(strings[idx:end].decode("ascii"))
    allocated={}
    debug=[]
    for n,section in zip(names,sections):
        _,kind,sflags,addr,off,size,link,info,align,entsize=section
        if kind!=8:
            assert off+size<=len(data)
        if n.startswith((".debug_",".zdebug_")):
            assert not(sflags&2)
            debug.append(n)
        if sflags&2:
            # GNU and LLVM tools may normalize array entry-size metadata; the
            # pointer-array bytes, addresses and size must still be identical.
            if kind in (14,15,16):
                word=4 if bits==1 else 8
                assert entsize in (0,word)
                entsize=word
            if n==".gnu.hash":
                assert entsize in (0,4)
                entsize=4
            assert n not in allocated and 0<=link<len(names)
            allocated[n]={"type":kind,"flags":sflags,"address":addr,
                          "offset":off,"size":size,"alignment":align,
                          "entry_size":entsize,"link":names[link],"info":info,
                          "sha256":None if kind==8 else sha(data[off:off+size])}
    assert allocated and ".dynsym" in allocated and ".text" in allocated
    ph=data[phoff:phoff+phentsize*phnum]
    return {"identity":(bits,typ,machine,version,entry,flags),
            "program_headers_sha256":sha(ph),"allocated":allocated,"debug_sections":debug}

def compare(original,optimized):
    a,b=details(original),details(optimized)
    assert a["identity"]==b["identity"]
    assert a["program_headers_sha256"]==b["program_headers_sha256"]
    assert a["allocated"]==b["allocated"],"Allocated ELF data or layout changed; stop"
    assert a["debug_sections"] and not b["debug_sections"],"Unexpected debug section state"
    assert 0<len(optimized)<len(original)
    return {"before_bytes":len(original),"after_bytes":len(optimized),
            "saved_bytes":len(original)-len(optimized),"before_sha256":sha(original),
            "after_sha256":sha(optimized),"program_headers_identical":True,
            "allocated_section_count":len(a["allocated"]),"allocated_sections_identical":True,
            "debug_sections_removed":a["debug_sections"]}

def run(source,dest,tool,evidence):
    evidence.mkdir(parents=True,exist_ok=True)
    report={}
    for abi,expected in EXPECTED.items():
        old=source/abi/"libimagedecoder.so"
        original=old.read_bytes()
        assert sha(original)==expected,abi
        output=dest/abi/old.name
        output.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run([str(tool),"--strip-debug","-o",str(output),str(old)],check=True)
        report[abi]=compare(original,output.read_bytes())
        print(f"{abi}: {report[abi]['before_bytes']} -> {report[abi]['after_bytes']} bytes; allocated data and program headers identical")
    assert set(report)==set(EXPECTED)
    (evidence/"IMAGE-DEBUG-STRIP-REPORT.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print("PASS: four verified HEIC-fixed image libraries optimized without changing allocated ELF contents or program headers.")

if __name__=="__main__":
    run(*(pathlib.Path(arg) for arg in sys.argv[1:]))
