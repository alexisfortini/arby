"""Check an Arby TestFlight .xcarchive or exported .ipa on any platform."""
import argparse
from pathlib import Path
import plistlib
import re
import zipfile


def verify_archive(archive: Path, bundle_id: str, *, expected_build=None, expected_version=None) -> None:
    if archive.suffix.lower() == ".ipa":
        # Read the actual exported metadata in place. No extraction or signing keys needed.
        with zipfile.ZipFile(archive) as package:
            names = package.namelist()
            if len(names) != len(set(names)):
                raise ValueError("The IPA contains duplicate entries.")
            _verify_app(zipfile.Path(package) / "Payload" / "RBKitchen.app",
                        bundle_id, expected_build, expected_version)
    else:
        _verify_app(archive / "Products" / "Applications" / "RBKitchen.app",
                    bundle_id, expected_build, expected_version)


def _metadata(path):
    value = plistlib.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a property list dictionary.")
    return value


def _verify_app(app, bundle_id, expected_build, expected_version):
    share = app / "PlugIns" / "RBShare.appex"
    app_info = _metadata(app / "Info.plist")
    share_info = _metadata(share / "Info.plist")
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
        if metadata.get("ITSAppUsesNonExemptEncryption") is not False:
            raise ValueError(f"{folder.name} requires review of ITSAppUsesNonExemptEncryption before upload.")
        sdk = metadata.get("DTSDKName")
        match = re.fullmatch(r"iphoneos([1-9][0-9]*)\.[0-9]+(?:\.[0-9]+)?", sdk) if isinstance(sdk, str) else None
        if not match or int(match[1]) < 27:
            raise ValueError(f"{folder.name} requires the iOS 27 SDK or later. Found DTSDKName {sdk!r}.")
        executable = metadata.get("CFBundleExecutable")
        if not isinstance(executable, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", executable):
            raise ValueError(f"{folder.name} has an invalid executable name.")
        if not (folder / executable).is_file():
            raise ValueError(f"{folder.name} is missing its executable.")
        _metadata(folder / "PrivacyInfo.xcprivacy")
    for key, expected in (("CFBundleShortVersionString", expected_version), ("CFBundleVersion", expected_build)):
        actual = app_info.get(key)
        if not isinstance(actual, str) or not actual or actual != share_info.get(key):
            raise ValueError(f"App and extension must agree on {key}.")
        if expected is not None and actual != str(expected):
            raise ValueError(f"Expected {key} {expected}, found {actual}.")
    extension = share_info.get("NSExtension")
    if not isinstance(extension, dict) or extension.get("NSExtensionPointIdentifier") != "com.apple.share-services":
        raise ValueError("The archive must include the Arby Share extension.")
    print(f"Arby {app_info['CFBundleShortVersionString']} ({app_info['CFBundleVersion']})")
    print(f"SDKs: app {app_info['DTSDKName']}, Share {share_info['DTSDKName']}")
    print(f"Verified {host}, the app and Share extension, and both privacy manifests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--bundle-id", default="com.alexisfortini.arby.beta",
                        help="Use the registered beta bundle ID if you changed it.")
    parser.add_argument("--expected-build", help="Require this TestFlight build number.")
    parser.add_argument("--expected-version", help="Require this marketing version.")
    args = parser.parse_args()
    try:
        verify_archive(args.archive, args.bundle_id, expected_build=args.expected_build,
                       expected_version=args.expected_version)
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException, zipfile.BadZipFile) as error:
        parser.exit(1, f"Archive check failed. {error}\n")
