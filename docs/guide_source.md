# Android Adware Scanner — Step-by-step guide

Version 1.0.0

This guide is written for a repair technician and is also clear enough to walk a customer through the same steps.

## What this tool does

Android Adware Scanner is a portable Windows program. You run it from a USB stick on a bench PC. It talks to a customer's Android phone over a USB cable using Google's official ADB tools, which are bundled inside the program.

It can:

- Detect the phone and show manufacturer, model, Android version, and serial number.
- Scan every user-installed (third-party) app.
- Score each app for adware, pop-up, and ad-injecting behavior, with a plain-language reason for every flag.
- Let you choose which flagged apps to remove, force-stop, or strip of overlay permission.
- Save an HTML and text report you can give the customer.

## What this tool does not do

- It does not install anything on the phone. No root and no companion app are required.
- It does not install the scanner itself on the PC. The program is portable.
- It does not replace a full antivirus product, and it cannot see ads that come only from a website in the browser.
- It does not unlock a phone, bypass a PIN, or change the customer's accounts.
- Heuristic scoring can flag a legitimate app that uses overlay or accessibility for a real purpose. Always read the reasons before removing anything.

## PC setup (the program does this for you)

On launch, the program checks that bundled ADB works and that Windows has the official USB drivers phones need:

- Google USB Driver for Pixel and many generic ADB devices
- Samsung Android USB Driver for Galaxy phones
- Motorola USB driver for Motorola phones

There is no official universal ADB driver from Google that covers every brand. OnePlus no longer publishes a stable standalone driver download; most OnePlus/OPPO phones work after the Google driver and Windows Update. If a OnePlus phone still does not appear, install the driver from the phone's virtual CD drive.

If a driver is missing, the program shows what is missing, downloads it from the official vendor site, checks the download, and asks Windows for permission (UAC) only for the driver install. Then it closes and reopens so the new driver is picked up. You can skip driver install if this PC already talks to the phones you service.

Use **Check / Install PC prerequisites** in the program at any time to run the same check again.

Manual driver install is only a fallback if automatic install fails. See Troubleshooting.

## On-screen setup checklist

If no authorized phone is connected, the program shows a short checklist instead of scan results:

1. Unlock the phone.
2. Turn on Developer options (tap Build number 7 times). Brand notes cover Samsung, Pixel, Motorola, and OnePlus/OPPO.
3. Turn on USB debugging. On Samsung, turn off Auto Blocker if it blocks USB commands.
4. Plug in with a data-capable USB cable. Set USB mode to File transfer if asked.
5. Tap Allow on the "Allow USB debugging?" prompt. Check "Always allow from this computer".

Each step gets a check mark. The program ticks steps automatically when it can detect them:

- Phone listed as `unauthorized`: cable and USB debugging are on, but Allow is still needed.
- Phone listed as `device`: everything is ready.

The program checks the connection every couple of seconds while the checklist is showing. **Scan Phone** stays disabled until a phone is authorized. When the phone becomes ready, the scan starts automatically unless you turn auto-scan off.

**Open full PDF guide** opens this document.

If a phone is already connected and authorized when the program starts, the checklist is skipped and the scan starts automatically.

## Enable Developer options and USB debugging

Unlock the phone first. You may be asked for the PIN.

### Pixel / stock Android

1. Open **Settings > About phone**.
2. Tap **Build number** 7 times until you see "You are now a developer".
3. Go back to **Settings > System > Developer options**.
4. Turn on **USB debugging** and confirm.

### Samsung One UI

1. Open **Settings > About phone > Software information**.
2. Tap **Build number** 7 times.
3. Go back to **Settings > Developer options**.
4. Turn on **USB debugging**.
5. If USB debugging is greyed out or turns itself off, open **Settings > Security and privacy > Auto Blocker**. Turn Auto Blocker off, or turn off **Block commands by USB cable** if that switch is shown. If **Maximum restrictions** is on, turn that off too. Then enable USB debugging again.

### Motorola

1. Open **Settings > About phone**. On some models, open **About phone > Device identifiers**.
2. Tap **Build number** 7 times.
3. Open **Settings > System > Developer options**.
4. Turn on **USB debugging**.

### OnePlus / OPPO

1. Open **Settings > About device > Version**.
2. Tap **Build number** 7 times.
3. Open **Settings > Additional settings** or **System & updates > Developer options**.
4. Turn on **USB debugging**.

## Cable, USB mode, and the Allow prompt

1. Use a USB cable that can carry data. Charge-only cables will not work.
2. Plug the phone into the bench PC. Prefer a USB port on the PC itself, not an unpowered hub.
3. Unlock the phone.
4. If the phone is not detected, pull down the USB notification and set the mode to **File transfer** / **MTP**.
5. When the phone asks **Allow USB debugging?**, check **Always allow from this computer**, then tap **Allow**.

If the prompt never appears: unplug, open Developer options, tap **Revoke USB debugging authorizations**, then reconnect.

## Run the scan

1. Start `AndroidAdwareScanner.exe`. It can be started from any folder, including a USB stick. A toolkit launcher may pass `--launched-from-toolkit`.
2. Complete the PC prerequisite check if it appears.
3. Complete the phone checklist if it appears.
4. Confirm the header shows manufacturer, model, Android version, and serial.
5. If more than one phone is connected, pick the customer device from the list.
6. Press **Scan Phone** if auto-scan is off.

The program lists only user-installed apps. System and OEM core apps are not treated as adware.

## Read the risk levels

| Level | Meaning |
| --- | --- |
| High | Strong adware signals, or a match on the known-adware list. Review first. |
| Medium | Several risky permissions or a sideloaded app with suspicious roles. |
| Low | One or two weaker signals, such as a recent install or boot permission. |
| Clean | No meaningful adware indicators, or a trusted Google/OEM/Play app. |

Reasons can include:

- Install source: Play Store, Galaxy Store, other store, or sideloaded / unknown.
- Draw over other apps (overlay), which pop-up ads commonly use.
- Accessibility service enabled.
- Device admin active.
- Notification listener, usage access, install-other-apps, start-at-boot.
- Hidden from the launcher (no icon).
- Default launcher or browser hijack.
- VPN service or battery-optimization exemption.
- Recent install or update (highlighted).
- Match against the known-adware list, with the public source named.

Select a row to read the reasons. **Open details** shows permissions and dates.

## Remove apps

1. Check the apps you want to remove. High and Medium apps are checked by default.
2. Press **Remove selected** and confirm.
3. For each app the program will:
   - Turn off device admin if needed.
   - Turn off that app's accessibility service if needed.
   - Try a normal uninstall.
   - If that fails, try uninstall for user 0.
4. The result for each app is shown as success or failure.

Softer options:

- **Force stop** stops the app without removing it.
- **Revoke overlay permission** stops the app from drawing over other apps.
- **Disable if uninstall fails** disables the app for the main user.

If a package looks system-critical, the program shows an extra warning. Do not remove Google Play services, Settings, or the phone dialer.

## If an app will not uninstall

1. Device admin: the program tries to remove admin first. If it cannot, open **Settings > Security > Device admin apps** (wording varies) and turn the app off, then scan again.
2. Disabled or hidden: look in **Settings > Apps > See all apps**, including disabled apps.
3. Safe Mode: restart the phone into Safe Mode, uninstall the app on the phone, then reboot normally.
4. If uninstall still fails, use **Disable if uninstall fails**.

## Save the report

Press **Save report**. The program writes an HTML report and a plain-text report. Give the customer the HTML report. It includes date and time, device information, findings, and what was removed. Branding is generic.

## Turn debugging off before returning the phone

Press **End session**. The program reminds you to:

1. Turn USB debugging off.
2. Turn Developer options off.
3. On Samsung, turn Auto Blocker back on if you turned it off.

You can also let the program disconnect ADB from the PC.

## Refresh and updates

**Refresh** downloads the latest known-adware list from the online update server and checks for a newer program release. If a newer release exists, the program downloads it, replaces itself, and reopens automatically.

If the online update server cannot be reached, the program uses the bundled list.

## Troubleshooting

| Problem | What to try |
| --- | --- |
| No phone detected | Unlock the phone, use a data cable, try another port, set USB mode to File transfer. |
| Phone shows unauthorized | Unlock and tap Allow on the USB debugging prompt. |
| Phone shows offline | Unlock, change cable or port, press Refresh. |
| USB debugging will not stay on (Samsung) | Turn off Auto Blocker / Block commands by USB cable, then enable USB debugging again. |
| Windows does not recognize the phone | Use **Check / Install PC prerequisites**. If that fails, install the official Google, Samsung, or Motorola driver manually. |
| OnePlus / OPPO not detected | Confirm USB debugging and File transfer. If needed, install the driver from the phone's virtual CD drive. |
| More than one phone | Pick the customer device from the list. |
| Scan hangs or times out | Unplug, unlock, reconnect, press Refresh. The program times out instead of waiting forever. |
| App will not uninstall | Remove device admin, try Disable, or use Safe Mode. |
| Update check fails | The PC may be offline. The current version still works. |
| Driver install asks for permission | Approve the Windows UAC prompt. Only the driver install needs administrator rights. |

## Manual driver fallback

Use this only if automatic install fails.

1. Google USB Driver: download from https://developer.android.com/studio/run/win-usb (current package `usb_driver_r13-windows.zip`). Extract it and install `android_winusb.inf` with Device Manager or `pnputil /add-driver android_winusb.inf /install`.
2. Samsung Android USB Driver: download from https://developer.samsung.com/android-usb-driver and run the installer.
3. Motorola USB driver: download from https://en-us.support.motorola.com/app/usb-drivers/.

Do not use unofficial "universal ADB driver" packs.
