#!/bin/sh

set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

OWNER="${GHCR_OWNER:-qudy2001}"
IMAGE_NAME="${IMAGE_NAME:-byova-grpc-python}"
TAG="${IMAGE_TAG:-latest}"
REGISTRY="${GHCR_REGISTRY:-ghcr.io}"
PLATFORM="${DOCKER_PLATFORM:-linux/arm64}"
FULL_IMAGE="${REGISTRY}/${OWNER}/${IMAGE_NAME}:${TAG}"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required" >&2
  exit 1
fi

if ! docker buildx version >/dev/null 2>&1; then
  echo "docker buildx is required" >&2
  exit 1
fi

if [ -n "${GHCR_TOKEN:-}" ]; then
  printf '%s' "${GHCR_TOKEN}" | docker login "${REGISTRY}" -u "${OWNER}" --password-stdin
elif command -v gh >/dev/null 2>&1; then
  if ! gh auth token >/dev/null 2>&1; then
    echo "gh auth token is unavailable; set GHCR_TOKEN with a token that has write:packages" >&2
    exit 1
  fi
  gh auth token | docker login "${REGISTRY}" -u "${OWNER}" --password-stdin
else
  echo "set GHCR_TOKEN with a token that has write:packages" >&2
  exit 1
fi

docker buildx build \
  --platform "${PLATFORM}" \
  --tag "${FULL_IMAGE}" \
  --push \
  "${SCRIPT_DIR}"

echo "Pushed ${FULL_IMAGE}"
