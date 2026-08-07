# idotmatrix-display-handler

[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](https://www.python.org/downloads/)
[![AGENTS.md](https://img.shields.io/badge/AGENTS.md-compatible-blue)](https://github.com/andresgongora/idotmatrix-display-handler/blob/main/AGENTS.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Buy Me A Coffee](https://img.shields.io/badge/Buy_Me_A_Coffee-tip-yellow)](https://buymeacoffee.com/andresgongora)

Python library and CLI for controlling iDotMatrix BLE pixel displays. Terminal-driven, no GUI, no cloud.

<!------------------------------------------------------------------------------------------------->
## Install
<!------------------------------------------------------------------------------------------------->

```bash
git clone https://github.com/andresgongora/idotmatrix-display-handler.git
cd idotmatrix-display-handler
uv sync
```

Find your device MAC:

```bash
uv run dmd display scan
```

<!------------------------------------------------------------------------------------------------->
## Usage
<!------------------------------------------------------------------------------------------------->

Two command namespaces:

- `dmd display ...` controls the device over BLE
- `dmd animation ...` builds media artifacts without touching the device

### Device control

```bash
uv run dmd display power --mac <your-mac> on
uv run dmd display brightness --mac <your-mac> 80
uv run dmd display clock --mac <your-mac>

# Volatile display (lost on reboot)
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

```bash
uv run dmd animation resize source.png --out display-ready.png
uv run dmd animation gif build frame1.png frame2.png --out walk.gif --fps 10
uv run dmd animation playlist build a.gif b.gif c.gif --out playlist.gif --loops 3
uv run dmd animation inspect playlist.gif
```

Apply color correction without sending to device:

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

Color correction auto-applied. See `dmd/protocol/color.py` to tune for your unit.

<!------------------------------------------------------------------------------------------------->
## Configuration
<!------------------------------------------------------------------------------------------------->

Pass `--mac` on every CLI call, or set `DMD_MAC` environment variable:

```bash
cp local.env.example local.env
# edit local.env, then:
source local.env
uv run dmd display brightness on
```

`local.env` is gitignored.

<!------------------------------------------------------------------------------------------------->
## Donations
<!------------------------------------------------------------------------------------------------->

If you like this project and want to show your support,
[buy me a coffee](https://buymeacoffee.com/andresgongora). Caffeine goes in, code comes out.

<!------------------------------------------------------------------------------------------------->
## License
<!------------------------------------------------------------------------------------------------->

[MIT](./LICENSE)
