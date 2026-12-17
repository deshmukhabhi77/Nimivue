"""Prepare only benign hash-pinned fixtures and the pinned original QuickJS Java wrapper."""
import hashlib
import json
import pathlib
import sys
import tarfile
import zipfile

IMAGE_JAVA = "package tachiyomi.decoder;\n\nimport android.graphics.Bitmap;\nimport java.io.File;\nimport java.io.FileInputStream;\nimport java.io.InputStream;\nimport java.security.MessageDigest;\n\n/** Test-only JNI bridge matching the pinned decoder's constructor and method descriptors. */\npublic final class ImageDecoder implements AutoCloseable {\n    private long decoderPtr;\n    private final int width, height;\n    public ImageDecoder(long ptr, int width, int height) {\n        this.decoderPtr=ptr; this.width=width; this.height=height;\n    }\n    private static native ImageDecoder nativeNewInstance(InputStream input, boolean crop, byte[] profile);\n    private native Bitmap nativeDecode(long ptr,int sample,int x,int y,int width,int height);\n    private native void nativeRecycle(long ptr);\n    public static Bitmap createBitmap(int width,int height) {\n        return Bitmap.createBitmap(width,height,Bitmap.Config.ARGB_8888);\n    }\n    @Override public void close() {\n        if(decoderPtr!=0){ nativeRecycle(decoderPtr); decoderPtr=0; }\n    }\n    private static void check(boolean value,String msg) {\n        if(!value) throw new AssertionError(msg);\n    }\n    private static void color(Bitmap bitmap,int x,int y,boolean red) {\n        int p=bitmap.getPixel(x,y);\n        int a=(p>>>24)&255,r=(p>>>16)&255,g=(p>>>8)&255,b=p&255;\n        int dominant=red?r:b, opposite=red?b:r;\n        check(dominant>=150 && opposite<=105 && g<=115 && dominant>opposite+65 && a>=240,\n              \"unexpected fixture color\");\n    }\n    private static String digest(Bitmap bitmap) throws Exception {\n        int w=bitmap.getWidth(),h=bitmap.getHeight();\n        int[] pixels=new int[w*h];\n        bitmap.getPixels(pixels,0,w,0,0,w,h);\n        MessageDigest md=MessageDigest.getInstance(\"SHA-256\");\n        for(int px:pixels){\n            md.update((byte)(px>>>24)); md.update((byte)(px>>>16));\n            md.update((byte)(px>>>8)); md.update((byte)px);\n        }\n        StringBuilder hex=new StringBuilder();\n        for(byte b:md.digest()) hex.append(String.format(java.util.Locale.ROOT,\"%02x\",b&255));\n        return hex.toString();\n    }\n    private static void test(File file,String format,String scenario) throws Exception {\n        System.out.println(\"STAGE image open \"+format+\" \"+scenario); System.out.flush();\n        ImageDecoder d;\n        try(InputStream in=new FileInputStream(file)){\n            d=nativeNewInstance(in,false,null);\n        }\n        check(d!=null,\"decoder did not open \"+format);\n        System.out.println(\"STAGE image opened \"+format+\" \"+scenario); System.out.flush();\n        try(ImageDecoder decoder=d) {\n            check(decoder.decoderPtr!=0 && decoder.width==65 && decoder.height==49,\n                  \"incorrect decoder dimensions \"+format);\n            int sample=1,x=0,y=0,w=65,h=49;\n            if(\"region\".equals(scenario)){x=12;y=12;w=16;h=16;}\n            if(\"sample\".equals(scenario)){sample=2;x=42;y=12;w=16;h=16;}\n            System.out.println(\"STAGE image decode \"+format+\" \"+scenario); System.out.flush();\n            Bitmap bitmap=decoder.nativeDecode(decoder.decoderPtr,sample,x,y,w,h);\n            check(bitmap!=null,\"decode returned null \"+format+\" \"+scenario);\n            System.out.println(\"STAGE image decoded \"+format+\" \"+scenario); System.out.flush();\n            try {\n                check(bitmap.getWidth()==w/sample && bitmap.getHeight()==h/sample,\n                      \"incorrect bitmap dimensions \"+format+\" \"+scenario);\n                if(\"full\".equals(scenario)){\n                    color(bitmap,16,20,true); color(bitmap,48,20,false);\n                } else if(\"region\".equals(scenario)){\n                    color(bitmap,8,8,true);\n                } else {\n                    color(bitmap,4,4,false);\n                }\n                System.out.println(\"IMAGE \"+format+\" \"+scenario+\" \"+bitmap.getWidth()+\"x\"+bitmap.getHeight()+\" \"+digest(bitmap));\n            } finally {bitmap.recycle();}\n        }\n    }\n    public static void main(String[] args) throws Exception {\n        check(args.length==4,\"expected library, fixture folder, one format, one scenario\");\n        String format=args[2],scenario=args[3];\n        check(java.util.Arrays.asList(\"jpeg\",\"png\",\"webp\",\"heic\",\"avif\",\"jxl\").contains(format),\"unknown format\");\n        check(java.util.Arrays.asList(\"full\",\"region\",\"sample\").contains(scenario),\"unknown scenario\");\n        System.load(args[0]);\n        File file=new File(args[1],\"image.\"+format);\n        check(file.isFile() && file.length()>0 && file.length()<=1024*1024,\"fixture absent \"+format);\n        test(file,format,scenario);\n        System.out.println(\"PASS: image \"+format+\" \"+scenario+\" decoded and recycled\");\n        System.out.flush();\n    }\n}\nfinal class ImageType {\n    ImageType(int format,boolean animated) {}\n}\n"
QUICKJS_JAVA = "package app.cash.quickjs;\n\nimport java.io.File;\nimport java.nio.file.Files;\n\npublic final class NimivueQuickJsSmoke {\n    public interface Bridge {\n        String echo(String value);\n        double sum(double a,double b);\n    }\n    public interface Calc {\n        double twice(double value);\n    }\n    private static void check(boolean yes,String message) {\n        if(!yes) throw new AssertionError(message);\n    }\n    private static void number(Object result,double expected) {\n        check(result instanceof Number && ((Number)result).doubleValue()==expected,\"numeric result\");\n    }\n    private static final String SOURCE = \"({a:6,b:7}).a * ({a:6,b:7}).b\";\n    public static void main(String[] args) throws Exception {\n        check(args.length==3,\"expected library path, fixture path, create/read\");\n        System.setProperty(\"nimivue.quickjs.path\",args[0]);\n        check(\"create\".equals(args[2])||\"read\".equals(args[2]),\"invalid test mode\");\n        File bytecode=new File(args[1],\"quickjs-fixture.bin\");\n        try(QuickJs js=QuickJs.create()) {\n            number(js.evaluate(\"6 * 7\"),42);\n            check(Boolean.TRUE.equals(js.evaluate(\"Array.isArray([1,2,3])\")),\"boolean result\");\n            check(\"fixture:6\".equals(js.evaluate(\"'fixture:' + [1,2,3].reduce((a,b)=>a+b,0)\")),\"arithmetic and string\");\n            check(\"hello \\u263a\".equals(js.evaluate(\"'hello \\\\u263a'\")),\"Unicode round-trip\");\n            check(\"{\\\"sum\\\":42}\".equals(js.evaluate(\"JSON.stringify({sum:6*7})\")),\"JSON result\");\n            js.set(\"bridge\",Bridge.class,new Bridge(){\n                @Override public String echo(String s){return s+\":java\";}\n                @Override public double sum(double a,double b){return a+b;}\n            });\n            check(\"fixture:java\".equals(js.evaluate(\"bridge.echo('fixture')\")),\"JS to Java string\");\n            number(js.evaluate(\"bridge.sum(17,25)\"),42);\n            js.evaluate(\"var calc={twice:function(v){return v*2;}}\");\n            check(js.get(\"calc\",Calc.class).twice(21)==42,\"Java to JS proxy\");\n            boolean caught=false;\n            try { js.evaluate(\"throw new Error('fixture-error')\",\"fixture.js\"); }\n            catch(QuickJsException ex) { caught=ex.getMessage()!=null && ex.getMessage().contains(\"fixture-error\"); }\n            check(caught,\"expected normal JS exception\");\n            if(\"create\".equals(args[2])){\n                byte[] bytes=js.compile(SOURCE,\"fixture.js\");\n                check(bytes.length>0 && bytes.length<65536,\"fixture bytecode size\");\n                Files.write(bytecode.toPath(),bytes);\n                number(js.execute(bytes),42);\n            } else {\n                check(bytecode.isFile()&&bytecode.length()>0&&bytecode.length()<65536,\"cross fixture missing\");\n                number(js.execute(Files.readAllBytes(bytecode.toPath())),42);\n            }\n        }\n        try(QuickJs js=QuickJs.create()) {number(js.evaluate(\"14*3\"),42);}\n        System.out.println(\"PASS: QuickJS evaluation, JSON, Unicode, Java bridge, normal exception, bytecode and context lifecycle\");\n    }\n}\n"
FIXTURE_SHA = "5c72a2e5eff8d36056574f857fc8e25d01ddb1d3ab8e28f431bf590ef007285a"
MANIFEST_SHA = "841f35e7a7f0d512a757e99c6b824d1de45351c9dde41e73332c69c84ce23479"
FORMATS = {"jpeg","png","webp","heic","avif","jxl"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def put(root, name, content):
    p=root/name
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(content)

def prepare(archive, fixture_zip, java, fixtures, evidence):
    fixtures.mkdir(parents=True,exist_ok=True)
    evidence.mkdir(parents=True,exist_ok=True)
    assert sha(fixture_zip.read_bytes())==FIXTURE_SHA
    with zipfile.ZipFile(fixture_zip) as z:
        assert len(z.namelist())==len(set(z.namelist()))
        raw=z.read("IMAGE-HOST-FIXTURES.json")
        assert sha(raw)==MANIFEST_SHA
        manifest=json.loads(raw)
        assert manifest["dimensions"]==[65,49] and set(manifest["files"])==FORMATS
        for kind in sorted(FORMATS):
            name="image."+kind
            entry=manifest["files"][kind]
            assert 0<z.getinfo(name).file_size==entry["bytes"]<=1024*1024
            data=z.read(name)
            assert sha(data)==entry["sha256"]
            (fixtures/name).write_bytes(data)
        (evidence/"IMAGE-HOST-FIXTURES.json").write_bytes(raw)
    put(java,"tachiyomi/decoder/ImageDecoder.java",IMAGE_JAVA)
    put(java,"app/cash/quickjs/NimivueQuickJsSmoke.java",QUICKJS_JAVA)
    prefix="app/cash/quickjs/"
    hashes={}
    with tarfile.open(archive,"r:gz") as t:
        for name,path in {
            "QuickJs.java":"quickjs/common/java/"+prefix+"QuickJs.java",
            "QuickJsException.java":"quickjs/common/java/"+prefix+"QuickJsException.java",
            "QuickJsNativeLoader.java":"quickjs/android/src/main/java/"+prefix+"QuickJsNativeLoader.java"
        }.items():
            member=t.getmember(path)
            assert member.isfile() and 0<member.size<100000
            data=t.extractfile(member).read()
            hashes[path]=sha(data)
            source=data.decode()
            if name=="QuickJsNativeLoader.java":
                old='System.loadLibrary("quickjs");'
                assert source.count(old)==1
                source=source.replace(old,'System.load(System.getProperty("nimivue.quickjs.path"));')
            put(java,prefix+name,source)
    for annotation in ("NonNull","Nullable","Keep"):
        put(java,"androidx/annotation/"+annotation+".java","package androidx.annotation; public @interface "+annotation+" {}\n")
    (evidence/"QUICKJS-JAVA-FIXTURE-SOURCES.json").write_text(json.dumps(hashes,indent=2)+"\n")
    (evidence/"RUNTIME-SCOPE.txt").write_text("Original QuickJS Java wrapper and exception source from pinned 0.9.2 archive; test-only explicit native loader and compile-only annotation stubs. Image bridge follows pinned JNI constructor and method descriptors; each format and scenario gets a fresh test process with stage markers. Six hash-pinned ordinary images, fixed scripts and locally generated bytecode only; no user data or network.\n")
    print("PASS: six pinned benign image fixtures and exact historical QuickJS Java wrapper recovered")

if __name__=="__main__":
    prepare(*(pathlib.Path(arg) for arg in sys.argv[1:]))
