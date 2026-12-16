"""Remove debug information only; prove every allocated ELF section unchanged."""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys

def digest(data):
    return hashlib.sha256(data).hexdigest()

def inspect(data):
    assert data[:4] == b"\x7fELF" and data[5:7] == b"\x01\x01"
    is64 = data[4] == 2
    assert is64 or data[4] == 1
    eh = struct.Struct("<HHIQQQIHHHHHH" if is64 else "<HHIIIIIHHHHHH")
    sh = struct.Struct("<IIQQQQIIQQ" if is64 else "<IIIIIIIIII")
    typ, machine, ver, entry, phoff, shoff, flags, ehsize, phsize, phnum, shsize, shnum, strings = eh.unpack_from(data,16)
    assert typ == 3 and shsize == sh.size and 0 < strings < shnum
    headers = [sh.unpack_from(data, shoff + i*shsize) for i in range(shnum)]
    st = headers[strings]
    names = data[st[4]:st[4]+st[5]]
    allocated = {}
    debug = []
    for row in headers:
        n, kind, fl, va, off, size, link, info, align, entsize = row
        name=names[n:names.index(b"\x00",n)].decode("ascii")
        if name.startswith((".debug_", ".zdebug_")): debug.append(name)
        if fl & 2:
            assert name and name not in allocated
            assert kind==8 or off+size<=len(data)
            allocated[name] = [kind,fl,va,off,size,align,None if kind==8 else digest(data[off:off+size])]
    return (typ,machine,ver,entry,phoff,flags,ehsize,phsize,phnum,data[phoff:phoff+phsize*phnum]), allocated, debug

def main(stage, tool, evidence):
    report={}
    for abi in ('arm64-v8a','armeabi-v7a','x86','x86_64'):
        path=stage/abi/'libtorrserver.so'
        new=path.with_suffix('.stripped.so')
        before=path.read_bytes()
        subprocess.run([str(tool), "--strip-debug", "-o", str(new), str(path)],check=True)
        after=new.read_bytes()
        h1,a1,d1=inspect(before)
        h2,a2,d2=inspect(after)
        assert h1==h2, (abi,"ELF program headers changed")
        assert a1==a2, (abi,"allocated sections changed")
        assert d1 and not d2 and len(after)<len(before),(abi,"debug strip did not reduce size")
        report[abi]={"original_sha256":digest(before),"stripped_sha256":digest(after),
                     "original_bytes":len(before),"stripped_bytes":len(after),
                     "saved_bytes":len(before)-len(after),"allocated_sections_matched":len(a1),
                     "removed_debug_sections":d1,"program_headers_unchanged":True}
        new.replace(path)
    (evidence/'DEBUG-STRIP-PROOF.json').write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main(*(pathlib.Path(x) for x in sys.argv[1:]))
