"""Load the TypeSafe (Jev) API key without ever taking it from argv or files.

Order: the TYPESAFE_API_KEY environment variable, then the macOS Keychain item
(service `typesafe.ai`, account `youtube-subtitle`). The Keychain fallback exists
because an agent process rarely inherits a key exported in the user's terminal.
"""
import os
import shutil
import subprocess

ENV_VAR = "TYPESAFE_API_KEY"
KEYCHAIN_SERVICE = "typesafe.ai"
KEYCHAIN_ACCOUNT = "youtube-subtitle"
KEYCHAIN_TIMEOUT_SECONDS = 30


def keychain_api_key():
    """Return the Keychain password, or "" when unavailable for any reason.

    A missing `security` binary (non-macOS), a missing item, a denied access
    prompt or a timeout all mean "no key here", so the caller reports a missing
    key instead of crashing. stderr is discarded so nothing about the item leaks.
    """
    security = shutil.which("security")
    if not security:
        return ""
    try:
        result = subprocess.run(
            [security, "find-generic-password", "-s", KEYCHAIN_SERVICE,
             "-a", KEYCHAIN_ACCOUNT, "-w"],
            capture_output=True, text=True, timeout=KEYCHAIN_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def load_api_key():
    """Return (key, source); key is "" when neither source has one."""
    key = os.environ.get(ENV_VAR, "").strip()
    if key:
        return key, "environment"
    key = keychain_api_key()
    return (key, "keychain") if key else ("", None)
