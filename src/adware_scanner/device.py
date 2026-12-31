"""Device discovery and property collection."""

from __future__ import annotations

from .adb_client import AdbClient, AdbError
from .models import DeviceInfo
from .parsers import parse_adb_devices
from .progress import tracker


STATE_HELP = {
    "unauthorized": (
        "The phone is connected but has not allowed this computer. "
        "Unlock the phone and tap Allow on the “Allow USB debugging?” prompt. "
        "If the prompt is missing, unplug the cable, revoke USB debugging authorizations "
        "in Developer options, then reconnect."
    ),
    "offline": (
        "The phone is listed as offline. Unlock the screen, set USB mode to File transfer, "
        "try another data-capable cable or USB port, then press Refresh."
    ),
    "authorizing": "Waiting for the phone to finish authorizing this computer. Unlock the phone and tap Allow.",
    "connecting": "ADB is still connecting to the phone. Wait a moment and press Refresh.",
    "no permissions": (
        "Windows can see the phone but the USB driver is missing or incomplete. "
        "Use Check / Install PC prerequisites, then reconnect the phone."
    ),
}


def list_devices(adb: AdbClient) -> list[DeviceInfo]:
    return parse_adb_devices(adb.devices_raw())


def enrich_device(adb: AdbClient, device: DeviceInfo) -> DeviceInfo:
    if device.state != "device":
        return device
    adb.serial = device.serial

    def prop(index: int, name: str) -> str:
        tracker.update("Reading phone information…", 50, 100, index, 5, detail=f"{index}/5 properties read")
        return adb.getprop(name)

    device.manufacturer = prop(0, "ro.product.manufacturer") or device.manufacturer
    device.model = prop(1, "ro.product.model") or device.model
    device.android_version = prop(2, "ro.build.version.release")
    device.sdk = prop(3, "ro.build.version.sdk")
    serial_prop = prop(4, "ro.serialno") or adb.getprop("ro.boot.serialno")
    if serial_prop:
        device.serial = device.serial or serial_prop
    tracker.update("Phone information read", 50, 100, 5, 5, detail="5/5 properties read")
    return device


def connection_message(devices: list[DeviceInfo]) -> str:
    if not devices:
        return (
            "No phone connected. Connect a data-capable USB cable, unlock the phone, "
            "turn on USB debugging, and set USB mode to File transfer if needed."
        )
    if len(devices) == 1:
        device = devices[0]
        if device.state == "device":
            return f"Connected: {device.display_name}"
        return STATE_HELP.get(device.state, f"Device {device.serial} is {device.state}.")
    ready = [d for d in devices if d.state == "device"]
    if len(ready) > 1:
        return "More than one phone is connected. Choose the customer device from the list."
    if ready:
        return f"Connected: {ready[0].display_name}. Other USB devices are also listed."
    states = ", ".join(f"{d.serial} ({d.state})" for d in devices)
    return f"Phones found but none are ready: {states}."


def require_ready_device(adb: AdbClient, serial: str | None = None) -> DeviceInfo:
    devices = list_devices(adb)
    if not devices:
        raise AdbError(connection_message(devices))
    chosen: DeviceInfo | None = None
    if serial:
        chosen = next((d for d in devices if d.serial == serial), None)
        if chosen is None:
            raise AdbError(f"Selected device {serial} is no longer connected.")
    else:
        ready = [d for d in devices if d.state == "device"]
        if len(ready) == 1:
            chosen = ready[0]
        elif len(ready) > 1:
            raise AdbError("More than one authorized phone is connected. Select a device first.")
        else:
            chosen = devices[0]
    if chosen.state != "device":
        raise AdbError(STATE_HELP.get(chosen.state, f"Device is {chosen.state}."))
    return enrich_device(adb, chosen)
