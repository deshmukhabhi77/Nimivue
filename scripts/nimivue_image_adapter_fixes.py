#!/usr/bin/env python3
"""Pinned adapter correctness repairs for the isolated 12.2 image trial.

Keep every codec, original Java/JNI surface, upstream revision and strict
production gate. Helpers handle ordinary padded image rows and checked
region geometry; tests use synthetic pixel arrays, not exploit samples.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from nimivue_native_backports import checked_file, edit_exact

UPSTREAM = "41c059e5405c1d982c937767707270ee96c32614"
BLOBS = {
    "decoder_heif.cpp": "e3f6028aa3efb8829f0c291c38682c8afe3b139b",
    "decoder_webp.cpp": "a47108aa290b72021538b7ac358f101a8d4173c6",
    "decoder_jxl.cpp": "169424aebe0e94a3e16b4dd0c45dc22b19ab9f7d",
    "decoder_jxl.h": "3d954858ac30bc1e0ea9535f2709e3e291e4af37",
    "java_wrapper.cpp": "e096c508d4e92fd1863662348e694978a78fa84f",
}

HEADER = r'''#ifndef NIMIVUE_IMAGE_ROWS_H
#define NIMIVUE_IMAGE_ROWS_H
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

namespace nimivue_rows {
inline size_t mul(size_t a, size_t b) {
  if (b && a > std::numeric_limits<size_t>::max() / b)
    throw std::runtime_error("Image row size is too large");
  return a * b;
}
inline size_t bytes(uint32_t width, uint32_t height, size_t channels) {
  if (!width || !height || !channels)
    throw std::runtime_error("Empty image geometry");
  return mul(mul(width, height), channels);
}
inline void plane(const uint8_t* data, uint32_t width, uint32_t height,
                  int stride, size_t channels) {
  if (!data || stride <= 0 || !width || !height || !channels ||
      static_cast<size_t>(stride) < mul(width, channels))
    throw std::runtime_error("Invalid decoded image plane");
  mul(static_cast<size_t>(stride), height);
}
inline std::vector<uint8_t> luma(const uint8_t* data, uint32_t width,
                                 uint32_t height, int stride, int storage,
                                 int range) {
  if ((storage != 8 && storage != 16) || range < 1 || range > storage)
    throw std::runtime_error("Unsupported decoded luma bit depth");
  const size_t pixel_bytes = static_cast<size_t>(storage / 8);
  plane(data, width, height, stride, pixel_bytes);
  std::vector<uint8_t> result(bytes(width, height, 1));
  const uint32_t max_value = (uint32_t{1} << range) - 1;
  for (uint32_t y = 0; y < height; ++y) {
    const auto* row = data + static_cast<size_t>(stride) * y;
    auto* out = result.data() + static_cast<size_t>(width) * y;
    if (storage == 8 && range == 8) {
      std::memcpy(out, row, width);
    } else {
      for (uint32_t x = 0; x < width; ++x) {
        uint16_t value = row[x];
        if (storage == 16)
          std::memcpy(&value, row + static_cast<size_t>(x) * 2, 2);
        uint32_t clamped = value > max_value ? max_value : value;
        out[x] = static_cast<uint8_t>((clamped * 255u + max_value / 2) / max_value);
      }
    }
  }
  return result;
}
inline size_t rgba_offset(uint32_t image_width, uint32_t image_height,
                          uint32_t x, uint32_t y, uint32_t width,
                          uint32_t height, uint32_t sample,
                          uint32_t out_width, uint32_t out_height, int stride) {
  if (!sample || !width || !height || x >= image_width || y >= image_height ||
      width > image_width - x || height > image_height - y ||
      !out_width || !out_height || out_width != width / sample ||
      out_height != height / sample || stride <= 0 ||
      static_cast<size_t>(stride) < mul(image_width, 4))
    throw std::runtime_error("Invalid decoded image region");
  mul(static_cast<size_t>(stride), image_height);
  bytes(out_width, out_height, 4);
  return mul(x, 4);
}
}
#endif
'''

FIXTURE = r'''#include "nimivue_image_rows.h"
#include <array>
#include <cassert>
#include <iostream>
#include <vector>

int main() {
  using namespace nimivue_rows;
  const uint8_t padded[] = {10,20,30,99,99,40,50,60,99,99};
  assert(luma(padded,3,2,5,8,8) == (std::vector<uint8_t>{10,20,30,40,50,60}));
  const uint16_t wide[] = {0,512,1023,65535,1023,0,256,65535};
  assert(luma(reinterpret_cast<const uint8_t*>(wide),3,2,8,16,10) ==
         (std::vector<uint8_t>{0,128,255,255,0,64}));
  const uint8_t narrow[] = {0,15,7};
  assert(luma(narrow,3,1,3,8,4) == (std::vector<uint8_t>{0,255,119}));
  assert(rgba_offset(3,2,1,0,2,2,1,2,2,32) == 4);
  assert(rgba_offset(7,7,1,1,6,6,2,3,3,32) == 4);
  assert(rgba_offset(7,7,0,0,7,7,3,2,2,32) == 0);
  auto rejects = [](auto fn) {
    try { fn(); } catch (const std::runtime_error&) { return; }
    assert(false);
  };
  rejects([&] { luma(padded,3,2,2,8,8); });
  rejects([&] { luma(nullptr,3,2,5,8,8); });
  rejects([&] { luma(padded,3,2,5,8,16); });
  rejects([&] { rgba_offset(3,2,2,0,2,2,1,2,2,32); });
  rejects([&] { rgba_offset(3,2,0,0,3,2,0,3,2,32); });
  rejects([&] { rgba_offset(3,2,0,0,3,2,1,3,2,8); });
  rejects([&] { rgba_offset(3,2,0,0,3,2,1,2,2,32); });
  rejects([&] { bytes(0,2,4); });
  rejects([&] { mul(std::numeric_limits<size_t>::max(),2); });
  std::cout << "IMAGE_ROW_CONTRACT_CHECKS=15\n";
}
'''


def heif(text):
    text = edit_exact(text, '#include "row_convert.h"',
                      '#include "row_convert.h"\n#include "nimivue_image_rows.h"\n#include <memory>')
    text = edit_exact(text, '  this->info = parseInfo();',
                      '''  try {
    this->info = parseInfo();
  } catch (heif::Error& error) {
    throw std::runtime_error(error.get_message());
  }''')
    text = edit_exact(text, '''      auto pixels = img.get_plane(heif_channel_Y, nullptr);

      bounds = findBorders(pixels, imageWidth, imageHeight);''',
                      '''      int stride = 0;
      const auto* pixels = img.get_plane(heif_channel_Y, &stride);
      if (img.get_width(heif_channel_Y) != static_cast<int>(imageWidth) ||
          img.get_height(heif_channel_Y) != static_cast<int>(imageHeight)) {
        throw std::runtime_error("Unexpected HEIF luma dimensions");
      }
      auto contiguous = nimivue_rows::luma(pixels, imageWidth, imageHeight, stride,
          img.get_bits_per_pixel(heif_channel_Y),
          img.get_bits_per_pixel_range(heif_channel_Y));
      bounds = findBorders(contiguous.data(), imageWidth, imageHeight);''')
    text = edit_exact(text, '''  if (icc_size == 0) {''',
                      '''  if (icc_size == 0 || icc_size > std::numeric_limits<cmsUInt32Number>::max()) {''')
    text = edit_exact(text, '''  heif_image_handle_get_raw_color_profile(im_handle, icc_profile.data());

  cmsHPROFILE src_profile = cmsOpenProfileFromMem(icc_profile.data(), icc_size);
  cmsColorSpaceSignature profileSpace = cmsGetColorSpace(src_profile);
  int chromabits = handle.get_chroma_bits_per_pixel();''',
                      '''  if (heif_image_handle_get_raw_color_profile(im_handle, icc_profile.data()).code != heif_error_Ok) {
    return nullptr;
  }

  cmsHPROFILE src_profile = cmsOpenProfileFromMem(icc_profile.data(), static_cast<cmsUInt32Number>(icc_size));
  if (!src_profile) return nullptr;
  cmsColorSpaceSignature profileSpace = cmsGetColorSpace(src_profile);''')
    text = edit_exact(text, '''    useTransform = true;

    cmsColorSpaceSignature profileSpace = cmsGetColorSpace(src_profile);''',
                      '''    if (!src_profile) throw std::runtime_error("Cannot create HEIF color profile");
    std::unique_ptr<void, decltype(&cmsCloseProfile)> profile(src_profile, &cmsCloseProfile);
    cmsColorSpaceSignature profileSpace = cmsGetColorSpace(src_profile);''')
    text = edit_exact(text, '''    transform =
        cmsCreateTransform(src_profile, inType, targetProfile, TYPE_RGBA_8,
                           cmsGetHeaderRenderingIntent(src_profile),
                           inType != TYPE_GRAY_8 ? cmsFLAGS_COPY_ALPHA : 0);

    cmsCloseProfile(src_profile);''',
                      '''    auto next_transform =
        cmsCreateTransform(src_profile, inType, targetProfile, TYPE_RGBA_8,
                           cmsGetHeaderRenderingIntent(src_profile),
                           inType != TYPE_GRAY_8 ? cmsFLAGS_COPY_ALPHA : 0);
    if (!next_transform) throw std::runtime_error("Cannot create HEIF color transform");
    if (transform) cmsDeleteTransform(transform);
    transform = next_transform;
    useTransform = true;''')
    text = edit_exact(text, '''  int stride;
  uint8_t* inPixels = img.get_plane(heif_channel_interleaved, &stride);

  // Calculate stride of the decoded image with the requested region
  uint32_t inStride = stride;
  uint32_t inStrideOffset = inRect.x * (inStride / info.imageWidth);
  auto inPixelsPos = inPixels + inStride * inRect.y;

  // Calculate output stride
  uint32_t outStride = outRect.width * 4;''',
                      '''  int stride = 0;
  uint8_t* inPixels = img.get_plane(heif_channel_interleaved, &stride);
  if (img.get_width(heif_channel_interleaved) != static_cast<int>(info.imageWidth) ||
      img.get_height(heif_channel_interleaved) != static_cast<int>(info.imageHeight)) {
    throw std::runtime_error("Unexpected HEIF RGBA dimensions");
  }
  nimivue_rows::plane(inPixels, info.imageWidth, info.imageHeight, stride, 4);
  const size_t inStrideOffset = nimivue_rows::rgba_offset(
      info.imageWidth, info.imageHeight, inRect.x, inRect.y, inRect.width, inRect.height,
      sampleSize, outRect.width, outRect.height, stride);
  const size_t inStride = static_cast<size_t>(stride);
  auto inPixelsPos = inPixels + inStride * inRect.y;
  const size_t outStride = nimivue_rows::mul(outRect.width, 4);''')
    return text


def webp(text):
    text = edit_exact(text, '#include "decoder_webp.h"',
                      '#include "decoder_webp.h"\n#include "nimivue_image_rows.h"\n#include <algorithm>\n#include <memory>')
    text = edit_exact(text, 'WebPGetFeatures(stream->bytes, 32, &features)',
                      'WebPGetFeatures(stream->bytes, std::min<size_t>(stream->size, 32), &features)')
    text = edit_exact(text, '''      bounds = findBorders(luma, imageWidth, imageHeight);
      WebPFree(luma);''',
                      '''      std::unique_ptr<uint8_t, decltype(&WebPFree)> owned(luma, &WebPFree);
      try {
        if (iw != static_cast<int>(imageWidth) || ih != static_cast<int>(imageHeight))
          throw std::runtime_error("Unexpected WebP luma dimensions");
        auto contiguous = nimivue_rows::luma(luma, imageWidth, imageHeight, stride, 8, 8);
        bounds = findBorders(contiguous.data(), imageWidth, imageHeight);
      } catch (const std::exception&) {
        LOGW("Couldn't crop padded WebP image");
      }''')
    return text


def jxl(text):
    text = edit_exact(text, '#include "row_convert.h"',
                      '#include "row_convert.h"\n#include "nimivue_image_rows.h"\n#include <memory>')
    text = edit_exact(text, '  this->info = parseInfo();',
                      '''  try {
    this->info = parseInfo();
  } catch (...) {
    if (mSrcProfile) cmsCloseProfile(mSrcProfile);
    mSrcProfile = nullptr;
    throw;
  }''')
    text = edit_exact(text, '''  auto dec = JxlDecoderMake(nullptr);
  if (JXL_DEC_SUCCESS !=''',
                      '''  auto dec = JxlDecoderMake(nullptr);
  if (!dec || !runner) throw std::runtime_error("Cannot create JXL decoder");
  bool have_basic = false;
  bool full_image = false;
  std::unique_ptr<void, decltype(&cmsCloseProfile)> profile(nullptr, &cmsCloseProfile);
  if (JXL_DEC_SUCCESS !=''')
    text = edit_exact(text, '  JxlDecoderSetInput(dec.get(), stream->bytes, stream->size);',
                      '''  if (JxlDecoderSetInput(dec.get(), stream->bytes, stream->size) != JXL_DEC_SUCCESS)
    throw std::runtime_error("JXL input rejected");''')
    text = edit_exact(text, '''      JxlResizableParallelRunnerSetThreads(''',
                      '''      if (nimivue_rows::bytes(jxl_info.xsize, jxl_info.ysize, 4) >
          static_cast<size_t>(std::numeric_limits<int>::max()))
        throw std::runtime_error("JXL decoded frame exceeds supported pixel indexing");
      have_basic = true;
      JxlResizableParallelRunnerSetThreads(''')
    text = edit_exact(text, '''      pixels.resize(buffer_size);''',
                      '''      if (!have_basic || buffer_size != nimivue_rows::bytes(jxl_info.xsize, jxl_info.ysize, 4))
        throw std::runtime_error("Unexpected JXL RGBA buffer dimensions");
      pixels.resize(buffer_size);''')
    text = edit_exact(text, '''      mSrcProfile = cmsOpenProfileFromMem(icc_profile.data(), size);
      cmsColorSpaceSignature profileSpace = cmsGetColorSpace(mSrcProfile);

      if (jxl_info.num_color_channels == 3 && profileSpace != cmsSigRgbData ||
          jxl_info.num_color_channels == 1 && profileSpace != cmsSigGrayData) {
        cmsCloseProfile(mSrcProfile);
        mSrcProfile = nullptr;
      }''',
                      '''      if (!have_basic) throw std::runtime_error("JXL color information before dimensions");
      if (size <= std::numeric_limits<cmsUInt32Number>::max())
        profile.reset(cmsOpenProfileFromMem(icc_profile.data(), static_cast<cmsUInt32Number>(size)));
      if (profile) {
        cmsColorSpaceSignature profileSpace = cmsGetColorSpace(profile.get());
        if ((jxl_info.num_color_channels == 3 && profileSpace != cmsSigRgbData) ||
            (jxl_info.num_color_channels == 1 && profileSpace != cmsSigGrayData)) {
          profile.reset();
        }
      }''')
    text = edit_exact(text, '''    } else if (status == JXL_DEC_FULL_IMAGE) {
      break;
    } else if (status == JXL_DEC_SUCCESS) {
      break;
    } else {
      LOGW("Unexpected decoder status");
      break;
    }
  }
}''',
                      '''    } else if (status == JXL_DEC_FULL_IMAGE) {
      full_image = true;
      break;
    } else if (status == JXL_DEC_SUCCESS) {
      break;
    } else {
      throw std::runtime_error("Unexpected JXL decoder status");
    }
  }
  if (!have_basic || !full_image ||
      pixels.size() != nimivue_rows::bytes(jxl_info.xsize, jxl_info.ysize, 4))
    throw std::runtime_error("JXL frame did not decode completely");
  mSrcProfile = profile.release();
}''')
    text = edit_exact(text, '''    cmsCloseProfile(mSrcProfile);

    cmsDoTransform(transform, buf, pixels.data(),''',
                      '''    if (!mSrcProfile || !transform)
      throw std::runtime_error("Cannot create JXL color transform");
    cmsCloseProfile(mSrcProfile);
    mSrcProfile = nullptr;

    cmsDoTransform(transform, buf, pixels.data(),''')
    # Check allocation before calling the transform constructor, too.
    text = edit_exact(text, '''    transform =
        cmsCreateTransform(mSrcProfile, inType, targetProfile, TYPE_RGBA_8,''',
                      '''    if (!mSrcProfile) throw std::runtime_error("Cannot create JXL color profile");
    transform =
        cmsCreateTransform(mSrcProfile, inType, targetProfile, TYPE_RGBA_8,''')
    text = edit_exact(text, '''  uint32_t inStride = info.imageWidth * 4;
  uint32_t inStrideOffset = inRect.x * (inStride / info.imageWidth);''',
                      '''  const size_t inStride = nimivue_rows::mul(info.imageWidth, 4);
  if (inStride > static_cast<size_t>(std::numeric_limits<int>::max()))
    throw std::runtime_error("JXL row is too large");
  const size_t inStrideOffset = nimivue_rows::rgba_offset(
      info.imageWidth, info.imageHeight, inRect.x, inRect.y, inRect.width, inRect.height,
      sampleSize, outRect.width, outRect.height, static_cast<int>(inStride));''')
    return text


def jxl_header(text):
    text = edit_exact(text, "                cmsHPROFILE targetProfile);",
                      '''                cmsHPROFILE targetProfile);
  ~JpegxlDecoder() override {
    if (mSrcProfile) cmsCloseProfile(mSrcProfile);
  }''')
    return edit_exact(text, "  JxlBasicInfo jxl_info;", "  JxlBasicInfo jxl_info{};")


def wrapper(text):
    return edit_exact(text, '''      auto decoder = std::make_unique<WebpDecoder>(
          std::make_shared<Stream>(bytes, size), false, nullptr);
      return create_image_type(env, 2, decoder->info.isAnimated);''',
                      '''      // Only the copied prefix is available. Keep the original real Stream
      // ownership and WebpDecoder type path with the correct bounded size.
      auto decoder = std::make_unique<WebpDecoder>(
          std::make_shared<Stream>(bytes, toRead), false, nullptr);
      return create_image_type(env, 2, decoder->info.isAnimated);''')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nimivue-image-rows-") as temp:
        root = Path(temp)
        (root / "nimivue_image_rows.h").write_text(HEADER, encoding="utf-8")
        (root / "fixture.cpp").write_text(FIXTURE, encoding="utf-8")
        subprocess.run(["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-fno-pie", "-no-pie", "-O1",
                        str(root / "fixture.cpp"), "-o", str(root / "fixture")], check=True, timeout=90)
        result = subprocess.run([str(root / "fixture")], check=True, timeout=30,
                                capture_output=True, text=True)
        if result.stdout.strip() != "IMAGE_ROW_CONTRACT_CHECKS=15" or result.stderr:
            raise ValueError("Unexpected image row test result")
        (evidence / "IMAGE-ROW-CONTRACT.log").write_text(result.stdout)
        (evidence / "IMAGE-ROW-CONTRACT.json").write_text(json.dumps({
            "checks": 15, "passed": True, "address_and_undefined_sanitizers": True,
            "header_sha256": sha(root / "nimivue_image_rows.h"),
            "fixture_sha256": sha(root / "fixture.cpp"),
            "scope": "Synthetic row geometry and normal pixels, not device codec verification"
        }, indent=2) + "\n")
        print(result.stdout, end="")


def prepare(src, evidence):
    cpp = src / "library/src/main/cpp"
    if subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip() != UPSTREAM:
        raise ValueError("Unexpected image adapter checkout")
    changes = {"decoder_heif.cpp": heif, "decoder_webp.cpp": webp,
               "decoder_jxl.cpp": jxl, "decoder_jxl.h": jxl_header,
               "java_wrapper.cpp": wrapper}
    fixture(evidence)
    for name, change in changes.items():
        checked_file(cpp, name, BLOBS[name], change)
    header = cpp / "nimivue_image_rows.h"
    if header.exists():
        raise ValueError("Unexpected existing adapter helper")
    header.write_text(HEADER, encoding="utf-8")
    (evidence / header.name).write_bytes(header.read_bytes())
    (evidence / "IMAGE-ADAPTER-CORRECTNESS.patch").write_text(subprocess.check_output(
        ["git", "-C", str(src), "diff", "--binary", "--", "library/src/main/cpp"], text=True))
    (evidence / "IMAGE-ADAPTER-CORRECTNESS.json").write_text(json.dumps({
        "upstream_commit": UPSTREAM, "original_git_blobs": BLOBS,
        "patched_source_sha256": {name: sha(cpp / name) for name in [*changes, header.name]},
        "changes": ["HEIF/AVIF padded rows, profile and exception handling",
                    "WebP stride and bounded type probe", "JXL complete frame and profile handling"],
        "release_approved": False, "strict_native_abi_and_source_gates_preserved": True
    }, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass evidence directory for host row regression tests")
    fixture(Path(sys.argv[1]))
