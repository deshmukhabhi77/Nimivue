#!/usr/bin/env python3
"""Guarded UTF-8, JNI exception propagation, and ownership fixes."""
import hashlib
import json
import pathlib
import subprocess

from nimivue_native_backports import checked_file, edit_exact


def context_fixes(text):
    text = edit_exact(text, '''  const auto sourceCode = env->GetStringUTFChars(source, 0);
  const auto fileName = env->GetStringUTFChars(file, 0);

  auto compiled = JS_Eval(jsContext, sourceCode, strlen(sourceCode), fileName, JS_EVAL_FLAG_COMPILE_ONLY);

  env->ReleaseStringUTFChars(file, fileName);
  env->ReleaseStringUTFChars(source, sourceCode);''', '''  const auto sourceCode = toCppString(env, source);
  if (env->ExceptionCheck()) return nullptr;
  const auto fileName = toCppString(env, file);
  if (env->ExceptionCheck()) return nullptr;
  auto compiled = JS_Eval(jsContext, sourceCode.data(), sourceCode.size(), fileName.c_str(), JS_EVAL_FLAG_COMPILE_ONLY);''')
    text = edit_exact(text, '''  std::string sourceCodeString = toCppString(env, source);

  const char* fileName = env->GetStringUTFChars(file, 0);

  JSValue evalValue = JS_Eval(jsContext, sourceCodeString.c_str(), sourceCodeString.length(), fileName, 0);

  env->ReleaseStringUTFChars(file, fileName);''', '''  std::string sourceCodeString = toCppString(env, source);
  if (env->ExceptionCheck()) return nullptr;
  std::string fileName = toCppString(env, file);
  if (env->ExceptionCheck()) return nullptr;
  JSValue evalValue = JS_Eval(jsContext, sourceCodeString.data(), sourceCodeString.size(), fileName.c_str(), 0);''')
    text = edit_exact(text, '''      std::string string = c->toCppString(env, static_cast<jstring>(v.l));
      auto jsString = JS_NewString(c->jsContext, string.c_str());''', '''      std::string string = c->toCppString(env, static_cast<jstring>(v.l));
      if (env->ExceptionCheck()) return c->throwJavaExceptionFromJs(env);
      auto jsString = JS_NewStringLen(c->jsContext, string.data(), string.size());''')
    text = edit_exact(text, '''  const jbyteArray utf8BytesObject = static_cast<jbyteArray>(env->CallObjectMethod(string, stringGetBytes, stringUtf8));
  size_t utf8Length = env->GetArrayLength(utf8BytesObject);
  jbyte* utf8Bytes = env->GetByteArrayElements(utf8BytesObject, NULL);
  std::string result = std::string(reinterpret_cast<char*>(utf8Bytes), utf8Length);''', '''  if (!string) {
    throwJavaException(env, "java/lang/NullPointerException", "QuickJS string must not be null");
    return {};
  }
  const jbyteArray utf8BytesObject = static_cast<jbyteArray>(env->CallObjectMethod(string, stringGetBytes, stringUtf8));
  if (env->ExceptionCheck() || !utf8BytesObject) return {};
  size_t utf8Length = env->GetArrayLength(utf8BytesObject);
  jbyte* utf8Bytes = env->GetByteArrayElements(utf8BytesObject, NULL);
  if (!utf8Bytes) { env->DeleteLocalRef(utf8BytesObject); return {}; }
  std::string result = std::string(reinterpret_cast<char*>(utf8Bytes), utf8Length);''')
    text = edit_exact(text, '''  const char* string = JS_ToCString(jsContext, value);
  size_t utf8Length = strlen(string);
  jbyteArray utf8BytesObject = env->NewByteArray(utf8Length);
  jbyte* utf8Bytes = env->GetByteArrayElements(utf8BytesObject, NULL);
  std::copy(string, string + utf8Length, utf8Bytes);
  env->ReleaseByteArrayElements(utf8BytesObject, utf8Bytes, JNI_COMMIT);
  JS_FreeCString(jsContext, string);''', '''  size_t utf8Length = 0;
  const char* string = JS_ToCStringLen(jsContext, &utf8Length, value);
  if (!string) {
    throwJavaException(env, "java/lang/OutOfMemoryError", "QuickJS string conversion failed");
    return nullptr;
  }
  if (utf8Length > static_cast<size_t>(INT32_MAX)) {
    JS_FreeCString(jsContext, string);
    throwJavaException(env, "java/lang/OutOfMemoryError", "QuickJS string exceeds Java array limit");
    return nullptr;
  }
  jbyteArray utf8BytesObject = env->NewByteArray(static_cast<jsize>(utf8Length));
  if (!utf8BytesObject) { JS_FreeCString(jsContext, string); return nullptr; }
  env->SetByteArrayRegion(utf8BytesObject, 0, static_cast<jsize>(utf8Length),
                          reinterpret_cast<const jbyte*>(string));
  JS_FreeCString(jsContext, string);
  if (env->ExceptionCheck()) { env->DeleteLocalRef(utf8BytesObject); return nullptr; }''')
    return text


# The exception patch applies after the existing NDK <functional> and UTF-8
# repairs. Guard that exact reviewed intermediate, including its headers.
JNI_PATCH = pathlib.Path(__file__).resolve().parent / "patches/quickjs-jni-exceptions.patch"
JNI_PATCH_SHA256 = 'cb1eb5afb2d11144cedc7935569da1ca1a491579a888b2fd30df0877697ac375'
JNI_SOURCE_BLOBS = {
    "Context.cpp": "915154e582fb2d67c51f5e729a1f60b6f44954dc",
    "Context.h": "5d1d934bd43c0c6f58344d8b9acd51d6ce9f8f15",
    "JavaMethodProxy.cpp": "cbc30f24f0e731fefda6d11840b1ab39797a56e1",
    "JavaObjectProxy.cpp": "66088a191933e63f6df52417e89767e47ff67d12",
    "JsMethodProxy.cpp": "2b0fb42fde1345355a7b00e9fcedae7c1fe2e3c6",
    "JsObjectProxy.cpp": "6382f06a7d2c57e354a1c85e50ffa91ae2a9ab08",
    "ExceptionThrowers.cpp": "68a34c257aa52a593d6b89e65d913f2bca7034f7",
    "quickjs-jni.cpp": "dbf51b5205559c518a077b115d838fc27abc72c1"
}


def apply_jni_exception_patch(source):
    if hashlib.sha256(JNI_PATCH.read_bytes()).hexdigest() != JNI_PATCH_SHA256:
        raise ValueError("QuickJS JNI exception patch changed without review")
    for name, expected in JNI_SOURCE_BLOBS.items():
        data = (source / "quickjs/common/native" / name).read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if blob != expected:
            raise ValueError("Unexpected intermediate QuickJS wrapper source: " + name)
    subprocess.run(["git", "-C", str(source), "apply", "--check", "--whitespace=error-all", str(JNI_PATCH)],
                   check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(source), "apply", "--whitespace=error-all", str(JNI_PATCH)],
                   check=True, capture_output=True, text=True)


def prepare(source, evidence):
    source, evidence = pathlib.Path(source), pathlib.Path(evidence)
    checked_file(source, "quickjs/common/native/Context.cpp",
                 "8c640f592e1969b1e3d5c78b61fad39306f61d24", context_fixes)
    checked_file(source, "quickjs/common/native/JavaObjectProxy.cpp",
                 "6450e20e5c5377f20eee87a5af568f8d0670b7b3",
                 lambda text: edit_exact(edit_exact(text, '#include "JavaObjectProxy.h"',
                                                    '#include "JavaObjectProxy.h"\n#include <cstdlib>'),
                                         "    delete [] f.name;", "    std::free(const_cast<char*>(f.name));"))
    apply_jni_exception_patch(source)
    wrapper_files = [source / "quickjs/common/native" / name for name in JNI_SOURCE_BLOBS]
    result = subprocess.run(["git", "-C", str(source), "diff", "--binary", "--",
                             *(str(path.relative_to(source)) for path in wrapper_files)],
                            check=True, capture_output=True, text=True)
    (evidence / "QUICKJS-WRAPPER-COMPATIBILITY.patch").write_text(result.stdout)
    provenance = {"wrapper_commit": "a738129cc4aa99206c00ae49e9c5b15cb58ad880",
                  "application_order": ["NDK functional include", "UTF-8 and allocation pairing", "JNI exceptions and ownership"],
                  "jni_patch_sha256": JNI_PATCH_SHA256,
                  "intermediate_git_blobs": JNI_SOURCE_BLOBS,
                  "patched_file_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in wrapper_files}}
    (evidence / "QUICKJS-JNI-WRAPPER-SOURCES.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
