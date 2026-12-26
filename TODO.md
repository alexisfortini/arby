# Arby redesign

[Design brief](docs/design/README.md) · [Interactive review](docs/design/index.html) · [PDF boards](docs/design/directions.pdf) · [Developer checks](DEVELOPMENT.md#verify-a-change) · [TestFlight](ios/README.md)

## Design decision

- [x] Prepare three visual directions for Home, Conversation and Cooking in light and dark mode. [View the Home comparison](docs/design/home.png).
- [x] Compare Zest, Edition and Ember and choose the visual foundation.

| Decision | Record |
| --- | --- |
| Product direction | Approved. Preserve the orange identity, rotating produce, chef quote and composer below. |
| Visual foundation | Ember with a slow orange gradient on Home and a static fallback |
| Details to borrow from other concepts | Zest’s quieter controls on the other tabs. Keep one type family throughout. |
| Decision date and reviewer | 2026-12-22 · Product owner |

## 2.12.0 · Sidebar, Search and iPhone appearance

- [x] Replace the native history sheet with a left drawer. Keep New and Search above the five kitchen tools and preserve swipe actions, chat history and account access.
- [x] Match the iPhone window, header, keyboard margins and drawer to the selected appearance. Keep the chef credit and illustration visible while typing when space permits.
- [x] Start the 3.6-second Ember animation when Home is ready. Replay on New, even on an empty Home, and on foreground return. Honor both motion controls.
- [x] Search the current kitchen and the member’s conversations without a model call. Rank and group matches, support accent-insensitive terms and open the relevant item.
- [x] Verify the [isolated web beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat) on revision arby-00083-ret. WebKit confirmed version, password sign-in, native draft sync, New animation restart and Search with a disposable account. Public traffic stayed unchanged.
- [x] Run the [unsigned compatibility simulator suite](https://github.com/alexisfortini/arby/actions/runs/51983423708). All 13 tests passed on the release commit.
- [x] Verify the [signed 2.12.0 (5) upload and Arby Internal assignment](https://github.com/alexisfortini/arby/actions/runs/51988786092). The app and Share extension both use iOS SDK 27.1. Apple confirmed internal testing. No SDK exception was needed.
- [ ] On iPhone, test dark Arby on a light phone and the reverse. Open and close both keyboards, press New twice and search a recipe ingredient, a chat message and a shopping item. Confirm the drawer slides in from the left.

## 2.11.0 · Native Agent and conversations

- [x] Phase 1. Add a SwiftUI header, kitchen sheet, searchable and pinned history, swipe and long-press actions, and a visible menu alternative. Keep the existing Ember artwork, quotes and five kitchen destinations.
- [x] Phase 2. Add a native multiline composer, expanded editor, model and effort sheet, reviewed photo text, recipe scan and Send, Stop and Voice controls. Sync draft changes with the same web conversation and keep older builds functional.
- [x] Phase 3. Format replies while they arrive, preserve reading position and add Jump to latest. Separate unsaved proposals from saved changes and condense repeated dates while retaining individual edits.
- [x] Check native control handoff, fresh chats, interruption recovery and older phone compatibility using disposable WebKit accounts. Run both deployment entry points against offline success and failure fixtures.
- [x] Ship [the isolated 2.11.0 web beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat). Confirm version, sign-in, native handshake and draft synchronization, recipes, chat, voice with simulated speech, Pantry, Plan, Shop and usage controls. Remove disposable accounts and preserve public traffic.
- [x] Upload [2.11.0 (4)](https://github.com/alexisfortini/arby/actions/runs/51909491274) with iOS SDK 27.1 in both targets. Apple confirmed internal testing and the Arby Internal assignment. No invitations or public release.
- [ ] Physical iPhone check. Try a long recipe with large text and the keyboard open. Insert or discard photo text. Switch kitchen tools and return to a draft. Pin and rename a chat, interrupt a reply, then try voice. Confirm a single header and composer, the correct keyboard clearance and no missing kitchen activity.
- [ ] Rehearse crab cakes. Save the original for two, plan four servings tonight, then confirm that Cook shows the scaled amounts and the original remains unchanged.

## 2.10.5 · Chef quotes and produce illustrations

- [x] Give all nine existing produce drawings one orange ink and canvas-colored cutouts. The dark Agent welcome uses pure black.
- [x] Bring back a broad chef quote rotation with short, attributed excerpts. Sources are recorded in [the quote catalog](app/web/chef_quotes.py).
- [x] Draw art and quotes independently. Rotate each collection without repeats within a cycle and preserve the pairing when returning from a kitchen page.
- [ ] Confirm the contrast and attribution on a physical iPhone.

## 2.10.4 · Visual hierarchy, contrast and kitchen polish

- [x] Unify the light-mode accent palette on WCAG AA vermilion (`#C63A15`) with white button labels, deeper dark-mode focus/action contrast, and Forced Colors button borders.
- [x] Quiet tool navbar buttons and unpinned sidebar pin icons; add clear placeholders on Plan, Shopping, and Pantry quick-add bars.
- [x] Group Plan, Shopping, and Pantry rows inside unified rounded cards; align photo-less Plan rows with matching icon tiles, tighten Shopping above the fold, align Recipes card footers, add Pantry `On hand` pills, and parse units like `block`, `head`, `stalk`, and `sprig`.
- [ ] Verify updated contrast, placeholders, and grouped cards on a physical iPhone.

## 2.10.3 · Composer shape

- [x] Balance the portrait composer’s side and bottom insets, align its lower corners with the round controls, and tighten the text row.
- [ ] Verify the resting position, rounded corners and keyboard transition on a physical iPhone.

## 2.10.2 · iPhone spacing and chat navigation

- [x] Give the resting composer a shared bottom clearance on Home and in conversations. Use compact spacing once the keyboard opens.
- [x] Move New chat and Search chats to the top of the sidebar as orange-icon rows. Remove the New chat button from the conversation header.
- [ ] Check the composer and sidebar on the physical iPhone in light and dark mode.

## 2.10 · Agent, cards and cooking refinement

[Full plan and acceptance criteria](docs/design/CRAB_CAKE_REVIEW.md)

- [x] Move the five orange kitchen links to the sidebar and preserve the conversation on return.
- [x] Put relevant kitchen activity above the composer and protect timers and progress when dismissed.
- [x] Simplify cards to one action row and keep full inspection, editing, Undo and selection available.
- [x] Keep one actionable version of a revised draft and independent quantities for the library and tonight.
- [x] Keep the composer aligned with the iPhone keyboard and preserve the reading position.
- [x] Smooth the Ember gradient and check reduced motion.
- [x] Fix header and card spacing at narrow widths and larger text sizes.
- [x] Default Cook to Overview and simplify guided controls while preserving deliberate progress.
- [x] Shorten routine replies and verify the crab cake flow with a fictional recipe.
- [x] Publish [2.10.1 to the isolated beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat). Validate the crab cake regression, desktop navigation and chat recovery, and the WebKit keyboard geometry, meal planning, cooking and voice flows.
- [ ] On the physical iPhone, check the keyboard transition and accessory bar, VoiceOver, and legibility from across the counter. Try opening Cook and returning to the same Agent conversation with a timer running.

## 2.9.6 · Sponsored beta testing

- [x] Replace the proposed $5 with **200 credits ($2) per invited account** and an **800 credit ($8) shared monthly limit**. Reserve before each paid request and reconcile reported token counts. Keep owner-funded calls separate from personal keys. See [budget and consent](docs/design/FRIENDS.md#how-the-budget-works).
- [x] Offer priced models from all four connected providers. Default to Gemini 4 Helium with Medium effort for text and Low for voice. Offer Neon for direct comparisons. Keep Recipy disconnected.
- [x] Add helpful and unhelpful ratings to replies and aggregate sponsored results by model for the owner.
- [ ] Run a supervised test with one consenting account. Check each provider’s report against the usage breakdown for text, cached input, reasoning, voice, a photo and a cancelled request. Verify pending holds. Recheck rates and controls when providers change their billing.
- [ ] Compare Helium and Neon on the same saved recipes. Check quantities, substitutions, skipped steps, time to answer, cost and ratings before changing the default. Invite the next friends after checking real bills.
- [ ] Revisit newer sponsored Grok models when reasoning is bounded. Keep provider-side budgets in place.

## 2.9.4 · Cooking and friend onboarding

[Owner and tester walkthrough](docs/design/FRIENDS.md) · [Check the running version](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/settings?tab=system)

- [x] Show separate web and iPhone versions in About. Offer an explicit refresh without interrupting drafts, timers or cooking.
- [x] Improve Cook with larger text, visible step progress and ingredient totals. Improve native restart, scanning, sharing and offline shopping feedback.
- [x] Make Google Helium available only to invited, consenting testers in their own kitchen. The 2.9.6 spending ledger supersedes the original fixed credits. Keep personal provider choice.
- [x] Add secure sender validation, an owner inbox test and passkey guidance. Keep recovery email off until configured.
- [ ] Save a dedicated sender in Administration. Confirm test delivery, request a real reset, sign in on another device and check that the link cannot be reused.
- [ ] Verify a single supervised invitation through acceptance, usage counters and revocation. Confirm Google billing limits before wider testing.
- [x] Publish [web beta 2.9.4](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat). Verify both disposable accounts are removed after testing sign-in, uninvited access, recovery options, meal selection, planning, shopping, large cooking text and About.
- [x] Sign and [upload 2.9.4 (3)](https://github.com/alexisfortini/arby/actions/runs/51399342185) with the Intel Mac fallback. Apple confirmed the upload. See the SDK deadline below.
- [x] Pass the [iPhone Simulator run](https://github.com/alexisfortini/arby/actions/runs/51399168202) with 10 tests and zero failures. The backend suite passed all 224 tests.
- [x] Confirm Apple processed build 3 as VALID. The owner approved “None of the algorithms mentioned above” for this build only.
- [x] Apple accepted the owner’s export answer and [confirmed 2.9.4 (3) is in testing for Arby Internal](https://github.com/alexisfortini/arby/actions/runs/51419436120/attempts/2). No external testers added.
- [x] Automate build numbering, processing checks and Arby Internal assignment. Add a [resume option](https://github.com/alexisfortini/arby/actions/workflows/testflight-status.yml) for existing builds. Keep normal web updates independent of native signing.
- [x] Include the owner-approved [export setting](ios/README.md#export-review) for both targets while encryption remains limited to Apple’s built-in features. Check the source, archive and exported IPA. Revisit the decision if that changes.
- [ ] Verify build 3 in TestFlight on a physical iPhone. Check a cold start, background and resume, offline list, timer notifications, import review and VoiceOver. Check external testing separately.
- [ ] Try a known crab cake recipe. Compare quantities, binder, chilling and instructions against the original through Shop and Cook. Observe two other cooks without coaching.
- [ ] Start with private imports and a small reviewed collection. Compare uncited suggestions with sourced ones before adding any free API. Defer paid licenses.

## 2.9.3 · First friends beta

[Menu review and test script](docs/design/FRIENDS.md) · [Recipe sourcing options](docs/RECIPE_SOURCES.md)

- [x] Align the five phone shortcuts with the composer on Home and in a conversation. Show the active tool only when open.
- [x] Add swipe shortcuts with tap alternatives across history and all five tools. Verify confirmation, Undo, recipe recovery and filtered shopping checks.
- [x] Review secondary menus, group capture and account actions, separate shopping dates and make Weekly defaults open an editable Agent prompt.
- [x] Verify a new Built-in account can get three starter choices, plan one, shop and open cooking without setting up a pantry, library or API key.
- [ ] Before sending a self-serve invite, verify real password reset email delivery, sign-in on another device and the intended AI access with a non-owner account. Keep the first test supervised until recovery works.
- [ ] On iPhone, check swipe versus scroll, tapping to dismiss, the return to Agent, touch targets with larger text, VoiceOver, lock-screen timer alerts and offline shopping. Verify external TestFlight access separately.
- [ ] Watch two first-time cooks complete dinner without coaching. If either has trouble returning to Agent, test a labeled return control before changing the five destinations.
- [ ] Separate the calendar’s custom view length from the weekly draft length. Verify mixed weekday drafts with Built-in and a connected model.
- [ ] Evaluate cited, tested recipes and technique notes against a small set of real meals. Review provider terms, costs and attribution before enabling new services.

## 2.9.2 · Web update for TestFlight build 2

- [x] Keep the five tools at the bottom on phones and at the top on desktop. Extend the Home gradient to 35% of the small viewport, capped at 360px. Keep the chef credit and remove the enclosing quotation marks.
- [x] Hold the reading position when a streamed response finishes. Mask scrolling text below the composer.
- [x] Add conditional passkey suggestions, password manager hints and standard icon paths. Keep manual sign-in and passkey recovery available.
- [x] Keep Plan manual. Route old planning links to an editable question in Agent without sending it.
- [x] Curate the model menu by connected provider. Use Helium with Medium effort for new automatic Google chats and Low for live Helium turns. Preserve pinned choices and the current recipient. Show the selected model and supported effort in voice mode.
- [ ] On a real iPhone, check one-handed tab switching, long replies, the keyboard and scrolling with an active timer. Test Passwords and Google Password Manager with a fresh Arby account.
- [ ] Choose an owned domain for Arby. Plan DNS, HTTPS, Apple association, a signed build, login fallback and passkey re-enrollment before switching hosts.
- [ ] Time Helium on a real phone at Low and Medium. Compare end of speech to first audible reply, including recognition and playback, using the same short kitchen questions.

## 2.9.0 · Agent is Home

The owner chose the five kitchen destinations over a combined Groceries tab. Agent is the default view. Opening a destination fills the screen, selects just that tool and gives the cook a consistent × back to Agent. Keep manual paths available. The eleven work items below supersede the original navigation and palette choices in the historical phases.

1. Neutral light and dark surfaces with the logo’s red and orange as the only interface hues.
2. Home-only glow in the lower 30%, one short drift and a fade after the first reply. Keep a chef credit under every quote.
3. Plan, Recipes, Pantry, Shop and Cook above the current conversation. Preserve drafts, position and the six-hour resume rule.
4. Consistent sign-in, registration, passkeys, recovery and first visit. Validate delivery separately from recovery form behavior.
5. Align native surfaces, web type, touch targets, safe areas and headers.
6. Remove redundant cards, heavy dividers, duplicate links and instructional clutter.
7. Give conversations short titles as part of the reply. Preserve manual names. Simplify actions, progress, previews and editable drafts.
8. Give every tool a clear job and a direct, editable path back to Agent.
9. Resume cooking above navigation from a step or timer, including sessions without countdowns.
10. Add interruptible transitions, native haptics and touch feedback with accessibility fallbacks.
11. Keep setup optional. A new cook can try an idea with no inventory, preferences or provider key.

### Build 2 checklist

- [x] Implement the eleven items above for the internal beta. Keep the same kitchen routes in the web app and iPhone shell.
- [x] Check the Python suite, Chrome and WebKit flows, accessibility and native project settings. Verify recovery of pending replies without a duplicate send and isolation between signed-in users during streaming.
- [x] Push [the release](https://github.com/alexisfortini/arby/commit/b17b6ca36e6c6f080c882fc1464141b4b9c43607) and deploy the [isolated beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/). Verify sign-in, plan editing, saved recipe suggestions, account limits and persistence in WebKit and Chrome. Remove the fictional accounts.
- [x] [Sign the app and Share extension and upload build 2](https://github.com/alexisfortini/arby/actions/runs/51226539810).
- [x] Verify the signed archive and Apple processing. Apple lists **2.9.0 (2) · Testing** in [Arby Internal](https://appstoreconnect.apple.com/apps/6850923112/testflight/ios). The owner-approved export declaration applies to build 2 only. No external testing or App Store submission.
- [ ] Test the on-device keyboard, larger text, cooking interruptions, passkeys, haptics and voice. Check a live model title, a manual rename, a generated draft and an explicitly fresh chat.
- [ ] Configure a transactional email sender and verify delivery separately. Passkey recovery needs a passkey already enrolled on the account.
- [ ] Monitor calendar Undo for a Firestore commit error. The first hosted run returned HTTP 500 on `kitchen.undo` with `InvalidArgument`. The next three runs passed, including five additional create, reopen and Undo cycles. Repeat with `RB_VERIFY_UNDO=1` on the disposable beta test only. Capture a sanitized failure category if it recurs.
- [x] Move the native build and signing workflows to Xcode 27. Require iOS SDK 27+ for both the app and Share extension in the archive and exported IPA. Keep the iOS 17 minimum. Apple accepted builds 2 and 3 with SDK notice ITMS-90725 for April 2027.
- [x] Validate the first signed Xcode 27 upload. The [build 4 upload log](https://github.com/alexisfortini/arby/actions/runs/51909491274) contains no ITMS-90725 warning. Apple confirmed processing and group distribution.

**Device gate** · Test the new flow on build 4 before wider distribution. Use the [iPhone walkthrough](docs/design/README.md#iphone-review). Record device-only results separately from local tests. Live Activities and Dynamic Island remain follow-up investigations.

## Earlier phase checklist and further validation

## 1. Shared design system

- [x] Capture the current phone and desktop journeys with a fictional kitchen. Record taps from opening Arby to choosing a dish, cooking it and resuming it.
- [x] Apply the chosen light and dark colors, type, spacing, radii and icon rules from the [visual specifications](docs/design/README.md#starting-visual-specifications) to shared controls first.
- [x] Check contrast, focus, 44 pt targets, large text, reduced motion and reduced transparency in buttons, lists, sheets and navigation.

## 2. Home, navigation and composer

- [x] Refine illustration, quote, credit and spacing. Check every illustration and long quotes on short phones.
- [x] Consolidate the header and add the searchable sidebar with recent and pinned chats. Keep New chat explicit, preserve the six-hour resume window and respect a deliberately fresh chat across reloads.
- [x] Shorten Shopping and Cooking to Shop and Cook. Give Pantry its own destination. Verify stable tabs at the bottom on phones and the top on desktops, with each screen’s state preserved.
- [x] Replace chips with two or three personal suggestion rows. Use permitted context, cached ideas and a local fallback. Opening Home should incur zero generation requests.
- [x] Check keyboard alignment, paste, expansion, attachment removal, dictation, inline voice, Send, Stop, compact model and effort selection, and Preferences. Confirm focus alone leaves the composer size stable.
- [ ] Review the first working Home screen on iPhone with the keyboard open and closed, beside the chosen mockup. Resolve spacing and interaction issues before expanding to other screens.

**Interaction baseline.** Using the same three fictional saved recipes on v2.7.1 and v2.8.0, both mobile WebKit (390 px) and desktop Chrome (1280 px) took three taps or clicks from a ready Home screen to cooking. Focus the field, send the typed question, then choose Cook. With a timer running, returning from Shop took one tap. These counts exclude typing, authentication and setup.

Browser coverage includes [layout, animation and tab state](tools/viewport-flow.cjs), [search and pins](tools/ask-library-flow.cjs), [chat recovery](tools/chat-recovery-flow.cjs), [print previews](tools/print-flow.cjs), [speech simulation](tools/voice-flow.cjs), [enlarged text](tools/long-flow.cjs) and [all nine illustrations](tools/produce-flow.cjs). Check the real iPhone separately.

## 3. Conversation and interactive replies

- [ ] Present saved and generated ideas in comparable rows with clear sources, previews and a direct Cook action. Verify both “dinner in 20 minutes” and “only from my PDFs” when the library has no match.
- [ ] Make plan revisions update one compact schedule. Expose selection and bulk tools in Edit. Check that a manual change and a skipped item survive a spoken revision, approval and Undo.
- [ ] Check each contextual button against valid destinations, current permissions and shared sources. Verify editable follow-ups, deliberate approval of changes and a single reply after navigating away and back.

## 4. Recipes

- [ ] Design the cookbook, favorites, collections, recently added and recently cooked views. Test plain-language search alongside ingredient, cuisine and time filters.
- [ ] Review PDF, link, photo, pasted and handwritten entries. Preserve the source, original instructions and yield. Use authentic photos or a typography-led layout.
- [ ] From a recipe, change servings, cook immediately or add to a chosen date. Verify that starting a recipe alone creates no calendar entry.

## 5. Plan, Shop and Pantry

- [ ] Make the timeline easy to navigate by swipe, tap and keyboard. Test two drinks at the same time, an untimed snack, repeats and moving one item without changing its neighbors.
- [ ] Simplify grouped shopping and pantry entry. Test optional quantities, staples, quick checkmarks, Undo, offline reconciliation and recovery from a failed save.
- [x] Confirm a new cook can ask for ideas, plan and shop with an empty pantry in browser tests. Observe actual cooks separately.

## 6. Cooking

- [x] Offer Done, Cook or Resume for each item and keep finished and past items out of the queue. Show future dates below today.
- [ ] Put relevant quantities beside the current instruction. Check timed phrases, multiple timers, Next, Back, overview, read-aloud, hands-free control and Stay awake.
- [x] Build the mini-player. Leave for Shop during a timed step, then return in one tap to the same recipe, step and remaining time. Check a session without a timer too.

## 7. Native iPhone polish

- [ ] After device review of native navigation and composer, assess which additional sheets and cooking controls should move to SwiftUI. Keep one visible set of controls and consistent state across native and web views.
- [ ] Tune transitions, completion haptics, swipe actions, long-press alternatives, short empty states and focus restoration. Check camera, sharing and microphone permission fallbacks.
- [ ] Evaluate Live Activities and Dynamic Island timers as a follow-up once background and lock-screen behavior is reliable.

## 8. Usability and TestFlight

- [ ] Run the [developer checks](DEVELOPMENT.md#verify-a-change) for affected flows. Capture light and dark screenshots on compact and large phones, landscape, narrow desktop and wide desktop.
- [x] Follow the [first TestFlight build guide](ios/README.md#first-testflight-build) once the team is active. Verify capabilities and signing, validate the archive, upload, confirm processing and install through internal testing.
- [ ] Complete [real iPhone checks](ios/README.md#what-to-check-on-hardware) in Safari and the installed app. Include VoiceOver, large text, keyboard, interruptions, voice, screen lock, multiple timer alerts and offline shopping.
- [ ] Observe a first-time tester choosing a meal, revising a plan, shopping and resuming a cook without coaching. Compare taps and hesitation against phase 1. Fix blockers, repeat affected tasks and record the tested build before expanding the beta.
