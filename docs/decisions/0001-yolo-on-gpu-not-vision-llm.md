# 0001 — YOLO on the GPU, not a vision LLM

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

Vehicles cross the visible stretch of road in about a second. Counting needs every
vehicle caught and its direction known. UR1 runs Ollama, which can host vision models.
A first motion-detection prototype counted people walking and flickering light.

## Decision

Use Ultralytics YOLO11m with ByteTrack on the GPU, on every 2nd frame (15 fps), limited to
the vehicle classes car, bus and truck.

## Consequences

- ~10 ms a frame on the GPU; boxes give positions, so direction comes from tracking.
- People, pets and bikes are excluded by class.
- A vision LLM (seconds per image, no positions) can't keep up; it may later re-check
  counted vehicles only.
- The image carries PyTorch with CUDA (several GB).
