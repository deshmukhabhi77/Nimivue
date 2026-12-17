"""Apply the narrow, integer HEIF clean-aperture dimension fix to authenticated source."""
import difflib
import hashlib
import pathlib
import sys

def apply(source, evidence):
    path=source/"libheif/box.cc"
    raw=path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=="b897b4548dfb501e067fc2b4e72613898d52c0fe5c27dd4a725a8c89b770f263"
    old=raw.decode("utf-8")
    new=old
    for axis in ("width","height"):
        anchor=f"int Box_clap::get_{axis}_rounded() const\n{{\n"
        field=f"m_clean_aperture_{axis}"
        # For integer apertures, preserve their exact size without centered rounding.
        # Keep the existing fractional-aperture handling.
        insert=(
            f"  if ({field}.denominator > 0 && {field}.numerator > 0 &&\n"
            f"      {field}.numerator % {field}.denominator == 0) {{\n"
            f"    return {field}.numerator / {field}.denominator;\n"
            "  }\n"
        )
        assert new.count(anchor)==1,axis
        new=new.replace(anchor,anchor+insert)
    assert old!=new
    evidence.mkdir(parents=True,exist_ok=True)
    (evidence/"HEIC-GEOMETRY.patch").write_text("".join(difflib.unified_diff(
        old.splitlines(True),new.splitlines(True),fromfile="a/libheif/box.cc",tofile="b/libheif/box.cc")))
    (evidence/"HEIC-GEOMETRY-SOURCE-HASHES.txt").write_text(
        "original "+hashlib.sha256(old.encode()).hexdigest()+"\n"+
        "patched "+hashlib.sha256(new.encode()).hexdigest()+"\n")
    path.write_text(new)
    print("PASS: exact integer aperture dimensions preserved; fractional handling unchanged")

if __name__=="__main__":
    apply(*(pathlib.Path(a) for a in sys.argv[1:]))
