# AGENTS.md — idotmatrix-display-handler

## Meta

- Living doc. Durable behavior only. Task logs → `.agent/progress/`.
- Nearest `AGENTS.md` wins. Child narrows parent.
- Style: dense, imperative. Reader is AI.

## Info

- **Purpose**: Python library + CLI for controlling iDotMatrix BLE pixel displays (IDM-*).
  Terminal-driven: power, brightness, images, GIFs. No GUI.
- **Domain**: BLE GATT hardware control + image processing pipeline.
- **Consumers**: Humans via CLI (`dmd`), Python code via `Display` class.
- **Language**: Python 3.13+, uv only (no pip/poetry).
- **Layout**: `dmd/` library · `dmd/cli/` Typer CLI · `tests/` unit+integration ·
  `.agent/` agent docs · `assets/` test images · `spikes/` experiments (gitignored).
- **Entry points**: `dmd/display.py` (API) · `dmd/protocol/pipeline.py` (transforms) ·
  `dmd/hal/ble.py` (BLE transport).

## Rules

### Workflow

- Async throughout (bleak is async).
- `uv run python <script>` for all execution.
- Validate: `uv run pytest tests/unit/` before commit.
- Minimal diff. Root-cause fix.

### Conventions

- `bleak` for BLE, `Pillow` for images, `typer` for CLI.
- Display is 32×32 pixels. Color correction auto-applied by `Display`.
- Volatile display (`show_gif_now`) ≠ persistent rotation (`save_gif_to_rotation`). Critical distinction.
- Device reports 3 modes [1,2,3]. Mode 3 = GIF rotation. Not GIF count.

### File Placement

- New transform → `dmd/protocol/pipeline.py`
- New command packet → `dmd/protocol/commands.py`
- New API method → `dmd/display.py`
- New CLI command → `dmd/cli/display/` (device control) or
  `dmd/cli/animation/` (media prep). Don't mix.
- New unit test → `tests/unit/`

### Adding New Features

1. Transform: add stage in `protocol/pipeline.py`
2. Protocol: add packet builder in `protocol/commands.py`
3. API: add method to `display.py`
4. Tests: add unit tests in `tests/unit/`
5. CLI: add command under appropriate `dmd/cli/` namespace

## Tools & Commands

- **Test (unit only):**
  ```sh
  uv run pytest tests/unit/
  ```
- **Test (all, requires hardware):**
  ```sh
  uv run pytest --mac <your-mac>
  ```
- **CLI:**
  ```sh
  uv run dmd --help
  uv run dmd-display --help
  uv run dmd-animation --help
  ```

## Boundaries

- `dmd/hal/ble.py`: modify with care. BLE transport is flaky; retry logic is load-bearing.
- Never commit secrets / tokens / private keys.
- No GUI frameworks.

## Protocol Essentials

- BLE GATT (not RFCOMM). Service UUID: `000000fa-0000-1000-8000-00805f9b34fb`.
- Write char: `0000fa02-...`. Notify char: `0000fa03-...`.
- Control packets: little-endian `[length_lo, length_hi, cmd_lo, cmd_hi, ...payload]`.
- Static images: PNG bytes, 9-byte header per 4096-byte chunk, write-without-response.
- Animated GIFs: native upload, 16-byte header (type `01 00`, CRC32), write-with-response per chunk.
- MTU: 517 bytes observed. MAX_WRITE_SIZE = 512 bytes.
- GIF must encode `loop=N` + `disposal=2` (no ghosting).
- Persistent multi-GIF rotation: byte 15 of 9-byte GIF chunk header = `slot_index` (0–254).
  Same slot_index = overwrite. Different = append.

## Public API

`Display` is the single entry point. Color correction auto-loads.

### Volatile Display (show now, no persist)

```python
from dmd import Display, make_playlist_gif

async with Display("<mac>") as d:
    await d.set_brightness(80)
    await d.show_image("photo.png")
    await d.show_gif_now("anim.gif")           # loops until reboot/power-off
    await d.show_gif_bytes(gif_bytes)
    await d.show_frames([img1, img2], fps=10)
    await d.show_playlist(["a.gif", "b.gif"], loops_per_clip=3)
    await d.show_clock()
    await d.power_on() / d.power_off()

# Offline helper (no BLE)
gif_bytes = make_playlist_gif(["a.gif", "b.gif"], loops_per_clip=3)
```

**Critical:** `show_gif_now()` and CLI `display gif` do NOT save to rotation. Volatile only.

### Persistent Rotation (survives reboot)

```python
await d.save_gif_to_rotation("anim1.gif", slot=1)   # slot_index=0x00
await d.save_gif_to_rotation("anim2.gif", slot=2)   # slot_index=0x01
await d.save_gif_to_rotation("anim3.gif", slot=3)   # slot_index=0x02

await d.memory_show(3)      # Switch to mode 3 (GIF rotation)
await d.memory_list()       # → [1, 2, 3] (always 3 modes)
await d.memory_clear(slot=1)
await d.memory_clear_all()
```

Each `save_to_memory(slot=N)` assigns `slot_index = N-1` (0-based).

## Color Correction

Display has non-linear LED response. `ColorCorrection.idm_calibrated()` applies per-channel
power-law correction. Auto-applied by `Display`. Values in `dmd/protocol/color.py`.

Model: `sent = 255 * (target / (255*gain))^(1/gamma)` per channel.
