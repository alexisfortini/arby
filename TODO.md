# Arby redesign

[Design brief](docs/design/README.md) · [Interactive review](docs/design/index.html) · [PDF boards](docs/design/directions.pdf) · [Developer checks](DEVELOPMENT.md#verify-a-change) · [TestFlight](ios/README.md#first-testflight-build)

## Design decision

- [x] Prepare three visual directions for Home, Conversation and Cooking in light and dark mode. [View the Home comparison](docs/design/home.png).
- [ ] Compare Zest, Edition and Ember. Record the chosen direction below before implementation.

| Decision | Record |
| --- | --- |
| Product direction | Approved. Preserve the orange identity, rotating produce, chef quote and composer below. |
| Visual foundation | Pending review |
| Details to borrow from other concepts | Pending review |
| Decision date and reviewer | Pending review |

The current beta already has five tabs, an inline voice composer, saved-recipe choices, editable drafts, a cooking queue, step timers and a SwiftUI shell. Build on those features. Mark work complete after checking the result and link the relevant review or test evidence here.

## 1. Shared design system

- [ ] Capture the current phone and desktop journeys with a fictional kitchen. Record taps from opening Arby to choosing a dish, cooking it and resuming it.
- [ ] Apply the chosen light and dark colors, type, spacing, radii and icon rules from the [visual specifications](docs/design/README.md#starting-visual-specifications) to shared controls first.
- [ ] Check contrast, focus, 44 pt targets, large text, reduced motion and reduced transparency in buttons, lists, sheets and navigation.

## 2. Home, navigation and composer

- [ ] Refine illustration, quote, credit and spacing. Check every illustration and long quotes on short phones.
- [ ] Consolidate the header and add the searchable sidebar with recent and pinned chats. Keep New chat explicit, preserve the six-hour resume window and respect a deliberately fresh chat across reloads.
- [ ] Shorten Shopping and Cooking to Shop and Cook. Verify stable tabs at the bottom on phones and the top on desktops, with each screen’s state preserved.
- [ ] Replace chips with two or three personal suggestion rows. Use permitted context, cached ideas and a local fallback. Opening Home should incur zero generation requests.
- [ ] Check keyboard alignment, paste, expansion, attachment removal, dictation, inline voice, Send, Stop, compact model and effort selection, and Preferences. Confirm focus alone leaves the composer size stable.
- [ ] Review the first working Home screen on iPhone with the keyboard open and closed, beside the chosen mockup. Resolve spacing and interaction issues before expanding to other screens.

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
- [ ] Confirm a new cook can ask for ideas, plan and shop with an empty pantry.

## 6. Cooking

- [ ] Offer Done, Cook or Resume for each item and keep finished and past items out of the queue. Show future dates below today.
- [ ] Put relevant quantities beside the current instruction. Check timed phrases, multiple timers, Next, Back, overview, read-aloud, hands-free control and Stay awake.
- [ ] Build the mini-player. Leave for Shop during a timed step, then return in one tap to the same recipe, step and remaining time. Check a session without a timer too.

## 7. Native iPhone polish

- [ ] Move navigation, sheets, keyboard handling and cooking controls into SwiftUI incrementally. Verify one visible set of controls and consistent state across native and web views.
- [ ] Tune transitions, completion haptics, swipe actions, long-press alternatives, short empty states and focus restoration. Check camera, sharing and microphone permission fallbacks.
- [ ] Evaluate Live Activities and Dynamic Island timers as a follow-up once background and lock-screen behavior is reliable.

## 8. Usability and TestFlight

- [ ] Run the [developer checks](DEVELOPMENT.md#verify-a-change) for affected flows. Capture light and dark screenshots on compact and large phones, landscape, narrow desktop and wide desktop.
- [ ] Follow the [first TestFlight build guide](ios/README.md#first-testflight-build) once the team is active. Verify capabilities and signing, validate the archive, upload, confirm processing and install through internal testing.
- [ ] Complete [real iPhone checks](ios/README.md#what-to-check-on-hardware) in Safari and the installed app. Include VoiceOver, large text, keyboard, interruptions, voice, screen lock, multiple timer alerts and offline shopping.
- [ ] Observe a first-time tester choosing a meal, revising a plan, shopping and resuming a cook without coaching. Compare taps and hesitation against phase 1. Fix blockers, repeat affected tasks and record the tested build before expanding the beta.
