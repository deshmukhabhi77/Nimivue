#!/usr/bin/env python3
"""Compile and execute the real JNI wrapper against the original Java API.

This host check complements, and never replaces, Android ABI/device gates.
It uses classes.jar extracted from the hash-verified original AAR.
"""
import concurrent.futures
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import zipfile


JAVA_TEST = r'''
import app.cash.quickjs.QuickJs;
import app.cash.quickjs.QuickJsException;
import java.util.Objects;

public final class NimivueQuickJsContract {
  private static int checked = 0;
  public interface Adder { int add(int a, int b); }
  public interface Echo { String echo(String value); }
  private static void equal(Object expected, Object actual) {
    if (!Objects.equals(expected, actual)) {
      throw new AssertionError("Expected " + expected + "; received " + actual);
    }
    checked++;
  }
  private static void rejects(Runnable action) {
    try { action.run(); } catch (QuickJsException expected) { checked++; return; }
    throw new AssertionError("Invalid script unexpectedly accepted");
  }
  public static void main(String[] args) {
    byte[] compiled;
    try (QuickJs js = QuickJs.create()) {
      equal(42, js.evaluate("JSON.parse('{\"n\":40}').n + 2"));
      equal(null, js.evaluate("null"));
      equal(null, js.evaluate("undefined"));
      equal(true, js.evaluate("true"));
      equal(false, js.evaluate("false"));
      equal(1.25, js.evaluate("5 / 4"));
      equal("नमस्कार", js.evaluate("'नमस्कार'"));
      equal("日本語😀", js.evaluate("'日本語😀'"));
      equal("a\u0000b", js.evaluate("'a\\u0000b'"));
      equal("ABC", js.evaluate("'abc'.toUpperCase()"));
      equal(6, js.evaluate("[1,2,3].reduce((a,b) => a+b, 0)"));
      equal("7", js.evaluate("'abc7'.match(/\\d+/)[0]"));
      equal(255, js.evaluate("new Uint8Array([255])[0]"));
      equal(1, js.evaluate("new Map([['a',1]]).get('a')"));
      equal(2, js.evaluate("new Set([1,1,2]).size"));
      equal("😀", js.evaluate("String.fromCodePoint(0x1f600)"));
      equal("42", js.evaluate("String(40n + 2n)"));
      rejects(() -> js.evaluate("this is not valid JavaScript #"));
      rejects(() -> js.evaluate("throw new Error('expected failure')"));
      rejects(() -> js.compile("@#%(*W#(UF(E", "invalid.js"));
      js.set("nativeAdder", Adder.class, (a, b) -> a + b);
      equal(42, js.evaluate("nativeAdder.add(19,23)"));
      js.set("nativeEcho", Echo.class, value -> value);
      equal("日本語😀", js.evaluate("nativeEcho.echo('日本語😀')"));
      equal("a\u0000b", js.evaluate("nativeEcho.echo('a\\u0000b')"));
      js.evaluate("var scriptAdder = { add: function(a,b) { return a+b; } };");
      equal(42, js.get("scriptAdder", Adder.class).add(20,22));
      compiled = js.compile("'hello, world!'.toUpperCase()", "compiled.js");
      equal(true, compiled.length > 0);
      equal("HELLO, WORLD!", js.execute(compiled));
      equal("日本語😀", js.execute(js.compile("'日本語😀'", "unicode.js")));
      try {
        js.evaluate("function broken() {\nmissingFunction();\n}\nbroken();", "trace.js");
        throw new AssertionError("Expected JS exception");
      } catch (QuickJsException e) {
        equal(true, e.getMessage().contains("missingFunction"));
        equal("JavaScript", e.getStackTrace()[0].getClassName());
        // The original 0.9.2 Java parser stores location text in fileName.
        equal(true, e.getStackTrace()[0].getFileName().startsWith("trace.js:2"));
      }
    }
    try (QuickJs second = QuickJs.create()) {
      equal("HELLO, WORLD!", second.execute(compiled));
      equal(42, second.evaluate("21 * 2"));
    }
    for (int i=0; i<20; i++) {
      try (QuickJs js = QuickJs.create()) { equal(i, js.evaluate(String.valueOf(i))); }
    }
    System.out.println("QUICKJS_JNI_CONTRACT_CHECKS=" + checked);
  }
}
'''


def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, timeout=300, **kwargs)


def host_contract(source, original_aar, work, evidence):
    source, original_aar, work, evidence = map(pathlib.Path, (source, original_aar, work, evidence))
    expected = "b20a0addc8dd091b22f16c730000204030734231678d2b88538be0ac579510e2"
    if hashlib.sha256(original_aar.read_bytes()).hexdigest() != expected:
        raise ValueError("QuickJS JNI preflight requires the exact original AAR")
    root = work / "host-jni"
    root.mkdir()
    with zipfile.ZipFile(original_aar) as aar:
        (root / "classes.jar").write_bytes(aar.read("classes.jar"))
    javac = pathlib.Path(shutil.which("javac") or "/nonexistent").resolve()
    includes = javac.parent.parent / "include"
    if not (includes / "jni.h").is_file():
        raise ValueError("A host JDK with JNI headers is required for the real wrapper preflight")
    native = source / "quickjs/common/native"
    cpp = ("Context.cpp", "ExceptionThrowers.cpp", "JavaMethodProxy.cpp", "JavaObjectProxy.cpp",
           "JsMethodProxy.cpp", "JsObjectProxy.cpp", "quickjs-jni.cpp")
    c = ("quickjs.c", "dtoa.c", "libregexp.c", "libunicode.c", "cutils.c")
    files = [native / f for f in cpp] + [native / "quickjs" / f for f in c]
    objects = [root / (f.name + ".o") for f in files]
    def compile_one(pair):
        f, obj = pair
        is_cpp = f.suffix == ".cpp"
        run("c++" if is_cpp else "cc", "-std=c++11" if is_cpp else "-std=gnu11",
            "-fPIC", "-fvisibility=hidden", "-fwrapv", "-O1", "-D_GNU_SOURCE",
            '-DCONFIG_VERSION="2026-06-04"', "-I" + str(includes), "-I" + str(includes / "linux"),
            "-I" + str(native), "-c", f, "-o", obj)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(compile_one, zip(files, objects)))
    run("c++", "-shared", "-Wl,--no-undefined", *objects, "-lm", "-pthread", "-ldl",
        "-o", root / "libquickjs.so")
    test = root / "NimivueQuickJsContract.java"
    test.write_text(JAVA_TEST)
    exceptions = root / "NimivueQuickJsExceptions.java"
    fixture = pathlib.Path(__file__).resolve().parent / "fixtures/quickjs_jni/NimivueQuickJsExceptions.java"
    exceptions.write_bytes(fixture.read_bytes())
    run(javac, "-encoding", "UTF-8", "-cp", root / "classes.jar", "-d", root, test, exceptions)
    result = subprocess.run([str(javac.parent / "java"), "-Xcheck:jni", "-Djava.library.path=" + str(root),
                             "-cp", os.pathsep.join((str(root), str(root / "classes.jar"))),
                             "NimivueQuickJsExceptions"], capture_output=True, text=True, timeout=60)
    (evidence / "QUICKJS-HOST-JNI.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError("Original QuickJS Java/JNI contract failed: " + result.stderr[-3000:])
    marker = [x for x in result.stdout.splitlines() if x.startswith("QUICKJS_JNI_CONTRACT_CHECKS=")]
    if len(marker) != 1 or int(marker[0].split("=")[1]) < 50:
        raise ValueError("QuickJS JNI contract did not complete all behavioral assertions")
    exception_marker = [x for x in result.stdout.splitlines() if x.startswith("QUICKJS_JNI_EXCEPTION_CHECKS=")]
    if len(exception_marker) != 1 or int(exception_marker[0].split("=")[1]) < 65:
        raise ValueError("QuickJS JNI exception/lifetime assertions did not complete")
    warnings = sum(x.startswith("WARNING") for x in (result.stdout + result.stderr).splitlines())
    report = {"behavioral_assertions_passed": True, "behavior_checks": int(marker[0].split("=")[1]),
              "exception_lifetime_checks": int(exception_marker[0].split("=")[1]),
              "check_jni_warning_count": warnings, "jni_diagnostics_clean": warnings == 0,
              "original_aar_sha256": expected,
              "original_java_classes_sha256": hashlib.sha256((root / "classes.jar").read_bytes()).hexdigest(),
              "native_source_sha256": {str(f.relative_to(native)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
              "native_header_sha256": {str(f.relative_to(native)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(native.rglob("*.h"))},
              "java_contract_sha256": hashlib.sha256(test.read_bytes()).hexdigest(),
              "exception_contract_sha256": hashlib.sha256(exceptions.read_bytes()).hexdigest(),
              "scope": "Original Java API with actual JNI and updated engine on Linux/JDK; Android ABI, legacy bytecode and device checks remain separate"}
    (evidence / "QUICKJS-HOST-JNI.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if warnings:
        raise ValueError("QuickJS JNI diagnostics reported " + str(warnings) + " warning(s)")
    print(marker[0], exception_marker[0], flush=True)
    return report
