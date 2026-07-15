---
title: idotmatrix-display-handler Frontier
summary: Present repository boundary — shape, stable capabilities, and known limits.
status: active
updated: 2026-07-15
---

# Frontier

## Shape
- `dmd/` — reusable Python library and BLE protocol implementation.
- `dmd/cli/` — Typer CLI split into device control and media preparation.
- `tests/` — unit and hardware integration coverage.
- `doc/` — public protocol and architecture reference.

## Done
- `Display` exposes volatile display control and persistent GIF rotation operations.
- Image/GIF transforms use composable pipeline stages with automatic display color correction.
- `dmd display` controls hardware; `dmd animation` builds local artifacts.

## In progress
- (none)

## Next
- Run hardware integration tests when a compatible display is available.

## Boundary

### Known risks
- BLE connectivity varies by platform and device state; unit tests cannot validate live transport behavior.

### Limitations
- Persistent rotation capacity and firmware-specific behavior require hardware validation.

### Deferred / discarded
- Raw Bluetooth captures and exploratory persistence notes — discarded from tracked context — device-specific and low durable value.
