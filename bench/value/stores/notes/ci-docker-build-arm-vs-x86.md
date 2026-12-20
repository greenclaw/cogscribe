---
name: ci-docker-build-arm-vs-x86
description: "Images are built for linux/amd64 only; a laptop with Apple silicon must use --platform linux/amd64 when testing images"
metadata:
  node_type: memory
  type: reference
---

All images are built on ph-ci01 for linux/amd64 only, matching the hosts. Engineers on Apple silicon laptops who run an image locally must pass `--platform linux/amd64`, or Docker pulls no matching variant and the failure reads as 'exec format error'. Emulated runs are about five times slower and a native test can pass while the emulated one times out, so slow test runs on laptops are not evidence of a regression. A multi-arch build was considered in 2026-08 and dropped as no host needs it.
