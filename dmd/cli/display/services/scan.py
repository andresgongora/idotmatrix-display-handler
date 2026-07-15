from __future__ import annotations

from dataclasses import dataclass

from bleak import BleakClient, BleakScanner


@dataclass(slots=True)
class DeviceInfo:
    address: str
    name: str


@dataclass(slots=True)
class CharacteristicInfo:
    uuid: str
    properties: list[str]


@dataclass(slots=True)
class ServiceInfo:
    uuid: str
    description: str
    characteristics: list[CharacteristicInfo]


async def scan_devices(timeout: float) -> list[DeviceInfo]:
    devices = await BleakScanner.discover(timeout=timeout)
    return [
        DeviceInfo(address=device.address, name=device.name or "Unknown")
        for device in sorted(devices, key=lambda item: item.name or "")
    ]


async def inspect_device(mac: str) -> list[ServiceInfo]:
    async with BleakClient(mac, timeout=15.0) as client:
        services: list[ServiceInfo] = []
        for service in client.services:
            characteristics = [
                CharacteristicInfo(uuid=char.uuid, properties=list(char.properties))
                for char in service.characteristics
            ]
            services.append(
                ServiceInfo(
                    uuid=service.uuid,
                    description=service.description,
                    characteristics=characteristics,
                )
            )
        return services
