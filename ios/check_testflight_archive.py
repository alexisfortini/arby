"""Check a built TestFlight archive's bundle metadata on any platform."""
import argparse
from pathlib import Path
import plistlib


def verify_archive(archive: Path, bundle_id: str) -> None:
    app = archive / "Products" / "Applications" / "RBKitchen.app"
    share = app / "PlugIns" / "RBShare.appex"
    app_info = plistlib.loads((app / "Info.plist").read_bytes())
    share_info = plistlib.loads((share / "Info.plist").read_bytes())
    beta_config = Path(__file__).parent / "Config" / "TestFlight.xcconfig"
    host_line = next(line for line in beta_config.read_text().splitlines()
                     if line.startswith("RB_HOST = "))
    host = host_line.split(" = ", 1)[1]

    group = f"group.{bundle_id}"
    if app_info.get("RBHost") != host:
        raise ValueError(f"Archive must use the TestFlight host {host}.")
    for folder, metadata, identity in (
        (app, app_info, bundle_id), (share, share_info, f"{bundle_id}.share")
    ):
        if metadata.get("CFBundleIdentifier") != identity or metadata.get("RBAppGroup") != group:
            raise ValueError(f"{folder.name} must use identifier {identity} and app group {group}.")
        if not (folder / metadata["CFBundleExecutable"]).is_file():
            raise ValueError(f"{folder.name} is missing its executable.")
        plistlib.loads((folder / "PrivacyInfo.xcprivacy").read_bytes())
    for key in ("CFBundleShortVersionString", "CFBundleVersion"):
        if not app_info.get(key) or app_info[key] != share_info.get(key):
            raise ValueError(f"App and extension must agree on {key}.")
    if share_info["NSExtension"]["NSExtensionPointIdentifier"] != "com.apple.share-services":
        raise ValueError("The archive must include the Arby Share extension.")
    print(f"Arby {app_info['CFBundleShortVersionString']} ({app_info['CFBundleVersion']})")
    print(f"Verified {host}, the app and Share extension, and both privacy manifests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--bundle-id", default="com.alexisfortini.arby.beta",
                        help="Use the registered beta bundle ID if you changed it.")
    args = parser.parse_args()
    try:
        verify_archive(args.archive, args.bundle_id)
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException) as error:
        parser.exit(1, f"Archive check failed. {error}\n")
