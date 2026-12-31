#!/usr/bin/env bash
# Monta o motor de transcrição (whisper.cpp com Vulkan e o modelo large-v3) em
# trabalho/ferramentas/, sem instalar nada no sistema. Rode no Git Bash, uma vez.
# Precisa de: Visual Studio Build Tools 2022 com C++ e CMake, Python, git e o driver
# da placa de vídeo. Baixa cerca de 3,5 GB.
#
#   scripts/build_whisper_cpp.sh [pasta]
set -euo pipefail

WHISPER=v1.9.6
SHADERC=v2026.5
VULKAN=vulkan-sdk-1.4.370.0
MODEL_SHA=64d182b440b98d5203c4f9bd541544d84c605196c4f7b845dfa11fb23594d1e2
VAD_SHA=2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987
BUILD_TOOLS=${BUILD_TOOLS:-'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools'}

project=$(cd "$(dirname "$0")/.." && pwd -W)
root=${1:-$project/trabalho/ferramentas}
mkdir -p "$root"
cd "$root"
root=$(pwd -W)
mkdir -p fontes vulkan/include whisper.cpp

# cmd e as ferramentas da Microsoft usam barras que o Git Bash trocaria por caminhos
export MSYS2_ARG_CONV_EXCL='*'
printf '@echo off\r\ncall "%s\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\r\nset "PATH=%s;%s;%%PATH%%"\r\n%%*\r\n' \
  "$BUILD_TOOLS" \
  "$BUILD_TOOLS\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\CMake\\bin" \
  "$BUILD_TOOLS\\Common7\\IDE\\CommonExtensions\\Microsoft\\CMake\\Ninja" > env.cmd
vs() { cmd /c "${root//\//\\}\\env.cmd" "$@"; }

fetch() { # repositório, tag, pasta
  [ -d "fontes/$3" ] || git -c advice.detachedHead=false clone -q --depth 1 -b "$2" \
    "https://github.com/$1" "fontes/$3"
}
fetch ggml-org/whisper.cpp $WHISPER whisper.cpp
fetch KhronosGroup/Vulkan-Headers $VULKAN Vulkan-Headers
fetch KhronosGroup/SPIRV-Headers $VULKAN SPIRV-Headers
fetch google/shaderc $SHADERC shaderc
python fontes/shaderc/utils/git-sync-deps

echo "Compilando o glslc"
vs cmake -S fontes/shaderc -B build/shaderc -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DSHADERC_SKIP_TESTS=ON -DSHADERC_SKIP_EXAMPLES=ON -DSPIRV_SKIP_TESTS=ON \
  -DSHADERC_SKIP_COPYRIGHT_CHECK=ON > build-shaderc.log
vs cmake --build build/shaderc --target glslc_exe >> build-shaderc.log

# a biblioteca de importação sai da vulkan-1.dll que o driver já instalou
{
  echo "LIBRARY vulkan-1.dll"
  echo EXPORTS
  vs dumpbin /exports 'C:\Windows\System32\vulkan-1.dll' | awk '$4 ~ /^vk/ {print "  "$4}'
} > vulkan/vulkan-1.def
vs lib /nologo /machine:x64 '/def:vulkan\vulkan-1.def' '/out:vulkan\vulkan-1.lib'
cp -r fontes/Vulkan-Headers/include/* fontes/SPIRV-Headers/include/* vulkan/include/

echo "Compilando o whisper.cpp"
vs cmake -S fontes/SPIRV-Headers -B build/spirv-headers -G Ninja \
  "-DCMAKE_INSTALL_PREFIX=$root/vulkan/spirv-headers" > build-whisper.log
vs cmake --install build/spirv-headers >> build-whisper.log
vs cmake -S fontes/whisper.cpp -B build/whisper -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGGML_VULKAN=1 -DBUILD_SHARED_LIBS=ON -DWHISPER_BUILD_TESTS=OFF \
  "-DVulkan_INCLUDE_DIR=$root/vulkan/include" "-DVulkan_LIBRARY=$root/vulkan/vulkan-1.lib" \
  "-DVulkan_GLSLC_EXECUTABLE=$root/build/shaderc/glslc/glslc.exe" \
  "-DCMAKE_PREFIX_PATH=$root/vulkan/spirv-headers" >> build-whisper.log
vs cmake --build build/whisper \
  --target whisper-cli whisper-vad-speech-segments whisper-quantize >> build-whisper.log
bin=build/whisper/bin
cp $bin/*.dll $bin/whisper-cli.exe $bin/whisper-vad-speech-segments.exe whisper.cpp/

download() { # repositório, arquivo, SHA-256
  local target="whisper.cpp/$2"
  [ -f "$target" ] || {
    curl -fL --retry 5 -C - -o "$target.partial" \
      "https://huggingface.co/$1/resolve/main/$2"
    mv "$target.partial" "$target"
  }
  echo "$3 *$target" | sha256sum -c -
}
download ggml-org/whisper-vad ggml-silero-v6.2.0.bin $VAD_SHA
download ggerganov/whisper.cpp ggml-large-v3.bin $MODEL_SHA

# em 8 bits o modelo cabe na placa junto com a área de trabalho do Windows
$bin/whisper-quantize whisper.cpp/ggml-large-v3.bin \
  whisper.cpp/ggml-large-v3-q8_0.bin q8_0 > quantize.log
echo "Pronto: $root/whisper.cpp"
