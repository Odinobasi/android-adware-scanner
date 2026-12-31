"""Application version. Keep in sync with GitHub release tags (vX.Y.Z)."""

VERSION = "1.0.3"
APP_NAME = "Android Adware Scanner"
APP_ID = "AndroidAdwareScanner"
GITHUB_OWNER = "Odinobasi"
GITHUB_REPO = "android-adware-scanner"
GITHUB_RELEASES_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases"
)
GITHUB_LATEST_RELEASE_API = f"{GITHUB_RELEASES_API}/latest"
BAD_PACKAGES_URL = (
    f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/data/bad_packages.json"
)
WHITELIST_URL = (
    f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/data/whitelist.json"
)
EXE_ASSET_NAME = "AndroidAdwareScanner.exe"
PDF_ASSET_NAME = "Android-Adware-Scanner-Guide.pdf"
