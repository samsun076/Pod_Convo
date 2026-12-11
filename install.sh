#!/bin/sh
# Installs Pod_Convo on an Apple Silicon Mac. Paste this one line into Terminal:
#
#   curl -LsSf https://raw.githubusercontent.com/samsun076/Pod_Convo/main/install.sh | sh
#
# It never starts with git or python3: on a fresh Mac both pop up the Xcode tools installer.
# uv brings everything else (Python, yt-dlp, Deno, ffmpeg). No admin rights needed.
#
# For testing only: POD_CONVO_SOURCE installs from another place (a folder, or an archive URL).
set -eu

source="${POD_CONVO_SOURCE:-https://github.com/samsun076/Pod_Convo/archive/refs/heads/main.tar.gz}"

# hw.optional.arm64 is 1 on Apple Silicon, even when Terminal runs under Rosetta.
if [ "$(uname -s)" != Darwin ] || [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
  echo "Pod_Convo needs a Mac with Apple Silicon (M1 or newer), so nothing was installed."
  exit 1
fi
macos="$(sw_vers -productVersion)"
if [ "${macos%%.*}" -lt 15 ]; then
  echo "Pod_Convo needs macOS 15 or newer (this Mac has $macos), so nothing was installed."
  exit 1
fi

export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv (it installs and runs Pod_Convo)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi

echo "Installing Pod_Convo…"
uv tool install --force --python 3.12 "pod-convo @ $source"

"$(uv tool dir --bin)/pod-convo" make-launcher
echo "Pod_Convo is installed. Open it from Spotlight: type Pod_Convo. You can keep it in your Dock."
