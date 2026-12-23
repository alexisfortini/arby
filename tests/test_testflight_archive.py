"""Exercise the release checks with tiny synthetic archives, without Xcode or signing."""
import contextlib
import io
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from ios.check_testflight_archive import verify_archive


BUNDLE = "com.alexisfortini.arby.beta"
HOST = "rb2-preview---arby-7om57xrfla-uc.a.run.app"
CHECKER = Path(__file__).resolve().parents[1] / "ios" / "check_testflight_archive.py"


class TestFlightArchiveTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.archive = root / "Arby.xcarchive"
        self.ipa = root / "Arby Beta.ipa"
        self.app = self.archive / "Products" / "Applications" / "RBKitchen.app"
        self.share = self.app / "PlugIns" / "RBShare.appex"
        self.share.mkdir(parents=True)
        base = dict(CFBundleVersion="4", CFBundleShortVersionString="2.9.6",
                    ITSAppUsesNonExemptEncryption=False, RBAppGroup=f"group.{BUNDLE}", DTSDKName="iphoneos27.0", MinimumOSVersion="17.0")
        self.app_info = dict(base, CFBundleIdentifier=BUNDLE, RBHost=HOST, CFBundleExecutable="RBKitchen")
        self.share_info = dict(base, CFBundleIdentifier=BUNDLE + ".share", CFBundleExecutable="RBShare",
                               NSExtension={"NSExtensionPointIdentifier": "com.apple.share-services"})
        for folder, info in ((self.app, self.app_info), (self.share, self.share_info)):
            (folder / info["CFBundleExecutable"]).write_bytes(b"fixture")
            (folder / "PrivacyInfo.xcprivacy").write_bytes(plistlib.dumps({"NSPrivacyTracking": False}))

    def package(self):
        for folder, info in ((self.app, self.app_info), (self.share, self.share_info)):
            (folder / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
        with zipfile.ZipFile(self.ipa, "w", zipfile.ZIP_DEFLATED) as package:
            for item in self.app.rglob("*"):
                if item.is_file():
                    package.write(item, "Payload/" + item.relative_to(self.app.parent).as_posix())

    def test_archive_and_ipa_cli_support_binary_plists_and_ios_17_target(self):
        self.share_info["DTSDKName"] = "iphoneos27.2"
        self.package()
        for product in (self.archive, self.ipa):
            with self.subTest(product=product.suffix):
                result = subprocess.run([sys.executable, str(CHECKER), str(product),
                                         "--expected-build", "4", "--expected-version", "2.9.6"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Arby 2.9.6 (4)", result.stdout)
                self.assertIn("iphoneos27.2", result.stdout)
        self.assertFalse((self.ipa.parent / "Payload").exists())

    def test_source_check_flags_unreviewed_dependencies_before_signing(self):
        read = Path.read_text
        checker = CHECKER.parents[1] / "tools" / "check_ios_files.py"
        for target, extra in (
            ("KitchenWebView.swift", "@preconcurrency import NewModule"),
            ("KitchenFiles.swift", "import NewDependency"),
            ("ShareViewController.swift", "import struct SomePackage.Option"),
            ("project.pbxproj", "isa = XCRemoteSwiftPackageReference;"),
            ("project.pbxproj", "isa = PBXFrameworksBuildPhase;\n files = (NEWLIB,);"),
        ):
            def changed(path, *args, **kwargs):
                source = read(path, *args, **kwargs)
                return source + "\n" + extra if path.name == target else source
            with self.subTest(target=target, dependency=extra), patch.object(Path, "read_text", changed):
                with self.assertRaisesRegex(SystemExit, "Review .*export"):
                    runpy.run_path(str(checker))

    def test_export_setting_must_be_boolean_false_in_both_targets(self):
        key = "ITSAppUsesNonExemptEncryption"
        for info in (self.app_info, self.share_info):
            for value in (True, "false", 0, None):
                if value is None:
                    info.pop(key)
                else:
                    info[key] = value
                self.package()
                for product in (self.archive, self.ipa):
                    with self.subTest(target=info["CFBundleExecutable"], file=product.suffix, setting=value):
                        with self.assertRaisesRegex(ValueError, key):
                            verify_archive(product, BUNDLE)
            info[key] = False

    def test_both_products_require_device_sdk_27_or_later(self):
        for info in (self.app_info, self.share_info):
            for sdk in ("iphoneos26.5", "iphonesimulator27.1", "iphoneos27beta", 27, None):
                if sdk is None:
                    info.pop("DTSDKName")
                else:
                    info["DTSDKName"] = sdk
                self.package()
                for product in (self.archive, self.ipa):
                    with self.subTest(product=product.suffix, sdk=sdk, target=info["CFBundleExecutable"]):
                        with self.assertRaisesRegex(ValueError, "DTSDKName"):
                            verify_archive(product, BUNDLE)
                info["DTSDKName"] = "iphoneos28.0"
        self.package()
        with contextlib.redirect_stdout(io.StringIO()):
            verify_archive(self.ipa, BUNDLE)

    def test_export_validated_independently_of_archive(self):
        self.package()
        self.app_info["DTSDKName"] = "iphoneos26.5"
        (self.app / "Info.plist").write_bytes(plistlib.dumps(self.app_info))
        with self.assertRaisesRegex(ValueError, "DTSDKName"):
            verify_archive(self.archive, BUNDLE)
        with contextlib.redirect_stdout(io.StringIO()):
            verify_archive(self.ipa, BUNDLE)

    def test_expected_version_and_build_are_enforced(self):
        self.package()
        for product in (self.archive, self.ipa):
            with self.assertRaisesRegex(ValueError, "Expected CFBundleVersion"):
                verify_archive(product, BUNDLE, expected_build="3")
            with self.assertRaisesRegex(ValueError, "Expected CFBundleShortVersionString"):
                verify_archive(product, BUNDLE, expected_version="2.9.4")

    def test_export_still_requires_correct_identity_host_and_extension(self):
        for info, key, value in (
            (self.app_info, "RBHost", "example.invalid"),
            (self.share_info, "RBAppGroup", "group.invalid"),
            (self.app_info, "CFBundleIdentifier", "invalid"),
            (self.share_info, "CFBundleVersion", "3"),
            (self.share_info, "CFBundleShortVersionString", "2.9.4"),
            (self.share_info, "NSExtension", {}),
            (self.app_info, "CFBundleExecutable", "Missing"),
        ):
            with self.subTest(key=key):
                original = info[key]
                info[key] = value
                self.package()
                with self.assertRaises(ValueError):
                    verify_archive(self.ipa, BUNDLE)
                info[key] = original

    def test_missing_share_privacy_manifest_fails_export_check(self):
        (self.share / "PrivacyInfo.xcprivacy").unlink()
        self.package()
        with self.assertRaises(FileNotFoundError):
            verify_archive(self.ipa, BUNDLE)
