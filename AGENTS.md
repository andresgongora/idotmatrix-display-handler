# AGENTS.md — idotmatrix-display-handler

## Purpose

Python library + CLI for controlling iDotMatrix / IDM-* BLE pixel displays.
Target device family: iDotMatrix (Shenzhen Heaton Technology Co., Ltd.), model IDM-*
Goal: terminal-driven control — power, brightness, text, images, GIFs. No GUI.

Pass your device MAC at runtime: `Display("<your-mac>")` or `--mac <your-mac>`.

## Protocol Summary

- BLE GATT, not RFCOMM
- Service UUID: `000000fa-0000-1000-8000-00805f9b34fb`
- Write char: `0000fa02-0000-1000-8000-00805f9b34fb`
- Notify char: `0000fa03-0000-1000-8000-00805f9b34fb`
- Control packets: little-endian `[length_lo, length_hi, cmd_lo, cmd_hi, ...payload]`
- Static images: PNG bytes with 9-byte header per 4096-byte chunk, write-without-response
- Animated GIFs: native upload, 16-byte header (type `01 00`, CRC32), write-with-response per chunk

## Code Conventions

- Python 3.13+, uv only (no pip, no poetry)
- `uv run python <script>` for all execution
- Async throughout (bleak is async)
- `bleak` for BLE, `Pillow` for images
- No GUI frameworks

## Public API

`Display` is the single entry point. Color correction auto-loads; no manual calibration needed.

### Volatile Display (show now, no persist, not rotation)

```python
from dmd import Display, make_playlist_gif

async with Display("<mac>") as d:
    await d.set_brightness(80)
    await d.show_image("photo.png")       # static PNG
    await d.show_gif_now("anim.gif")      # native GIF, loops forever until reboot/power-off
    await d.show_gif_bytes(gif_bytes)     # same volatile path, from bytes already in memory
    await d.show_frames([img1, img2], fps=10)  # PIL images → GIF → device
    await d.show_playlist(["a.gif", "b.gif", "c.gif"], loops_per_clip=3)
                                          # compound GIF playlist, loops forever
    await d.show_clock()
    await d.power_on() / d.power_off()

# Playlist helper (offline — no BLE needed)
gif_bytes = make_playlist_gif(["a.gif", "b.gif"], loops_per_clip=3)
```

### Persistent Rotation (survives reboot)

```python
# Save GIF to flash rotation (creates button-cycled rotation entry)
await d.save_gif_to_rotation("anim1.gif", slot=1)   # slot_index=0x00
await d.save_gif_to_rotation("anim2.gif", slot=2)   # slot_index=0x01
await d.save_gif_to_rotation("anim3.gif", slot=3)   # slot_index=0x02
# Device button now cycles all three GIFs. Each survives reboot.

await d.memory_show(3)      # Switch display to mode 3 (GIF rotation)
await d.memory_list()       # → [1, 2, 3] (always 3 modes; doesn't reflect GIF count)
await d.memory_clear(slot=1)     # Erase slot 1's GIF
await d.memory_clear_all()       # Erase all persistent GIFs
```

**Critical:** `show_gif_now()` and CLI `display gif` do **not** save to rotation. Volatile only.

Device always reports 3 modes [1, 2, 3]. Mode 3 = GIF rotation. Multiple GIFs inside mode 3 use unique slot_index bytes (0–N).
Each `save_to_memory(slot=N)` assigns `slot_index = N-1` (0-based).

### Queries

```python
count = await d.count_memory_slots()  # → 3 (always 3 modes, not GIF count)
slots = await d.list_memory_slots()   # → [1, 2, 3] (always 3 modes)
```

## Project Structure

```
dmd/
  __init__.py      Exports Display, make_playlist_gif
  display.py       High-level API (volatile + persistent memory ops)
  hal/
    ble.py         BLE transport — connect, write, notify, scan, count_slots
  protocol/
    framing.py     packet() builder — [len cmd payload]
    commands.py    Control commands: power, brightness, clock, pixel, modes, erase, program_mode
    pipeline.py    Composable image transform stages (Stage, FrameSeq, all primitives)
    image.py       Static image: load_png, pil_to_png, build_image_payload (delegates to pipeline)
    gif.py         Animated GIF: load_gif, frames_to_gif, build_gif_chunks, make_playlist_gif (delegates to pipeline)
    color.py       Per-channel power-law color correction (auto-applied)
dmd/cli/           Typer CLI package
  app.py           Root app: `dmd`
  common/          Shared CLI helpers
  display/         Device-control namespace + services
  animation/       Media-prep namespace + services
tests/
  unit/            Pure logic, no hardware
  integration/     Requires --mac flag
doc/               Protocol reference, architecture, ADRs, design decisions
assets/            Test/calibration images only (no copyrighted media)
spikes/            Local-only: research, experiments, RE artifacts (gitignored)
```

## Pipeline

`protocol/pipeline.py` provides composable image transformation stages.
All stages operate on `FrameSeq = list[tuple[PIL.Image, duration_ms]]`.

Chain stages with `|`:

```python
from dmd.protocol.pipeline import (
    Stage, load_image, load_frames, resize, encode_png, encode_gif,
    make_correct_stage, override_fps, image_pipeline, gif_pipeline,
)

# Still image: path → 32×32 PNG bytes
png = (Stage(load_image) | resize_stage | encode_png_stage)(path)

# Animated GIF: path → GIF bytes
gif = gif_pipeline(correction=cc, fps=10.0)(path)

# Custom chain
pipe = Stage(load_frames) | resize_stage | make_correct_stage(cc) | encode_gif_stage
gif_bytes = pipe("anim.gif")
```

Built-in stages: `load_image`, `load_frames`, `resize` / `resize_stage`,
`make_correct_stage(cc)`, `override_fps(fps)`, `encode_gif` / `encode_gif_stage`,
`encode_png` / `encode_png_stage`.

Pre-built pipelines: `image_pipeline(correction)` → PNG bytes,
`gif_pipeline(correction, fps, loops)` → GIF bytes.

## Key Files

- `dmd/display.py` — **start here** for new features
- `dmd/protocol/pipeline.py` — **start here** for new transforms
- `dmd/hal/ble.py` — BLE transport (modify with care)
- `dmd/protocol/commands.py` — add new command packets here
- `dmd/protocol/gif.py` — GIF upload protocol
- `dmd/protocol/image.py` — static image upload protocol
- `dmd/cli/display/app.py` — Typer display namespace (device control only)
- `dmd/cli/display/services/` — reusable display command logic
- `dmd/cli/animation/app.py` — Typer animation namespace (artifact build only)
- `dmd/cli/animation/services/` — reusable animation/media logic
- `dmd/tools/` — tracked operator scripts (calibration, persistence replay)

## Adding New Features

1. Transform: add stage function/factory in `protocol/pipeline.py`
2. Protocol: add packet builder in `protocol/commands.py` (or new `protocol/<feature>.py`)
3. API: add method to `display.py`
4. Tests: add unit tests in `tests/unit/`
5. CLI: add command under `dmd/cli/display/` or `dmd/cli/animation/`, not mixed

## Test Strategy

- Unit tests: pure functions, no BLE. Fast, always run.
- Integration tests: require `--mac <addr>` flag. Marked `@pytest.mark.integration`.
- Run unit only: `uv run pytest tests/unit/`
- Run all: `uv run pytest --mac <your-mac>`

## Docs

- `doc/protocol.md` — full BLE protocol reference (packet formats, ACKs, GIF vs PNG)
- `doc/architecture.md` — module boundaries, data flow, design decisions
- `doc/decisions/` — ADRs for major choices

## References

- Open-source RE: https://github.com/derkalle4/python3-idotmatrix-library
- Protocol RE: https://github.com/8none1/idotmatrix
- iPixel Color docs: https://github.com/cagcoach/ha-ipixel-color
- Homey port (JS): https://github.com/fbnlrz/homeyidotmatrix
- Active fork (best Java APK RE): https://github.com/markusressel/idotmatrix-api-client

## Protocol Notes

- Device connection is flaky; retry logic is in `hal/ble.py`
- bleak v3 on Linux: device must appear in BLE scan cache OR be known to BlueZ D-Bus.
  `BLEDisplay.connect()` handles this automatically (checks D-Bus cache, scans if needed)
- Service UUID is `000000fa-...` NOT `0000fa00-...` (leading zeros differ)
- MTU: 517 bytes observed. MAX_WRITE_SIZE set to 512 bytes (safe margin)
- Static image upload: write-without-response, stream all bytes, wait single ACK at end
- GIF upload: write-without-response per BLE slice, wait ACK per 4096-byte chunk
- Final GIF ACK: `05 00 01 00 03` = transfer complete, device starts looping
- Secondary service `0000ae00-...`: `ae01` (write-only) = content ID query; `ae02` (notify) = content hash on button press. No GIF download path.
- Display is 32×32 pixels
- GIF must encode `loop=N` + `disposal=2` (no ghosting) for persistent display
- Persistent multi-GIF rotation: byte 15 of 9-byte GIF chunk header = `slot_index` (0–254).
  Same slot_index → overwrite. Different slot_index → append to rotation.
- `0x0104` mode values: `01`=enter image mode, `00`=exit
- Device reports 3 items from `memory_list()` — these are **3 display modes**, NOT GIF count
  - Mode 1 = clock or static image (built-in)
  - Mode 2 = static image or animation (built-in)
  - Mode 3 = GIF rotation (where persistent saves live)

## Color Correction

Display has strongly non-linear LED response. `ColorCorrection.idm_calibrated()` applies
per-channel power-law correction before encoding. Auto-applied by `Display`.

```python
from dmd.protocol.color import ColorCorrection
async with Display(mac, correction=ColorCorrection.idm_calibrated()) as d:
    await d.show_image("photo.png")
```

Model: `sent = 255 * (target / (255*gain))^(1/gamma)` per channel.
Current values are in `dmd/protocol/color.py`.

To re-tune for your device:

```bash
uv run python -m dmd.tools.calibration.send_test --mac <your-mac>
uv run python -m dmd.tools.calibration.tune --b-gain +0.05 --mac <your-mac>
```

Tuning guide:
- Channel too bright → lower its gain
- Channel too dark → raise its gain
- Ramp jumps at low end → raise its gamma
- Ramp compresses at top → lower its gamma
