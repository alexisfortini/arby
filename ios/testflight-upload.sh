#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

: "${RUNNER_TEMP:?Run this on the macOS release runner}"
: "${APPLE_TEAM_ID:?Set APPLE_TEAM_ID in the arby-testflight environment}"
: "${DISTRIBUTION_P12_B64:?Add the Apple Distribution certificate and private key}"
: "${DISTRIBUTION_P12_PASSWORD:?Add the distribution certificate password}"
: "${APP_PROFILE_B64:?Add the App Store Connect profile for Arby Beta}"
: "${SHARE_PROFILE_B64:?Add the App Store Connect profile for the Share extension}"
[[ "${BUILD_NUMBER:-}" =~ ^[1-9][0-9]*$ ]] || { echo 'Enter a positive integer build number.' >&2; exit 2; }
[[ "$APPLE_TEAM_ID" =~ ^[A-Z0-9]{10}$ ]] || exit 2

if [[ "${UPLOAD_TO_TESTFLIGHT:-true}" == true ]]; then
    : "${ASC_KEY_ID:?Set ASC_KEY_ID in the arby-testflight environment}"
    : "${ASC_ISSUER_ID:?Set ASC_ISSUER_ID in the arby-testflight environment}"
    : "${ASC_PRIVATE_KEY:?Add the App Store Connect upload key to the release environment}"
    [[ "$ASC_KEY_ID" =~ ^[A-Z0-9]{10}$ ]] || exit 2
fi

bundle_id=com.alexisfortini.arby.beta
scratch="$(mktemp -d "$RUNNER_TEMP/arby-signing.XXXXXX")"
keychain="$scratch/Arby.keychain-db"
profile_dir="$HOME/Library/Developer/Xcode/UserData/Provisioning Profiles"
installed_profiles=()
cleanup() {
    security delete-keychain "$keychain" >/dev/null 2>&1 || true
    for profile in "${installed_profiles[@]:-}"; do
        [[ -z "$profile" ]] || rm -f -- "$profile"
    done
    # This directory was created by mktemp for this job.
    rm -rf -- "$scratch"
}
trap cleanup EXIT
archive="$scratch/Arby.xcarchive"
export_dir="$scratch/export"

printf '%s' "$DISTRIBUTION_P12_B64" | base64 -D > "$scratch/distribution.p12"
keychain_password="$(openssl rand -hex 24)"
security create-keychain -p "$keychain_password" "$keychain"
security set-keychain-settings -lut 3600 "$keychain"
security unlock-keychain -p "$keychain_password" "$keychain"
security import "$scratch/distribution.p12" -P "$DISTRIBUTION_P12_PASSWORD" -T /usr/bin/codesign -t cert -f pkcs12 -k "$keychain"
security set-key-partition-list -S apple-tool:,apple: -s -k "$keychain_password" "$keychain" >/dev/null
security list-keychains -d user -s "$keychain"
unset DISTRIBUTION_P12_B64 DISTRIBUTION_P12_PASSWORD keychain_password

mkdir -p "$profile_dir"
for target in app share; do
    if [[ "$target" == app ]]; then
        expected_bundle="$bundle_id"
        printf '%s' "$APP_PROFILE_B64" | base64 -D > "$scratch/$target.mobileprovision"
    else
        expected_bundle="$bundle_id.share"
        printf '%s' "$SHARE_PROFILE_B64" | base64 -D > "$scratch/$target.mobileprovision"
    fi
    security cms -D -i "$scratch/$target.mobileprovision" > "$scratch/$target.plist"
    uuid="$(python3 - "$scratch/$target.plist" "$APPLE_TEAM_ID" "$expected_bundle" "$bundle_id" <<'PY'
import datetime
import plistlib
import re
import sys

path, team, bundle, app_bundle = sys.argv[1:]
with open(path, "rb") as handle:
    profile = plistlib.load(handle)
entitlements = profile["Entitlements"]
if (entitlements["application-identifier"] != f"{team}.{bundle}"
        or entitlements.get("get-task-allow")
        or "ProvisionedDevices" in profile
        or profile.get("ProvisionsAllDevices")
        or profile["ExpirationDate"] <= datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        or f"group.{app_bundle}" not in entitlements.get("com.apple.security.application-groups", [])):
    sys.exit(f"Invalid App Store Connect distribution profile for {bundle}")
uuid = profile["UUID"]
if not re.fullmatch(r"[0-9a-fA-F-]{36}", uuid):
    sys.exit("Invalid profile UUID")
print(uuid)
PY
)"
    installed="$profile_dir/$uuid.mobileprovision"
    cp "$scratch/$target.mobileprovision" "$installed"
    installed_profiles+=("$installed")
    if [[ "$target" == app ]]; then app_profile="$uuid"; else share_profile="$uuid"; fi
done
unset APP_PROFILE_B64 SHARE_PROFILE_B64

xcodebuild -quiet -project ios/RBKitchen.xcodeproj -scheme 'Arby TestFlight' \
    -destination 'generic/platform=iOS' -archivePath "$archive" \
    "DEVELOPMENT_TEAM=$APPLE_TEAM_ID" CODE_SIGN_STYLE=Manual 'CODE_SIGN_IDENTITY=Apple Distribution' \
    "RB_TESTFLIGHT_BUILD_NUMBER=$BUILD_NUMBER" "RB_APP_PROFILE=$app_profile" "RB_SHARE_PROFILE=$share_profile" archive
python3 ios/check_testflight_archive.py "$archive" --expected-build "$BUILD_NUMBER"
version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$archive/Products/Applications/RBKitchen.app/Info.plist")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Invalid marketing version.' >&2; exit 2; }
codesign --verify --deep --strict "$archive/Products/Applications/RBKitchen.app"

python3 - "$scratch/ExportOptions.plist" "$APPLE_TEAM_ID" "$bundle_id" "$app_profile" "$share_profile" <<'PY'
import plistlib
import sys

path, team, bundle, app_profile, share_profile = sys.argv[1:]
with open(path, "wb") as handle:
    plistlib.dump({
        "method": "app-store-connect",
        "teamID": team,
        "signingStyle": "manual",
        "signingCertificate": "Apple Distribution",
        "manageAppVersionAndBuildNumber": False,
        "provisioningProfiles": {bundle: app_profile, bundle + ".share": share_profile},
    }, handle)
PY
xcodebuild -quiet -exportArchive -archivePath "$archive" -exportPath "$export_dir" \
    -exportOptionsPlist "$scratch/ExportOptions.plist"
shopt -s nullglob
packages=("$export_dir"/*.ipa)
[[ "${#packages[@]}" == 1 ]] || { echo 'Expected one signed Arby IPA.' >&2; exit 2; }
python3 ios/check_testflight_archive.py "${packages[0]}" --expected-build "$BUILD_NUMBER" --expected-version "$version"
echo 'Verified one signed Arby Beta IPA.'
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf 'version=%s\nnumber=%s\n' "$version" "$BUILD_NUMBER" >> "$GITHUB_OUTPUT"
fi

if [[ "${UPLOAD_TO_TESTFLIGHT:-true}" == false ]]; then
    exit 0
fi

mkdir -p "$scratch/private_keys"
printf '%s\n' "$ASC_PRIVATE_KEY" > "$scratch/private_keys/AuthKey_$ASC_KEY_ID.p8"
unset ASC_PRIVATE_KEY
cd "$scratch"
API_PRIVATE_KEYS_DIR="$scratch/private_keys" \
    xcrun altool --upload-app --type ios --file "${packages[0]}" --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
