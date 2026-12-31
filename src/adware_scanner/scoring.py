"""Heuristic adware / pop-up risk scoring with human-readable reasons."""

from __future__ import annotations

from datetime import datetime, timedelta

from .lists import PackageLists
from .models import PackageRecord, ScoreReason, ScoredApp
from .parsers import parse_datetime

PLAY_INSTALLERS = {
    "com.android.vending",
    "com.google.android.feedback",
}
SIDELOAD_INSTALLERS = {
    "",
    "null",
    "unknown",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
    "com.samsung.android.packageinstaller",
    "com.miui.packageinstaller",
    "com.android.shell",
}
THIRD_PARTY_STORES = {
    "com.amazon.venezia",
    "com.sec.android.app.samsungapps",
    "com.huawei.appmarket",
    "com.xiaomi.mipicks",
    "com.oppo.market",
    "com.heytap.market",
    "com.oneplus.backuprestore",
}

HIGH_THRESHOLD = 60
MEDIUM_THRESHOLD = 35
LOW_THRESHOLD = 15
RECENT_DAYS = 14


def risk_for_score(score: int) -> str:
    if score >= HIGH_THRESHOLD:
        return "High"
    if score >= MEDIUM_THRESHOLD:
        return "Medium"
    if score >= LOW_THRESHOLD:
        return "Low"
    return "Clean"


def score_package(
    record: PackageRecord,
    lists: PackageLists,
    now: datetime | None = None,
) -> ScoredApp:
    now = now or datetime.now()
    reasons: list[ScoreReason] = []
    score = 0

    hit = lists.match_bad(record.package)
    known_bad = hit is not None
    if hit:
        points = 80
        score += points
        reasons.append(
            ScoreReason(
                code="known_bad",
                text=(
                    f"Matches the known adware/scam list: {hit.name} "
                    f"({hit.family}). Source: {hit.source}."
                ),
                points=points,
                severity="high",
            )
        )

    installer = (record.installer or "").strip()
    if installer in PLAY_INSTALLERS:
        reasons.append(
            ScoreReason(
                code="play_store",
                text="Installed from the Google Play Store.",
                points=0,
                severity="info",
            )
        )
    elif installer in THIRD_PARTY_STORES:
        points = 12
        score += points
        reasons.append(
            ScoreReason(
                code="third_party_store",
                text=f"Installed from a third-party store ({installer}), not Google Play.",
                points=points,
                severity="low",
            )
        )
    elif installer in SIDELOAD_INSTALLERS or installer not in lists.trusted_installers:
        points = 25
        score += points
        source = installer or "unknown / sideloaded"
        reasons.append(
            ScoreReason(
                code="sideload",
                text=f"Install source is {source}. Sideloaded apps are a common adware path.",
                points=points,
                severity="medium",
            )
        )

    if record.overlay_allowed or "android.permission.SYSTEM_ALERT_WINDOW" in record.granted_permissions:
        points = 30
        score += points
        reasons.append(
            ScoreReason(
                code="overlay",
                text="Draw-over-other-apps (SYSTEM_ALERT_WINDOW) is granted. This is a common pop-up ad technique.",
                points=points,
                severity="high",
            )
        )
    elif "android.permission.SYSTEM_ALERT_WINDOW" in record.requested_permissions:
        points = 8
        score += points
        reasons.append(
            ScoreReason(
                code="overlay_requested",
                text="Requests permission to draw over other apps, but it is not currently granted.",
                points=points,
                severity="low",
            )
        )

    if record.accessibility_enabled:
        points = 35
        score += points
        reasons.append(
            ScoreReason(
                code="accessibility",
                text="An Accessibility service from this app is enabled. Adware uses this to click ads or keep overlays alive.",
                points=points,
                severity="high",
            )
        )

    if record.device_admin:
        points = 30
        score += points
        reasons.append(
            ScoreReason(
                code="device_admin",
                text="This app is an active Device Admin, which makes uninstall harder until admin is removed.",
                points=points,
                severity="high",
            )
        )

    if record.notification_listener:
        points = 20
        score += points
        reasons.append(
            ScoreReason(
                code="notification_listener",
                text="Notification listener access is enabled, which can hide or replace notifications.",
                points=points,
                severity="medium",
            )
        )

    if record.request_install:
        points = 18
        score += points
        reasons.append(
            ScoreReason(
                code="install_packages",
                text="Can request installs of other packages (REQUEST_INSTALL_PACKAGES).",
                points=points,
                severity="medium",
            )
        )

    if record.boot_completed:
        points = 10
        score += points
        reasons.append(
            ScoreReason(
                code="boot",
                text="Starts at boot (RECEIVE_BOOT_COMPLETED), so ads can return after a restart.",
                points=points,
                severity="low",
            )
        )

    if record.usage_access:
        points = 15
        score += points
        reasons.append(
            ScoreReason(
                code="usage_access",
                text="Usage access is granted, so the app can see which other apps are in the foreground.",
                points=points,
                severity="medium",
            )
        )

    if record.is_default_launcher:
        points = 40
        score += points
        reasons.append(
            ScoreReason(
                code="launcher_hijack",
                text="This app is the default Home/launcher. Unexpected launchers are a common adware hijack.",
                points=points,
                severity="high",
            )
        )

    if record.is_default_browser:
        points = 22
        score += points
        reasons.append(
            ScoreReason(
                code="browser_hijack",
                text="This app is the default browser. Adware sometimes replaces the browser to inject ads.",
                points=points,
                severity="medium",
            )
        )

    if record.vpn_service:
        points = 18
        score += points
        reasons.append(
            ScoreReason(
                code="vpn",
                text="Declares a VPN service, which can intercept or redirect traffic.",
                points=points,
                severity="medium",
            )
        )

    if record.battery_exempt:
        points = 10
        score += points
        reasons.append(
            ScoreReason(
                code="battery",
                text="Exempt from battery optimization, so it can keep running in the background.",
                points=points,
                severity="low",
            )
        )

    hidden = record.hidden or not record.has_launcher
    if hidden:
        points = 25
        score += points
        reasons.append(
            ScoreReason(
                code="hidden",
                text="No launcher icon (hidden from the app drawer). Hidden apps are harder for the owner to find.",
                points=points,
                severity="high",
            )
        )

    recent = False
    installed = parse_datetime(record.first_install) or parse_datetime(record.last_update)
    if installed and now - installed <= timedelta(days=RECENT_DAYS):
        recent = True
        points = 8
        score += points
        reasons.append(
            ScoreReason(
                code="recent",
                text=f"Installed or updated recently ({record.first_install or record.last_update}).",
                points=points,
                severity="low",
            )
        )

    if not record.enabled:
        reasons.append(
            ScoreReason(
                code="disabled",
                text="The package is currently disabled for the main user.",
                points=0,
                severity="info",
            )
        )

    whitelisted = lists.is_whitelisted(record.package, installer) and not known_bad
    if whitelisted:
        # Trusted Google/OEM/Play apps should not alarm the tech unless a
        # known-bad match exists. Keep informational reasons only.
        score = min(score, 8)
        reasons.append(
            ScoreReason(
                code="whitelist",
                text="On the trusted package whitelist (Google/OEM/well-known app from a trusted installer).",
                points=0,
                severity="info",
            )
        )

    if not reasons:
        reasons.append(
            ScoreReason(
                code="clean",
                text="No adware indicators were found for this app.",
                points=0,
                severity="info",
            )
        )

    risk = risk_for_score(score)
    if known_bad:
        risk = "High"
        score = max(score, HIGH_THRESHOLD)

    return ScoredApp(
        record=record,
        score=score,
        risk=risk,
        reasons=reasons,
        known_bad=known_bad,
        whitelisted=whitelisted,
        recent_install=recent,
    )
