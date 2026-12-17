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

if [[ ! -d llama ]]; then
    base=https://github.com/ggml-org/llama.cpp/releases/download/b13435
    download "$base/llama-b13435-bin-ubuntu-cuda-12.8-x64.tar.gz" "$stage/llama.tgz" 1d675766960981da835b23a5ef0031a2d86992b3782572a0123f34157f18ac52
    download "$base/cudart-llama-b13435-bin-ubuntu-cuda-12.8-x64.tar.gz" "$stage/cuda.tgz" 9c1068ed3402dffdea1e91656ca65b4f4d7be9360702275b5cba1a6337479eea
    mkdir "$stage/llama"
    for file in llama cuda; do
        tar -xzf "$stage/$file.tgz" --strip-components 1 -C "$stage/llama"
    done
    mv -T "$stage/llama" llama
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
weights bartowski/moonshotai_Kimi-Linear-48B-A3B-Instruct-GGUF/resolve/228dbe476e5a02091624a19068f4c962caa8a1c5 moonshotai_Kimi-Linear-48B-A3B-Instruct-IQ2_M.gguf ed167ea22d1900b78ea0a23a59b31369c3829d7c5ace916e671a6eb665c4021a
