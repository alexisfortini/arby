# Arby for iPhone

**[2.12.0 (5) is in testing for Arby Internal](https://github.com/alexisfortini/arby/actions/runs/51988786092).** Open TestFlight → Arby Beta → Update for the left drawer, kitchen-wide Search and matching native appearance. Build 4 can load the same web beta but retains its older native controls. [TestFlight builds](https://appstoreconnect.apple.com/apps/6850923112/testflight/ios) · [Live web beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat) · [iPhone walkthrough](../docs/design/README.md#iphone-review)

## Which update do I need?

| Change | Delivery |
| --- | --- |
| Chat, models, recipes, styles or server behavior | Deploy the isolated web beta. Reopen Arby or use Settings → About Arby to load the new version without interrupting a recipe. |
| Swift, camera, share extension, app icon, permissions or native settings | Run [Upload Arby Beta to TestFlight](https://github.com/alexisfortini/arby/actions/workflows/testflight.yml) from main as the owner. The workflow signs, uploads, waits for processing and verifies internal testing. |

The web and iPhone versions are independent. TestFlight shows **Open** until a newer native build becomes available. Build 3 and later show both versions under About Arby.

On Windows, use [iPhone builds](https://github.com/alexisfortini/arby/actions/workflows/ios.yml) for an unsigned archive and Simulator tests. It runs on changes to native code and release tooling on main, on pull requests and on demand. It has no signing credentials. Both workflows use [GitHub’s Xcode 27 image](https://github.com/actions/runner-images/issues/15397). The archive and exported IPA must use the iOS 27 SDK or newer for both targets. The minimum supported device version remains iOS 17.

If GitHub reports that no hosted runner acquired the upload job, check that no signing or upload step ran before retrying on the same commit. If Apple already received the build, retry only the distribution job when needed. Never upload a duplicate build number.

When the Xcode 27 release image is busy, [iPhone simulator compatibility](https://github.com/alexisfortini/arby/actions/workflows/ios-simulator.yml) can compile Debug and run the same tests on an Intel Mac without signing. The archive and upload keep their SDK 27 checks.

On a Mac with Xcode and an iOS Simulator runtime, run `python3 ios/preview.py test`. Use an iPhone to check real camera capture, passkeys, keyboard, background audio, timer alerts and Share.

Open [RBKitchen.xcodeproj](RBKitchen.xcodeproj) in Xcode. The project includes the iPhone app, the Share extension, XCTest target, restored Arby orange gradient wordmark icon, entitlements, privacy manifests and a local StoreKit configuration. There are no third-party Swift packages to install.

The default Debug scheme and the **Arby TestFlight** scheme connect to the [isolated web beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/). Create a separate beta account with fictional kitchen data. Verify the Arby name, icon and Share extension on an iPhone before inviting testers.

The first audience is a small group of adult household and friend testers in US English. The beta is free. Coordinate device signing with the project owner. Keep personal signing settings out of source control.

## First TestFlight build

The beta team, app record and signing environment already exist. For normal releases, skip to [Upload from GitHub Actions](#upload-from-github-actions). The initial setup below is for a new team or a new app record.

### Prepare the first upload

Install [Xcode](https://apps.apple.com/app/xcode/id497799835) on a Mac and open it once to install its iOS tools. Install [TestFlight](https://testflight.apple.com/) on the iPhone. Use Xcode 27 or later to archive. Arby’s deployment target is iOS 17. [Apple’s SDK requirements](https://developer.apple.com/support/upcoming-requirements/)

The shared **Arby TestFlight** scheme archives the optimized `TestFlight` configuration and opens the isolated beta. Build 3 is already in use. The GitHub workflow sets the build number automatically. For a manual upload, choose an unused number.

| App Store Connect or Developer Portal field | Value |
| --- | --- |
| App record | Arby Beta, iOS, English (U.S.) |
| App bundle ID | `com.alexisfortini.arby.beta` |
| Share extension bundle ID | `com.alexisfortini.arby.beta.share` |
| App Group for both targets | `group.com.alexisfortini.arby.beta` |
| SKU | `arby-ios-beta` |
| Beta description | Ask Arby what to cook, save recipes, plan meals, and build a shopping list for your kitchen. |
| What to test | Sign in to a test kitchen, ask for dinner ideas, share a recipe from Safari, and try voice chat. Report anything unexpected through TestFlight. |
| Privacy and support pages | [Privacy](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/privacy) · [Help & support](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/help) |

### After Apple activates the team

1. Sign in with the enrolled Apple Account in **Xcode → Settings → Accounts**. The Account Holder can check for agreements in [App Store Connect](https://appstoreconnect.apple.com/).
2. Register the two beta identifiers, enable [App Groups](https://developer.apple.com/documentation/xcode/configuring-app-groups) for both, and enable Associated Domains for the app. Create the shared group and assign it to both identifiers. [Register an App ID](https://developer.apple.com/help/account/identifiers/register-an-app-id/)
3. Copy `Config/TestFlight.local.xcconfig.example` to `Config/TestFlight.local.xcconfig`. Enter the active Team ID. Override `RB_BUNDLE_ID` if you registered a different beta ID. Xcode uses automatic signing for the two targets. Confirm the signing team and capabilities, then [create the iOS app record](https://developer.apple.com/help/app-store-connect/create-an-app-record/add-a-new-app/) with the main app identifier.
4. Select **Arby TestFlight** and the **Any iOS Device** destination, then choose **Product → Archive**. In Organizer, validate the archive and upload it to App Store Connect. Set `RB_TESTFLIGHT_BUILD_NUMBER` in the local xcconfig for subsequent uploads. Use the standard App Store Connect upload to keep external testing available. [Apple’s upload guide](https://developer.apple.com/help/app-store-connect/manage-builds/upload-builds/)
5. After the build finishes processing, complete any [export compliance questions](https://developer.apple.com/help/app-store-connect/test-a-beta-version/provide-export-compliance-information-for-beta-builds/). Add the build in TestFlight to a group of [internal testers](https://developer.apple.com/help/app-store-connect/test-a-beta-version/add-internal-testers/) and install it on the owner’s phone.

To inspect a local archive or exported IPA before upload, run `python3 ios/check_testflight_archive.py /path/to/Arby.xcarchive` from the repo root. Pass `--bundle-id` if you registered a different beta identity. The checker confirms the beta host, both bundles and build numbers, the app group name in their metadata, and privacy manifests. Organizer validates the signature and provisioning.

### Upload from GitHub Actions

The protected `arby-testflight` environment on GitHub is restricted to the main branch. It holds the following settings for the app and Share extension. Existing releases reuse them.

| Environment variables | Environment secrets |
| --- | --- |
| `APPLE_TEAM_ID`, `ASC_KEY_ID`, `ASC_ISSUER_ID` | `ASC_PRIVATE_KEY` with the contents of the App Store Connect upload key |
| | `DISTRIBUTION_P12_B64` with the base64-encoded Apple Distribution certificate and private key, plus `DISTRIBUTION_P12_PASSWORD` |
| | `APP_PROFILE_B64` and `SHARE_PROFILE_B64` with the base64-encoded App Store Connect distribution profiles for the two targets |

1. As the repository owner, start [Upload Arby Beta to TestFlight](https://github.com/alexisfortini/arby/actions/workflows/testflight.yml) on `main`. Leave the number blank to use the workflow run number. Override it only if a manually submitted number would collide. Leave upload enabled for a release. Disable it for a signed dry run.
2. The runner signs the app and Share extension and inspects both the archive and the final IPA. The upload supplies its actual marketing version and build number to a separate job. The second job uses only the existing App Store Connect credential.
3. The job waits for the exact iOS build to become valid. It verifies export status and grants access only to the existing **Arby Internal** group if needed. It never creates groups, invites testers or submits a public release. It succeeds only when Apple reports both `IN_BETA_TESTING` and `Arby Internal assigned true`.

**If Apple takes longer than the job window**, use [TestFlight status](https://github.com/alexisfortini/arby/actions/workflows/testflight-status.yml) on main with the exact version and build. By default it only reads the status. Select **Resume internal distribution** to finish the same upload. This avoids a second upload. If Apple requests a new declaration, an [Account Holder, Admin or App Manager](https://developer.apple.com/help/app-store-connect/test-a-beta-version/provide-export-compliance-information-for-beta-builds/) can review it under TestFlight → iOS → Manage. The workflow never changes Apple’s answers through the API. Build 3 has an individual declaration. Build 4 carries the approved setting below in both targets.

[Apple upload guide](https://developer.apple.com/help/app-store-connect/manage-builds/upload-builds/) · [GitHub signing guide](https://docs.github.com/en/actions/how-tos/deploy/deploy-to-third-party-platforms/sign-xcode-applications)

### Export review

2.12.0 changes navigation, search and appearance. No new dependencies, encryption, domains, capabilities or Share extension changes. Search uses the existing authenticated WebKit session.

For 2.11.0 the only additions to the reviewed import list are Apple’s PhotosUI and ImageIO. They select a single image and downsample it locally for Vision. Arby passes only explicitly inserted text into the draft. The Share extension, signing capabilities, encryption and networking libraries are unchanged.

The owner approved `ITSAppUsesNonExemptEncryption` set to Boolean `false` for the app and Share extension while Arby uses only Apple’s built-in encryption, including HTTPS through WebKit and Foundation. This [Apple setting](https://developer.apple.com/help/app-store-connect/test-a-beta-version/provide-export-compliance-information-for-beta-builds/) normally removes the export prompt for subsequent uploads. It does not change encryption in the app.

Before signing, review changes to encryption, linked libraries and dependencies in both targets. The source check flags unreviewed Swift imports and project dependencies. Update the reviewed set for a harmless dependency after checking its behavior. If app code or any dependency changes the scope, stop the release and obtain a new owner decision before updating the declaration and checks. A source scan cannot detect every change. The release job also verifies the Boolean in both built bundles and the exported IPA, then checks Apple’s recorded answer.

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
3. For Debug device testing, set the beta identifier in `Config/Debug.local.xcconfig`. For an archive built for beta distribution, select the [Arby TestFlight scheme](#first-testflight-build) and set its local signing team separately.
4. For public App Store distribution, use the **RBKitchen** scheme and set `RB_HOST` to the permanent production hostname in `Config/Release.local.xcconfig`. Verify `Site.base` resolves and `Site.accepts` matches the production origin.
5. For native passkeys, set the **server** `ARBY_APPLE_APP_ID` to the registered identifier Apple signs, typically `TEAMID.bundle.id`. Check `https://<host>/.well-known/apple-app-site-association` directly for JSON `webcredentials.apps` containing that identifier. Test password sign-in first. Reinstall and test passkeys on a device after Apple has fetched the file. [Associated domains](https://developer.apple.com/documentation/xcode/supporting-associated-domains) · [Passkeys](https://developer.apple.com/documentation/authenticationservices/supporting-passkeys)
6. Review the app and extension versions, purpose strings, and privacy manifests against the archive. Use Organizer to validate the signed archive. [Apple distribution](https://developer.apple.com/documentation/xcode/distribution)

## What to check on hardware

| Flow | Expected behavior |
| --- | --- |
| New kitchen | The web workspace loads through HTTPS and opens sign-in. Register a fictional account. Ask Arby for a drink without setting up Pantry, edit the draft and review it before saving. Test quick app switching, keyboard, bottom inset, notch and rotation. |
| Ask | Start a new chat and check the illustration changes. Confirm the credit stays under each quote, the composer clears the five tools and × from Pantry reopens the same conversation. Check short titles in Chat history. |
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

- [AgentBridge](Kitchen/AgentBridge.swift) and [native-agent.js](../app/web/static/native-agent.js) negotiate a document-specific session after sign-in. WebKit owns the transcript, provider consent, request IDs, storage and kitchen actions. SwiftUI supplies the measured navigation and input surfaces. An old build or an unacknowledged session retains the complete web controls.
- [KitchenNavigation](Kitchen/KitchenNavigation.swift) shows the header and left drawer. New replays Ember and Search opens grouped matches from the current kitchen. WebKit holds the destinations. The native panel sends only the identifier of a current result. RBPalette/1 synchronizes the window with light, dark or system appearance. [AgentComposer](Kitchen/AgentComposer.swift) handles draft editing, photo text review, model and effort, and the handoff to live voice. Test with the keyboard open, after returning from a tool, and after dismissing a sheet.
- Run the [native Agent flow](../tools/native-agent-flow.cjs) against the isolated QA server to exercise the page protocol. Run the iPhone simulator suite separately. A real phone is needed for the keyboard, photo picker, safe areas and speech.

- `Kitchen/KitchenWebView.swift` embeds the authenticated web workspace and forwards only supported main-frame actions from the configured origin. External destinations use iOS. `app/web/static/ios-ui.js` provides the matching page-side bridge. Cross-check [WebKit message handlers](https://developer.apple.com/documentation/webkit/wkscriptmessagehandler).
- `Share/ShareViewController.swift` accepts a URL or selected text. `Shared/KitchenFiles.swift` stores one protected file per item. Shared captures belong to the device until imported or removed. Open and review them on a private device. See Apple’s [Share extension guide](https://developer.apple.com/library/archive/documentation/General/Conceptual/ExtensibilityPG/Share.html) and [file protection](https://developer.apple.com/documentation/foundation/fileprotectiontype/complete).
- `Kitchen/Camera.swift` uses VisionKit and Vision for text capture. Native OCR is separate from optional provider-powered photo analysis in the web editor. Verify [Vision text recognition](https://developer.apple.com/documentation/vision/recognizing-text-in-images) for the devices and languages you offer.
- `Kitchen/TimerAlerts.swift` handles one-time device alerts for individual timers only after an explicit tap. Confirm how independent timers are identified and cancelled on real hardware. Compare [Apple’s authorization guidance](https://developer.apple.com/documentation/usernotifications/asking-permission-to-use-notifications) and [local scheduling](https://developer.apple.com/documentation/usernotifications/scheduling-a-notification-locally-from-your-app). No push service, server request or kitchen text is needed. Timer delivery depends on system settings. Keep a separate timer for anything time-critical.
- `Kitchen/OfflineList.swift` stores an explicit copy and pending checkmarks. The server checks kitchen identity and item versions before applying them. Other screens need connectivity. A device copy can remain available offline before the next authenticated navigation. Anyone with access to an unlocked phone can see it.
- `Kitchen/StoreLab.swift` is compiled only for Debug. It requires a verified Xcode environment and exercises three simulated products plus restore. Household Arby Pro is proposed at $4.99 per month or $49.99 per year after beta. The $2.99 monthly alternative uses personal provider keys with no included hosted usage. Test a trial only after beta. The simulation grants no server access or real entitlement. Confirm the local fixture is absent from Release. Verify account-specific model consent and limits independently. A connected provider may charge its own account holder.

Coordinate the release checklist and privacy review with the project owner before distribution.
