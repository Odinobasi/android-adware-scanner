# Android Adware Scanner

Portable Windows tool that a repair technician runs from a USB stick. It connects to a customer's Android phone over USB, scans user-installed apps for adware / pop-up / ad-injecting behavior, and removes the apps the technician selects.

The program is portable: no installer, nothing installed on the phone, no root, and no companion APK. On Windows it can install official USB drivers if the bench PC is missing them.

## Download

1. Open the latest GitHub Release: [https://github.com/Odinobasi/android-adware-scanner/releases](https://github.com/Odinobasi/android-adware-scanner/releases)
2. Download `AndroidAdwareScanner.exe` and `Android-Adware-Scanner-Guide.pdf`.
3. Copy both files to a USB stick or a folder on the bench PC.
4. Run `AndroidAdwareScanner.exe`. It works from any working directory.

The PDF is the step-by-step guide for turning on Developer options, USB debugging, and finishing a customer visit.

## What the phone needs

- Developer options turned on (tap **Build number** 7 times)
- USB debugging turned on
- The **Allow USB debugging?** prompt accepted

On Samsung, Auto Blocker can block USB debugging. Turn it off for the visit, then turn it back on before returning the phone.

## How scoring works

The scanner lists third-party packages only (`pm list packages -3`) and scores each one. Heuristics carry most of the score. A match on the known-adware list forces **High**.

Signals include:

- Install source: Play Store vs sideloaded / unknown / third-party store
- Granted overlay (`SYSTEM_ALERT_WINDOW`)
- Enabled Accessibility service
- Active Device Admin
- Notification listener and usage access
- `REQUEST_INSTALL_PACKAGES` and start-at-boot
- Hidden from the launcher
- Default launcher or browser hijack
- VPN service and battery-optimization exemption
- Recent install or update
- Known-adware / bad-package list match

Risk levels:

| Score | Level |
| --- | --- |
| 60+ or known-bad match | High |
| 35–59 | Medium |
| 15–34 | Low |
| 0–14 | Clean |

Trusted Google / OEM / well-known apps from a trusted installer are whitelisted so core apps do not raise false alarms. A known-bad match always overrides the whitelist.

Every flag includes a human-readable reason. Select a row to read the reasons, then check the apps you want to remove.

## Known-adware list

The list lives in [`data/bad_packages.json`](data/bad_packages.json). Each entry cites a public source. The program downloads a fresh copy from GitHub at startup and when you press **Refresh**. If GitHub is unreachable, it uses the bundled copy.

To update the list:

1. Add or edit entries in `data/bad_packages.json`. Keep a real source URL for every package name. Do not invent names.
2. Commit and push to `main`.
3. Press **Refresh** in the program, or restart it.

The trusted-package whitelist is [`data/whitelist.json`](data/whitelist.json) and is refreshed the same way.

## PC prerequisites

On launch the program checks:

- Bundled ADB (`adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`)
- Google USB Driver
- Samsung Android USB Driver
- Motorola USB driver

If a driver is missing, it can download the official package, verify the checksum (and Authenticode when Samsung rotates a file), install it with a UAC prompt, then relaunch. You can skip driver install. Use **Check / Install PC prerequisites** later if a phone still does not appear.

There is no official universal ADB driver that covers every brand. OnePlus/OPPO usually work after the Google driver; if not, install the driver from the phone's virtual CD drive.

## Updates

On launch and on **Refresh**, the program checks this repository's latest `v*` GitHub Release. If a newer version exists, it can download `AndroidAdwareScanner.exe`, replace itself, and relaunch.

## Cut a release

1. Update `VERSION` in `src/adware_scanner/version.py`.
2. Commit and push to `main`.
3. Tag the commit and push the tag:

```bash
git tag v1.0.1
git push origin v1.0.1
```

The **Release** GitHub Actions workflow builds the portable exe on Windows, generates the PDF, and publishes a GitHub Release with both files attached.

Future changes must keep auto-update working: keep the exe asset name `AndroidAdwareScanner.exe` and publish from `v*` tags.

## Development

```bash
python -m pip install -r requirements.txt
pytest -q
python docs/generate_pdf.py
python -m adware_scanner --demo --skip-prereq
```

`--launched-from-toolkit` is accepted so another launcher can start the program. It is only used for logging and a small on-screen note.

Unit tests use recorded ADB fixtures. They do not need a phone.

## License notes

ADB platform-tools are Google's official binaries, downloaded at build time from `dl.google.com`. USB drivers are downloaded at runtime from Google, Samsung, and Motorola. Do not redistribute unofficial driver packs.
