#!/usr/bin/env python3
"""Guarded fixes for the original QuickJS JNI wrapper's UTF-8 handling."""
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


def prepare(source, evidence):
    source, evidence = pathlib.Path(source), pathlib.Path(evidence)
    checked_file(source, "quickjs/common/native/Context.cpp",
                 "8c640f592e1969b1e3d5c78b61fad39306f61d24", context_fixes)
    checked_file(source, "quickjs/common/native/JavaObjectProxy.cpp",
                 "6450e20e5c5377f20eee87a5af568f8d0670b7b3",
                 lambda text: edit_exact(edit_exact(text, '#include "JavaObjectProxy.h"',
                                                    '#include "JavaObjectProxy.h"\n#include <cstdlib>'),
                                         "    delete [] f.name;", "    std::free(const_cast<char*>(f.name));"))
    result = subprocess.run(["git", "-C", str(source), "diff", "--binary", "--",
                             "quickjs/common/native/Context.cpp", "quickjs/common/native/JavaObjectProxy.cpp"],
                            check=True, capture_output=True, text=True)
    (evidence / "QUICKJS-WRAPPER-COMPATIBILITY.patch").write_text(result.stdout)
