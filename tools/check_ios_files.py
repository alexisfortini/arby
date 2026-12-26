"""Validate bundle metadata without Xcode. Run from the repository root."""
import json
import plistlib
import re
import struct
from pathlib import Path
from xml.etree import ElementTree

root = Path('ios')
group_key = 'com.apple.security.application-groups'
group = ['group.$(RB_BUNDLE_ID)']
for name in ('Kitchen', 'Share'):
    folder = root / name
    info = plistlib.loads((folder / 'Info.plist').read_bytes())
    entitlement = plistlib.loads((folder / (name + '.entitlements')).read_bytes())
    privacy = plistlib.loads((folder / 'PrivacyInfo.xcprivacy').read_bytes())
    assert entitlement[group_key] == group == [info['RBAppGroup']]
    assert info['CFBundleIdentifier'] == '$(PRODUCT_BUNDLE_IDENTIFIER)'
    assert info['CFBundleVersion'] == '$(CURRENT_PROJECT_VERSION)'
    if info.get('ITSAppUsesNonExemptEncryption') is not False:
        raise SystemExit(f'{name} needs an export compliance review before upload.')
    assert 'NSAppTransportSecurity' not in info
    assert privacy['NSPrivacyTracking'] is False
    assert not any(row['NSPrivacyCollectedDataTypeTracking'] for row in privacy['NSPrivacyCollectedDataTypes'])
    if name == 'Kitchen':
        assert info['NSCameraUsageDescription'] and info['RBHost'] == '$(RB_HOST)'
        assert entitlement['com.apple.developer.associated-domains'] == ['webcredentials:$(RB_HOST)']
    else:
        assert info['NSExtension']['NSExtensionPointIdentifier'] == 'com.apple.share-services'
        assert not privacy['NSPrivacyCollectedDataTypes']
catalog = root / 'Kitchen' / 'Assets.xcassets'
for file in catalog.rglob('Contents.json'):
    assert json.loads(file.read_text(encoding='utf-8'))['info']['version'] == 1
icon = (catalog / 'AppIcon.appiconset' / 'RB.png').read_bytes()
assert icon.startswith(b'\x89PNG\r\n\x1a\n')
assert struct.unpack('>II', icon[16:24]) == (1024, 1024)
assert icon[25] == 2, 'The App Store icon must be opaque RGB.'
assert icon == Path('app/web/static/rb-1024.png').read_bytes()
scheme = root / 'RBKitchen.xcodeproj' / 'xcshareddata' / 'xcschemes' / 'RBKitchen.xcscheme'
xml = ElementTree.parse(scheme)
pbx = (root / 'RBKitchen.xcodeproj' / 'project.pbxproj').read_text(encoding='utf-8')
# The approved declaration covers system-provided encryption only. Flag
# dependency changes for review, including code shared with the extension.
reviewed_imports = {
    'Foundation', 'ImageIO', 'PhotosUI', 'StoreKit', 'SwiftUI', 'UIKit', 'UniformTypeIdentifiers',
    'UserNotifications', 'Vision', 'VisionKit', 'WebKit',
}
for directory in ('Kitchen', 'Share', 'Shared'):
    for source in (root / directory).rglob('*.swift'):
        imports = re.findall(r'^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|internal|private|package|fileprivate)\s+)?'
                             r'import\s+(?:(?:class|struct|func|enum|protocol|var|let|typealias)\s+)?(\w+)',
                             source.read_text(encoding='utf-8'), re.MULTILINE)
        added = sorted(set(imports) - reviewed_imports)
        if added:
            raise SystemExit(f'Review export compliance for {source} before approving new imports {added}.')
if (re.search(r'XC(?:Remote|Local)SwiftPackageReference|XCSwiftPackageProductDependency|OTHER_LDFLAGS', pbx)
        or re.search(r'isa = PBXFrameworksBuildPhase;[^}]*?files\s*=\s*\(\s*[^)\s]', pbx)):
    raise SystemExit('Review new linked dependencies against the approved export declaration before release.')

for ref in xml.iter('BuildableReference'):
    identifier = ref.get('BlueprintIdentifier')
    assert re.fullmatch('[A-F0-9]{24}', identifier) and identifier in pbx
assert xml.find('ArchiveAction').get('buildConfiguration') == 'Release'
assert xml.find('LaunchAction/StoreKitConfigurationFileReference').get('identifier').endswith('/RBTest.storekit')
testflight = ElementTree.parse(scheme.with_name('Arby TestFlight.xcscheme'))
assert testflight.find('ArchiveAction').get('buildConfiguration') == 'TestFlight'
assert testflight.find('LaunchAction').get('buildConfiguration') == 'TestFlight'
assert testflight.find('LaunchAction/StoreKitConfigurationFileReference') is None
assert pbx.count('name = TestFlight;') == 4
config = (root / 'Config' / 'TestFlight.xcconfig').read_text(encoding='utf-8')
assert 'RB_BUNDLE_ID = com.alexisfortini.arby.beta' in config
assert 'RB_HOST = rb2-preview---arby-7om57xrfla-uc.a.run.app' in config
assert 'Release.local.xcconfig' not in config and 'DEBUG' not in config
products = json.loads((root / 'RBTest.storekit').read_text(encoding='utf-8'))['subscriptionGroups']
assert len(products) == 1
assert {s['productID']: s['displayPrice'] for s in products[0]['subscriptions']} == {
    'rb.plus.monthly': '4.99', 'rb.plus.personal': '2.99', 'rb.plus.annual': '49.99'}
assert 'DEBUG' not in (root / 'Config' / 'Release.xcconfig').read_text(encoding='utf-8')
print('Bundle metadata, test products, shared schemes, app group, privacy manifests and opaque icon checked.')
