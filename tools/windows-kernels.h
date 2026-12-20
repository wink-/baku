/* SPDX-License-Identifier: Apache-2.0 */
#pragma once

#include "device/hip/util.h"
#include "util/path.h"
#include "util/windows.h"
#include <bcrypt.h>
#include "baku_native_id.inc"

// Keep the identity in the linked image, independent of the public shim ABI.
#pragma section(".bakuid", read)
extern "C" __declspec(allocate(".bakuid")) const char baku_native_id[] = BAKU_NATIVE_ID;
#pragma comment(linker, "/include:baku_native_id")

#pragma comment(lib, "bcrypt.lib")

CCL_NAMESPACE_BEGIN

namespace {
struct BakuKernelPin {
  const char *name;
  size_t bytes;
  const char *sha256;
};

constexpr BakuKernelPin baku_pins[] = {
#include "baku_kernel_pins.inc"
};

bool baku_verify_kernel(const BakuKernelPin &pin)
{
  const string path = path_join(path_get("lib"), pin.name);
  vector<uint8_t> data;
  if (path_file_size(path) != pin.bytes || !path_read_binary(path, data) ||
      data.size() != pin.bytes)
  {
    return false;
  }
  UCHAR digest[32];
  BCRYPT_ALG_HANDLE algorithm = nullptr;
  BCRYPT_HASH_HANDLE hash = nullptr;
  if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) != 0) {
    return false;
  }
  const bool ok = BCryptCreateHash(algorithm, &hash, nullptr, 0, nullptr, 0, 0) == 0 &&
                  BCryptHashData(hash, data.data(), ULONG(data.size()), 0) == 0 &&
                  BCryptFinishHash(hash, digest, sizeof(digest), 0) == 0;
  if (hash) {
    BCryptDestroyHash(hash);
  }
  BCryptCloseAlgorithmProvider(algorithm, 0);
  if (!ok) {
    return false;
  }
  constexpr char hex[] = "0123456789abcdef";
  for (size_t i = 0; i < sizeof(digest); i++) {
    if (hex[digest[i] >> 4] != pin.sha256[i * 2] || hex[digest[i] & 15] != pin.sha256[i * 2 + 1]) {
      return false;
    }
  }
  return true;
}

string baku_check_kernel(const string &name)
{
  for (const auto &pin : baku_pins) {
    if (name == pin.name) {
      return baku_verify_kernel(pin) ? "" : "Missing or corrupt Cycles kernel: " + name;
    }
  }
  return "No pinned Cycles kernel for this architecture: " + name;
}

string baku_kernel_error(const DeviceInfo &info)
{
  if (info.type == DEVICE_HIP) {
    const string arch = hipDeviceArch(info.num);
    const string error = baku_check_kernel("kernel_" + arch + ".fatbin.zst");
    const char *rt = std::getenv("BAKU_HIPRT");
    if (!error.empty() || !info.use_hardware_raytracing || (rt && std::strcmp(rt, "0") == 0)) {
      return error;
    }
    return baku_check_kernel("kernel_rt_" + arch + ".hipfb.zst");
  }
  if (info.type == DEVICE_CUDA || info.type == DEVICE_OPTIX) {
    // Windows packages ship the full NVIDIA set or none. OptiX also uses CUDA.
    static const string nvidia_error = []() -> string {
      for (const auto &pin : baku_pins) {
        if (!std::strstr(pin.name, "gfx") && !baku_verify_kernel(pin)) {
          return string("Missing or corrupt Cycles kernel: ") + pin.name;
        }
      }
      return "";
    }();
    return nvidia_error;
  }
  return "";
}
}  // namespace

CCL_NAMESPACE_END
