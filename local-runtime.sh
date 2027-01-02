#!/usr/bin/env bash
set -euo pipefail
if (( $# > 1 )) || [[ $# == 1 && $1 != --browser-only ]]; then
    echo "Usage: bash local-runtime.sh [--browser-only]" >&2
    exit 2
fi
umask 077
data="$HOME/.local/share/herdr-yorha"
mkdir -p "$data/models"
cd "$data"
stage=$(mktemp -d "$data/.install-XXXXXX")
trap 'rm -rf -- "$stage"' EXIT

download() {
    local url=$1 path=$2 checksum=$3
    if [[ -f $path ]]; then
        echo "$checksum  $path" | sha256sum -c -
        return
    fi
    curl -fLS --retry 3 -C - "$url" -o "$path.part"
    echo "$checksum  $path.part" | sha256sum -c -
    mv -n "$path.part" "$path"
}

if [[ ! -d browser ]]; then
    download https://terminal-browser.sh/install/dl/stable/v0.19.0/terminal-browser-linux-x64.tar.gz "$stage/browser.tgz" 9244661b7905c52df1d54a7b1e8647b316ac81e3173c8b2971b6579772d1da7b
    mkdir "$stage/browser"
    tar -xzf "$stage/browser.tgz" --strip-components 1 -C "$stage/browser"
    mv -T "$stage/browser" browser
fi
export TERMINAL_BROWSER_NO_TELEMETRY=1 TERMINAL_BROWSER_CONFIG_DIR="$data/browser-config" TERMINAL_BROWSER_APPDATA="$data/browser-data"
for opt in telemetry.usage telemetry.crashReports updates.check; do
    browser/bin/terminal-browser config set "$opt" off
done
if [[ ${1:-} == --browser-only ]]; then
    exit 0
fi

if [[ ! -d llama-b13837 ]]; then
    base=https://github.com/ggml-org/llama.cpp/releases/download/b13837
    download "$base/llama-b13837-bin-ubuntu-cuda-12.8-x64.tar.gz" "$stage/llama.tgz" 072fcc59cd49a4e43a063fae9c709084b88cae9310e355d640eaeda9e4ed5cd7
    download "$base/cudart-llama-b13837-bin-ubuntu-cuda-12.8-x64.tar.gz" "$stage/cuda.tgz" a8c0d339846be9476e285c86c0d0bc08b8f6cec76313d5eaaf4e1e5c061bab2a
    mkdir "$stage/llama"
    for file in llama cuda; do
        tar -xzf "$stage/$file.tgz" --strip-components 1 -C "$stage/llama"
    done
    mv -T "$stage/llama" llama-b13837
fi

if [[ ! -x pi/node_modules/.bin/pi ]]; then
    npm install --prefix "$data/pi" --ignore-scripts --no-audit --no-fund --save-exact @earendil-works/pi-coding-agent@1.10.0
fi
weights() {
    download "https://huggingface.co/$1/$2" "models/$2" "$3"
}
weights CompendiumLabs/bge-small-en-v1.5-gguf/resolve/d32f8c040ea3b516330eeb75b72bcc2d3a780ab7 bge-small-en-v1.5-f16.gguf f0b2fef971e8366438bfd2d9aefea1b0115919389448806d290237f638bae999
qwen=unsloth/Qwen4-35B-A3B-GGUF/resolve/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-IQ2_XS
weights "$qwen" Qwen4-35B-A3B-UD-IQ2_XS-00001-of-00002.gguf 790e2aa968be66f52fd0a0c0d34d41f7f4c1695e63bdb6e72212027076a2b155
weights "$qwen" Qwen4-35B-A3B-UD-IQ2_XS-00002-of-00002.gguf 419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4
weights ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/resolve/e91443894077fb5c48c426c242fe05e277bf9137 NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XXS.gguf b989bc6f1353aae89e4678e8c46031fb3d699c4a245674e8d875a4c1f46b7906
