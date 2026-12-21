# Arby 2.6.2 for iPhone

Open [RBKitchen.xcodeproj](RBKitchen.xcodeproj) in Xcode. The project includes the iPhone app, the Share extension, XCTest target, restored Arby orange gradient wordmark icon, entitlements, privacy manifests and a local StoreKit configuration. There are no third-party Swift packages to install.

**Build status** · Prepared and statically checked on Windows. A Mac build, signing, a device pass and Apple review are still outstanding. The default Debug scheme talks to the isolated online beta. Its accounts are separate from the existing release. The beta requires an account. Use fictional information and a separate test password. The project keeps internal `RB` identifiers for compatibility. Verify the public Arby name, icon and Share extension label on a real device.

The first audience is a small group of adult household and friend testers in US English. The beta is free. Coordinate device signing with the project owner. Keep personal signing settings out of source control.

## First TestFlight build

**December 21, 2026 · Setup target.** Start with the owner’s iPhone. The goal is a signed build installed through TestFlight that opens the isolated beta. Apple enrollment, signing and upload remain unverified.

### On the iPhone

1. Check the existing Apple developer team and its membership before [enrolling in the Apple Developer app](https://developer.apple.com/help/account/membership/enrolling-in-the-app/). Confirm the seller first. An individual’s legal name or the organization’s legal name appears on the App Store. [Apple lists membership at US$99 per year](https://developer.apple.com/programs/enroll/).
2. Install [TestFlight](https://testflight.apple.com/). Confirm access to [App Store Connect](https://appstoreconnect.apple.com/) and have the Account Holder check pending agreements. Keep credentials and verification codes private.

### On a Mac or hosted macOS builder

1. **Set the beta destination.** Archive uses Release. Its default `kitchen.example` opens setup instructions. In a dedicated beta checkout, set `RB_HOST` to `rb2-preview---arby-7om57xrfla-uc.a.run.app` and `RB_BUNDLE_ID` to the beta app ID in `Config/Release.local.xcconfig`. Confirm the [isolated beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/) opens and the server’s `ARBY_PUBLIC_URL` matches that HTTPS origin. Keep this configuration separate from production.
2. **Configure signing.** Follow the [device setup](#configure-an-owned-device-build) for the beta app, Share extension, shared App Group and Associated Domains. [Create the app record](https://developer.apple.com/help/app-store-connect/create-an-app-record/add-a-new-app/) with the matching beta bundle ID. From Windows, a [hosted macOS runner](https://docs.github.com/en/actions/how-tos/deploy/deploy-to-third-party-platforms/sign-xcode-applications) is an option. Store signing credentials outside Git.
3. **Build and upload.** Run [the simulator tests](#fast-mac-test), increment the build number for both targets, archive `RBKitchen` and verify the host and identifiers in the archive. Validate and [upload to App Store Connect](https://developer.apple.com/help/app-store-connect/manage-builds/upload-builds/). Wait for processing and answer any [export compliance questions](https://developer.apple.com/help/app-store-connect/test-a-beta-version/provide-export-compliance-information-for-beta-builds/).
4. **Invite the owner.** In App Store Connect, open the app’s TestFlight tab, [create an internal group](https://developer.apple.com/help/app-store-connect/test-a-beta-version/add-internal-testers/), add the build and invite the owner. An internal tester needs eligible App Store Connect access. A GitHub invitation grants no Apple access.

### On the installed build

Open the invitation on the iPhone and install Arby through TestFlight. Sign in to a test kitchen, share a recipe link from Safari and check the draft before saving. Try two voice turns, interrupt a reply, then check typing with microphone access denied. Switch apps mid-reply and check for one response. Record the build, device, iOS version and results before expanding the group. See the [hardware checks](#what-to-check-on-hardware).

For friends who only need to test, use [external invitations](https://developer.apple.com/help/app-store-connect/test-a-beta-version/invite-external-testers/). Apple reviews the first external build. A build uploaded as **TestFlight Internal Only** needs a new upload for external distribution.

## Fast Mac test

Install Xcode 26 or newer, an iPhone simulator with iOS 17 or newer and Python 3.9+. Select Xcode as the active developer directory. Open Xcode once to finish component setup. From this folder run the following commands.

```sh
python3 preview.py devices
python3 preview.py test
python3 preview.py run
```

The helper chooses a booted iPhone first, then the newest available runtime. Use `--device` with an exact simulator name or UDID to choose one. The helper builds Debug into `build/DerivedData`. The run command installs the app in that simulator. The test command runs the XCTest scheme. Neither command archives, distributes or uploads. If the simulator build needs a development team, use Signing & Capabilities in Xcode. Simulator behavior does not validate real provisioning or associated domains.

To capture an individual **visible simulator screen**, put only the intended app and fictional data onscreen. Then run `python3 preview.py screenshot plan`. The PNG goes into `build/screens`. Other screen names are `ask`, `recipes`, `dish`, `cook`, `shop`, `share`, `scan` and `offline`. Move an old file before taking a replacement. Captures are ignored by Git.

Use Xcode’s Run command with the shared scheme to test simulated subscriptions. A launch from `simctl` alone does not inject Xcode StoreKit testing. See Apple’s [test guide](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/testing_with_xcode/chapters/08-automation.html), [StoreKit testing setup](https://developer.apple.com/documentation/xcode/setting-up-storekit-testing-in-xcode) and [current SDK requirements](https://developer.apple.com/support/upcoming-requirements/requirement-20260428a). iOS 17 is the deployment target. Use the currently required SDK to build the release.

## Configure an owned device build

1. Copy `Config/Owner.xcconfig.example` to `Config/Owner.xcconfig`. Enter the verified team ID and a unique reverse-DNS bundle ID. The sample identifiers in Debug and Release are placeholders. Keep signing certificates, .p8 files and server keys out of this project.
2. In Certificates, Identifiers & Profiles register the main identifier and its `.share` extension identifier. Give both targets access to the same group named `group.<main bundle ID>`. Enable App Groups in each target. Both Info.plist files and entitlements read `RB_BUNDLE_ID`. See [App Groups](https://developer.apple.com/documentation/xcode/configuring-app-groups).
3. For Beta devices, use distinct bundle IDs and groups from Release. Set `RB_BUNDLE_ID` in `Config/Debug.local.xcconfig` to the beta ID. Set `RB_HOST` there only if running against a different HTTPS beta hostname. Use a hostname without a path, scheme, port or query.
4. For a TestFlight archive, follow the [beta destination setup](#first-testflight-build). For a public App Store release, set `RB_HOST` to the permanent production hostname in `Config/Release.local.xcconfig`. Never publish a placeholder or a tagged test host on the public App Store. Verify `Site.base` resolves and `Site.accepts` matches only your app origin.
5. Enable Associated Domains on the main identifier. For native passkeys, set the **server** `ARBY_APPLE_APP_ID` to the matching application identifier, typically `TEAMID.bundle.id`. Check `https://<host>/.well-known/apple-app-site-association` directly. Expect JSON `webcredentials.apps` containing that identifier with no redirect. Match the server’s `ARBY_PUBLIC_URL` and entitlements. Reinstall and test on a device after Apple has fetched the file. See [associated domains](https://developer.apple.com/documentation/xcode/supporting-associated-domains) and [passkeys](https://developer.apple.com/documentation/authenticationservices/supporting-passkeys).
6. Check the marketing version and increment the build number before each upload. Confirm app and extension versions agree. Review purpose strings and both privacy manifests against the actual archive. Use Organizer to validate a signed Release archive for Any iOS Device. Upload only when approved. See [Apple distribution](https://developer.apple.com/documentation/xcode/distribution).

## What to check on hardware

| Flow | Expected behavior |
| --- | --- |
| New kitchen | The web workspace loads through HTTPS and opens sign-in. Register a fictional account. Ask Arby for a drink without setting up Pantry, edit the draft and review it before saving. Test quick app switching, keyboard, bottom inset, notch and rotation. |
| Ask | Start a new chat and check the illustration changes. Confirm Preferences is centered, the message box clears the tab bar, and profile → Chat history reopens the original conversation. |
| Identity | Use a fresh beta account and a password manager. Sign out and sign back in. Test supported passkeys after associated domains are configured. Confirm a separate kitchen is never shown to the next person. |
| Share into Arby | Share selected text or a public recipe link in Safari. Inspect the private app-group inbox. Sign in before a web import. Cancel once. Review text in the editor before saving. No background scraping. |
| Camera | Scan a printed recipe and then a receipt. Deny access once. Verify manual entry is still available. Compare original and suggested lines and remove names, order numbers, payment text and mistakes. |
| Cookbook | Paste two recipes with Ingredients and Steps headings, then choose File with an Arby cookbook JSON or PDF. Review a page range, try the optional printed English scanner and check the source text. Edit one draft, skip another, save and undo. Export selected recipes using the iOS share sheet and import that JSON again to verify duplicate handling. |
| Voice | Test dictation and opt-in, turn-based voice chat separately. Try interrupting speech, pausing and going into the background. Recognition may use a device vendor service. Verify the provider disclosure and consent before sending kitchen context. Keyboard entry must work when speech is unavailable or permission is denied. |
| Cooking | Try Read aloud, Hands-free, next and back, manual buttons and Stay awake. Check wake behavior in Low Power Mode, after backgrounding and on unsupported hardware. End listening and log one meal in a single tap. |
| Timer | In Cook, start two timers with different names. Pause, extend and cancel just one. Confirm there is no permission prompt at startup. Open the countdown, choose Alert on this iPhone and try permission denied, allowed, cancellation across pages and changing accounts. Test screen lock, the foreground, Focus and audio preferences. Check that a long authorization prompt does not extend the timer. |
| Offline shopping | Save a list on this iPhone, go offline, tick an item, relaunch, reconnect and sync. Choose another date range while a local change is pending and verify Sync and save new range. Change a line elsewhere before syncing again. Confirm the conflict is shown and a viewer can’t submit edits. Remove the copy. |
| Outbound actions | Share list, print, export kitchen JSON, open a retailer and return. Ensure another website never gets access to the app’s bridge. Complete no purchases during this pass. |
| Accessibility | Test VoiceOver, larger type, light and dark mode, reduced motion, increased contrast, landscape and use with a hardware keyboard. Confirm that a blocked microphone still allows keyboard dictation or typing. |
| Cleanup | Remove saved offline lists, discard pending shares and delete the test account in Settings. Check another member’s owned kitchen is intact. |

## Code map

- `Kitchen/KitchenWebView.swift` embeds the authenticated web workspace and forwards only supported main-frame actions from the configured origin. External destinations use iOS. `app/web/static/ios-ui.js` provides the matching page-side bridge. Cross-check [WebKit message handlers](https://developer.apple.com/documentation/webkit/wkscriptmessagehandler).
- `Share/ShareViewController.swift` accepts a URL or selected text. `Shared/KitchenFiles.swift` stores one protected file per item. Shared captures belong to the device until imported or removed. Open and review them on a private device. See Apple’s [Share extension guide](https://developer.apple.com/library/archive/documentation/General/Conceptual/ExtensibilityPG/Share.html) and [file protection](https://developer.apple.com/documentation/foundation/fileprotectiontype/complete).
- `Kitchen/Camera.swift` uses VisionKit and Vision for text capture. Native OCR is separate from optional provider-powered photo analysis in the web editor. Verify [Vision text recognition](https://developer.apple.com/documentation/vision/recognizing-text-in-images) for the devices and languages you offer.
- `Kitchen/TimerAlerts.swift` handles one-time device alerts for individual timers only after an explicit tap. Confirm how independent timers are identified and cancelled on real hardware. Compare [Apple’s authorization guidance](https://developer.apple.com/documentation/usernotifications/asking-permission-to-use-notifications) and [local scheduling](https://developer.apple.com/documentation/usernotifications/scheduling-a-notification-locally-from-your-app). No push service, server request or kitchen text is needed. Timer delivery depends on system settings. Keep a separate timer for anything time-critical.
- `Kitchen/OfflineList.swift` stores an explicit copy and pending checkmarks. The server checks kitchen identity and item versions before applying them. Other screens need connectivity. A device copy can remain available offline before the next authenticated navigation. Anyone with access to an unlocked phone can see it.
- `Kitchen/StoreLab.swift` is compiled only for Debug. It requires a verified Xcode environment and exercises three simulated products plus restore. Household Arby Pro is proposed at $4.99 per month or $49.99 per year after beta. The $2.99 monthly alternative uses personal provider keys with no included hosted usage. Test a trial only after beta. The simulation grants no server access or real entitlement. Confirm the local fixture is absent from Release. Verify account-specific model consent and limits independently. A connected provider may charge its own account holder.

Coordinate the release checklist and privacy review with the project owner before distribution.
