"""On-screen phone setup checklist state derived from ADB device status."""

from __future__ import annotations

from dataclasses import dataclass

from .models import DeviceInfo


BRAND_PATHS = {
    "Pixel / stock Android": [
        "Settings > About phone > Build number (tap 7 times).",
        "Settings > System > Developer options > USB debugging.",
    ],
    "Samsung": [
        "Settings > About phone > Software information > Build number (tap 7 times).",
        "Settings > Developer options > USB debugging.",
        "If USB debugging will not stay on: Settings > Security and privacy > Auto Blocker, turn it off (or turn off Block commands by USB cable), then enable USB debugging again.",
    ],
    "Motorola": [
        "Settings > About phone > Build number (tap 7 times). Some models use About phone > Device identifiers > Build number.",
        "Settings > System > Developer options > USB debugging.",
    ],
    "OnePlus / OPPO": [
        "Settings > About device > Version > Build number (tap 7 times).",
        "Settings > Additional settings or System & updates > Developer options > USB debugging.",
    ],
}


@dataclass
class ChecklistStep:
    key: str
    title: str
    detail: str
    done: bool


def evaluate_checklist(devices: list[DeviceInfo], selected_serial: str | None = None) -> list[ChecklistStep]:
    chosen = None
    if selected_serial:
        chosen = next((d for d in devices if d.serial == selected_serial), None)
    if chosen is None and devices:
        ready = [d for d in devices if d.state == "device"]
        chosen = ready[0] if ready else devices[0]

    seen = chosen is not None
    unauthorized = bool(chosen and chosen.state in {"unauthorized", "authorizing"})
    ready = bool(chosen and chosen.state == "device")
    offline = bool(chosen and chosen.state == "offline")

    # Cable + some USB handshake is visible as soon as ADB lists the phone.
    cable = seen
    # Developer options and USB debugging must be on for ADB to report unauthorized or device.
    debugging = unauthorized or ready
    allow = ready
    # Unlock cannot be queried before authorization; treat a visible ADB device as unlocked enough
    # for the RSA prompt, and confirm when authorized.
    unlocked = seen and not offline

    return [
        ChecklistStep(
            "unlock",
            "Unlock the phone",
            "Wake the phone and unlock the screen so the USB debugging prompt can appear.",
            unlocked or ready,
        ),
        ChecklistStep(
            "developer",
            "Turn on Developer options",
            "Open Settings > About phone and tap Build number 7 times. Use the brand notes if the menu path is different.",
            debugging,
        ),
        ChecklistStep(
            "debugging",
            "Turn on USB debugging",
            "In Developer options, turn on USB debugging. On Samsung, turn off Auto Blocker if it blocks USB commands.",
            debugging,
        ),
        ChecklistStep(
            "cable",
            "Connect a data-capable USB cable",
            "Plug the phone into this PC. If it is not detected, set USB mode to File transfer and try another cable or port.",
            cable,
        ),
        ChecklistStep(
            "allow",
            "Tap Allow on the USB debugging prompt",
            "On the phone, check Always allow from this computer, then tap Allow.",
            allow,
        ),
    ]


def checklist_complete(steps: list[ChecklistStep]) -> bool:
    return all(step.done for step in steps)
