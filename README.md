# idotmatrix-display-handler

Python library and CLI for controlling iDotMatrix BLE pixel displays over Bluetooth.

Built for terminal-driven scripting. No GUI, no cloud, no app required.

Parts of this were written with AI assistance.

## Device

- Brand: iDotMatrix / IDM-* (Shenzhen Heaton Technology Co., Ltd.)
- Protocol: BLE GATT
- Display: 32x32 pixels

## Requirements

- [uv](https://docs.astral.sh/uv/) (Python package manager)
- Linux with BlueZ (tested), macOS should work
- Python 3.13+

## Install

```bash
git clone https://github.com/andresgongora/idotmatrix-display-handler.git
cd idotmatrix-display-handler
uv sync
```

Find your device MAC first:

```bash
uv run dmd display scan
```

## Usage

Two namespaces, strict split:

- `dmd display ...` controls the device over BLE
- `dmd animation ...` builds media artifacts without touching the device

```bash
uv run dmd --help
uv run dmd display --help
uv run dmd animation --help
```

### Device control

```bash
# Power and brightness
uv run dmd display power --mac <your-mac> on
uv run dmd display brightness --mac <your-mac> 80
uv run dmd display clock --mac <your-mac>

# Show media (volatile: lost on reboot)
uv run dmd display image --mac <your-mac> photo.png
uv run dmd display gif --mac <your-mac> anim.gif

# Persistent rotation (survives reboot, button-cycled)
uv run dmd display memory save --mac <your-mac> anim.gif --slot 1
uv run dmd display memory save --mac <your-mac> other.gif --slot 2
uv run dmd display memory show --mac <your-mac> 3
uv run dmd display memory list --mac <your-mac>
uv run dmd display memory clear --mac <your-mac> 1
```

### Media prep

Animation commands build artifacts only; no BLE involved.

```bash
# Resize to 32x32
uv run dmd animation resize source.png --out display-ready.png

# Build a GIF from loose frames
uv run dmd animation gif build frame1.png frame2.png --out walk.gif --fps 10

# Build a compound playlist GIF
uv run dmd animation playlist build a.gif b.gif c.gif --out playlist.gif --loops 3

# Inspect media
uv run dmd animation inspect playlist.gif
```

Apply device color correction without sending to device:

```bash
uv run python -m dmd.tools.calibration.correct_gif walk.gif --out walk.corrected.gif
```

### Python API

```python
import asyncio
from dmd import Display

async def main():
    async with Display("<your-mac>") as d:
        await d.set_brightness(80)
        await d.show_image("photo.png")
        await d.show_gif_now("anim.gif")
        await d.save_gif_to_rotation("anim.gif", slot=1)

asyncio.run(main())
```

Color correction is applied automatically. See `dmd/protocol/color.py` to tune it for your unit.

## Device MAC

Pass `--mac` on every CLI call, or set the `DMD_MAC` environment variable. Copy `local.env.example` to `local.env` and fill in your MAC; `local.env` is gitignored.

```bash
cp local.env.example local.env
# edit local.env, then:
source local.env
uv run dmd display brightness on
```

## Project layout

```
dmd/                 core library
  display.py         high-level API (volatile + persistent)
  hal/ble.py         BLE transport
  protocol/          packet builders, image/GIF encode, pipeline, color correction
  cli/display/       device-control commands
  cli/animation/     media-prep commands
  tools/             calibration and operator scripts
tests/
  unit/              fast, no hardware
  integration/       require --mac flag
assets/calibration/  test ramp images (no third-party IP)
doc/                 protocol reference, architecture, ADRs
```

## Tests

```bash
uv run pytest tests/unit/
uv run pytest tests/integration/ --mac <your-mac>
```

## Color correction

The display has a non-linear LED response. The library ships calibration values that work well on tested units. If colors look off on yours, the tuning tools are in `dmd/tools/calibration/`.

```bash
uv run python -m dmd.tools.calibration.send_test --mac <your-mac>
uv run python -m dmd.tools.calibration.tune --b-gain +0.05 --mac <your-mac>
```

## Protocol references

Reverse-engineering work by others that informed this library:

- https://github.com/derkalle4/python3-idotmatrix-library
- https://github.com/8none1/idotmatrix
- https://github.com/markusressel/idotmatrix-api-client
- https://github.com/cagcoach/ha-ipixel-color
- https://github.com/fbnlrz/homeyidotmatrix

## License

MIT. See [LICENSE](LICENSE).
