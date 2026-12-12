#!/bin/bash
# Installs build tools + CUDA toolkit (NOT the driver: WSL uses the Windows driver) and builds llama.cpp with CUDA.
set -euo pipefail
cd "$HOME/open-weight"

echo "== gcc: $(gcc --version | head -1)"
sudo dnf install -y cmake gcc-c++ git libcurl-devel openssl-devel dnf-plugins-core

if ! command -v nvcc >/dev/null && [ ! -x /usr/local/cuda/bin/nvcc ]; then
  for v in 43 42 41; do
    url="https://developer.download.nvidia.com/compute/cuda/repos/fedora$v/x86_64/cuda-fedora$v.repo"
    if curl -sfI "$url" >/dev/null; then
      echo "== Using CUDA repo fedora$v"
      sudo curl -sfL -o /etc/yum.repos.d/cuda-fedora$v.repo "$url"
      break
    fi
  done
  # Only the pieces llama.cpp needs (the full cuda-toolkit is several GB).
  # Never install cuda-drivers inside WSL: it uses the Windows driver.
  CV=$(dnf list --available 'cuda-nvcc-*' 2>/dev/null | grep -oE 'cuda-nvcc-[0-9]+-[0-9]+' | sort -V | tail -1 | sed 's/cuda-nvcc-//')
  echo "== CUDA package version: $CV"
  sudo dnf install -y --skip-unavailable \
    cuda-nvcc-$CV cuda-crt-$CV cuda-cccl-$CV cuda-cudart-devel-$CV \
    cuda-driver-devel-$CV libcublas-devel-$CV cuda-nvrtc-devel-$CV cuda-nvml-devel-$CV
fi
# Older runs of this script missed nvml (needed by ggml-cuda.cu).
if [ ! -f /usr/local/cuda/include/nvml.h ] && ! ls /usr/local/cuda-*/include/nvml.h >/dev/null 2>&1; then
  CV=$(rpm -qa 'cuda-nvcc-*' --qf '%{NAME}\n' | sed 's/cuda-nvcc-//' | sort -V | tail -1)
  sudo dnf install -y cuda-nvml-devel-$CV
fi
CUDA_HOME=$(ls -d /usr/local/cuda /usr/local/cuda-* 2>/dev/null | head -1)
export PATH="$CUDA_HOME/bin:$PATH"
nvcc --version | tail -2

if [ ! -d llama.cpp ]; then
  git clone --depth 1 https://github.com/ggml-org/llama.cpp
else
  git -C llama.cpp pull --ff-only
fi
cd llama.cpp
# 120 = RTX 50-series (Blackwell). WSL exposes libcuda via /usr/lib/wsl/lib.
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 -DLLAMA_CURL=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release -j "$(nproc)" --target llama-server llama-cli llama-bench
ls -la build/bin/llama-server
echo "BUILD DONE"
