#!/usr/bin/env bash
# Run from a directory with roughly 2.2 GB free. Downloads are checksum-verified.
set -euo pipefail
if [[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ]]; then
  echo 'The bundled setup supports Linux x86_64. Other hosts can supply a compatible llama-server on port 8097.' >&2
  exit 1
fi
root="${COGOS_RUNTIME_DIR:-$PWD/runtime}"
mkdir -p "$root"
cd "$root"
download_verified() {
  local url="$1" destination="$2" checksum="$3"
  if [[ -f "$destination" ]] && echo "$checksum  $destination" | sha256sum --check --status; then
    return
  fi
  curl --fail --location --retry 2 --output "$destination.part" "$url"
  echo "$checksum  $destination.part" | sha256sum --check
  mv "$destination.part" "$destination"
}
download_verified 'https://github.com/ggml-org/llama.cpp/releases/download/b13358/llama-b13358-bin-ubuntu-x64.tar.gz' llama.tar.gz ac97406113e0873a4d74eca2281ec3915c3055c3de03502e292db72653173821
download_verified 'https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/f302c64a2269a69fb27b2f9473b362f5bb8e78d8/Qwen2.5-3B-Instruct-Q4_K_M.gguf?download=true' qwen.gguf 9c9f56a391a3abbd5b89d0245bf6106081bcc3173119d4229235dd9d23253f94
tar -xzf llama.tar.gz
exec ./llama-b13358/llama-server -m "$PWD/qwen.gguf" --host 127.0.0.1 --port 8097 -t 2 -tb 2 -ngl 0 -np 1 -c 4096 --no-context-shift
