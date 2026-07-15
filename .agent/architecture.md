---
title: Architecture
summary: Library, transport, protocol, and split CLI boundaries.
status: active
updated: 2026-07-15
---

# Architecture

`dmd.Display` is public Python entry point. `dmd/hal/ble.py` owns BLE transport. `dmd/protocol/` owns packet framing, media encoding, and color correction.

CLI boundaries:

- `dmd display` changes device state.
- `dmd animation` creates or inspects local media.
- `dmd/cli/*/services/` holds reusable command logic.
- `dmd/cli/common/` holds only cross-namespace helpers.

Do not couple command namespaces. Transform additions start in `dmd/protocol/pipeline.py`; device features start in `dmd/display.py` and `dmd/protocol/commands.py`.
