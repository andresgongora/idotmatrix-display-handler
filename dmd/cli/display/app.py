from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from dmd.cli.common.asyncio import run_async
from dmd.cli.common.console import fail, info, success
from dmd.cli.common.options import CorrectionOption, ExistingPathArg, MacOption
from dmd.cli.display.services import control, media, memory, scan

app = typer.Typer(help="Display control only. Device-facing commands.", no_args_is_help=True)
memory_app = typer.Typer(help="Persistent rotation / flash commands.", no_args_is_help=True)
app.add_typer(memory_app, name="memory")


@app.command("scan")
def scan_command(
    timeout: Annotated[float, typer.Option("--timeout", min=0.1)] = 10.0,
    inspect: Annotated[str | None, typer.Option("--inspect", help="Inspect one device by MAC")] = None,
) -> None:
    devices = run_async(scan.scan_devices(timeout))
    if not devices:
        fail("No BLE devices found.")
    for device in devices:
        marker = "  <-- IDM" if device.name.startswith("IDM") else ""
        info(f"{device.address}  {device.name}{marker}")
    if inspect:
        info("")
        info(f"Inspect {inspect}")
        for service in run_async(scan.inspect_device(inspect)):
            info(f"[service] {service.uuid}  ({service.description})")
            for char in service.characteristics:
                info(f"  [char] {char.uuid}  [{', '.join(char.properties)}]")


@app.command("power")
def power_command(mac: MacOption, state: Annotated[str, typer.Argument(help="on|off")]) -> None:
    if state not in {"on", "off"}:
        fail("State must be 'on' or 'off'.")
    run_async(control.power(mac, state))
    success(f"Power {state}.")


@app.command("brightness")
def brightness_command(mac: MacOption, level: Annotated[int, typer.Argument(min=0, max=100)]) -> None:
    run_async(control.brightness(mac, level))
    success(f"Brightness {level}.")


@app.command("clock")
def clock_command(
    mac: MacOption,
    style: Annotated[int, typer.Option("--style", min=0, max=7)] = 0,
    show_date: Annotated[bool, typer.Option("--date/--no-date")] = True,
    hour24: Annotated[bool, typer.Option("--24h/--12h")] = True,
    red: Annotated[int, typer.Option("--red", min=0, max=255)] = 255,
    green: Annotated[int, typer.Option("--green", min=0, max=255)] = 255,
    blue: Annotated[int, typer.Option("--blue", min=0, max=255)] = 255,
    sync_time: Annotated[bool, typer.Option("--sync-time/--no-sync-time")] = True,
) -> None:
    run_async(
        control.clock(
            mac,
            style=style,
            show_date=show_date,
            hour24=hour24,
            red=red,
            green=green,
            blue=blue,
            sync_time=sync_time,
        )
    )
    success("Clock shown.")


@app.command("flip")
def flip_command(mac: MacOption, flipped: Annotated[bool, typer.Option("--on/--off")] = True) -> None:
    run_async(control.flip(mac, flipped))
    success(f"Flip {'on' if flipped else 'off'}.")


@app.command("freeze")
def freeze_command(mac: MacOption) -> None:
    run_async(control.freeze(mac))
    success("Freeze toggled.")


@app.command("soft-reset")
def soft_reset_command(mac: MacOption) -> None:
    run_async(control.soft_reset(mac))
    success("Soft reset sent.")


@app.command("factory-reset")
def factory_reset_command(
    mac: MacOption,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm irreversible factory reset")] = False,
) -> None:
    if not yes:
        fail("Refusing factory reset without --yes.")
    run_async(control.factory_reset(mac))
    success("Factory reset sent.")


@app.command("color")
def color_command(
    mac: MacOption,
    red: Annotated[int, typer.Argument(min=0, max=255)],
    green: Annotated[int, typer.Argument(min=0, max=255)],
    blue: Annotated[int, typer.Argument(min=0, max=255)],
) -> None:
    run_async(control.fullscreen_color(mac, red, green, blue))
    success(f"Color {red},{green},{blue}.")


@app.command("image")
def image_command(mac: MacOption, path: ExistingPathArg, correction: CorrectionOption = True) -> None:
    run_async(media.show_image(mac, path, correction=correction))
    success(f"Image shown: {path}")


@app.command("gif", help="Show GIF now. Volatile preview only; not saved to persistent rotation.")
def gif_command(
    mac: MacOption,
    path: ExistingPathArg,
    fps: Annotated[float | None, typer.Option("--fps", min=0.1)] = None,
    correction: CorrectionOption = True,
) -> None:
    run_async(media.show_gif(mac, path, fps=fps, correction=correction))
    success(f"GIF shown now (volatile, not rotation): {path}")


@memory_app.command("save", help="Save GIF to persistent rotation entry. Survives reboot.")
def memory_save_command(
    mac: MacOption,
    path: ExistingPathArg,
    slot: Annotated[
        int,
        typer.Option(
            "--slot",
            min=1,
            max=100,
            help="Persistent rotation entry. Use unique values 1, 2, 3... to append entries.",
        ),
    ],
    fps: Annotated[float | None, typer.Option("--fps", min=0.1)] = None,
    loops: Annotated[int, typer.Option("--loops", min=1)] = 3,
) -> None:
    run_async(memory.save(mac, path, slot, fps=fps, loops=loops))
    success(f"Saved to persistent rotation slot {slot}: {path}")


@memory_app.command("show", help="Switch device display mode. Use 3 for GIF rotation mode.")
def memory_show_command(mac: MacOption, slot: Annotated[int, typer.Argument(min=1, max=100)]) -> None:
    run_async(memory.show(mac, slot))
    success(f"Showing slot {slot}.")


@memory_app.command("list")
def memory_list_command(mac: MacOption) -> None:
    slots = run_async(memory.list_slots(mac))
    if not slots:
        info("No populated slots.")
        return
    for slot in slots:
        info(str(slot))


@memory_app.command("clear")
def memory_clear_command(mac: MacOption, slot: Annotated[int, typer.Argument(min=1, max=100)]) -> None:
    run_async(memory.clear(mac, slot))
    success(f"Cleared slot {slot}.")


@memory_app.command("clear-all")
def memory_clear_all_command(
    mac: MacOption,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm erase all")] = False,
) -> None:
    if not yes:
        fail("Refusing erase-all without --yes.")
    run_async(memory.clear_all(mac))
    success("Cleared all slots.")
