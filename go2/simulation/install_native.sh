#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/env_fresh/native"
apt-get download libportaudio2=19.6.0-1.1 portaudio19-dev=19.6.0-1.1 xvfb xserver-common libxfont2
for package in ./*.deb; do
  dpkg-deb -x "$package" .
done
