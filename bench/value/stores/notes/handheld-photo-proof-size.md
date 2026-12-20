---
name: handheld-photo-proof-size
description: "Proof-of-delivery photos are resized to 1024 px on the long edge and JPEG quality 60, about 90 kB each; originals are not kept."
metadata:
  node_type: memory
  type: reference
---

handheld/photo.py shrinks each delivery photo to 1024 px on the long edge, JPEG quality 60, which averages 90 kB. A full-resolution capture was 3.8 MB and uploads failed on weak signal. The original is deleted after resizing to protect storage and customer privacy. Quality 60 is the lowest at which a house number on a door is still legible in the sample set of 40 photos reviewed with the support team on 9 September 2026. Do not go lower without repeating that review.
