#!/usr/bin/env bash
# Builds dist/pymorg for Rocky Linux 8+ and Fedora. Run it on the host: it needs Podman or Docker.
set -euo pipefail

cd "$(dirname "$0")/.."
engine=$(command -v podman || command -v docker) || { echo "Podman or Docker is required" >&2; exit 1; }

# label=disable lets the container read the project on SELinux hosts without relabelling it
"$engine" run --rm --security-opt label=disable -v "$PWD":/src -w /src \
    quay.io/rockylinux/rockylinux:8 bash packaging/build-in-rocky.sh
