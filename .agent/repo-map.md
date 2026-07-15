---
title: Repository Map
summary: High-value entry points for library, CLI, protocol, and tests.
status: active
updated: 2026-07-15
---

# Repository Map

| Task | Entry point |
| --- | --- |
| Public Python API | `dmd/display.py` |
| BLE transport | `dmd/hal/ble.py` |
| Control packets | `dmd/protocol/commands.py` |
| Image and GIF encoding | `dmd/protocol/{image,gif,pipeline}.py` |
| Color correction | `dmd/protocol/color.py` |
| Display CLI | `dmd/cli/display/` |
| Animation CLI | `dmd/cli/animation/` |
| Unit tests | `tests/unit/` |
| Hardware integration tests | `tests/integration/` |
| Public protocol reference | `doc/protocol.md` |

Run unit tests: `uv run pytest tests/unit/`.
