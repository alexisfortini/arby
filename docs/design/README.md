# Arby design brief

[Interactive gallery](index.html) · [Six-page comparison](directions.pdf) · [Implementation checklist](../../TODO.md) · [First friends beta](FRIENDS.md) · [Current beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/)

**Agent is Home.** The sidebar slides in from the left. New and Search lead, followed by Plan, Recipes, Pantry, Shop and Cook. Each opens as a full-screen tool with a × back to the conversation. A relevant activity can sit above the composer. See the [approved iPhone refinement plan](CRAB_CAKE_REVIEW.md) for navigation, cards, keyboard and cooking.

**Ember is the approved direction.** The beta uses its animated orange gradient on Home, with Zest’s quieter controls across the kitchen. One type family ties the tabs together. The other boards remain references. [Review the build on an iPhone](#iphone-review).

Download `index.html` and open it in a browser. It works offline. Switch between Home, Conversation and Cooking, then compare light and dark appearances. Select a phone to enlarge it. Use the heart to choose a favorite for each screen, then **Copy picks** to share your choices. Picks stay in that browser when local storage is available.

![Three Arby Home concepts with hand-drawn orange, pear and strawberry illustrations](home.png)

These are static iPhone mockups inside an interactive review tool. They use Arby’s original wordmark, produce illustrations and Jacques Pépin greeting. All three follow the same sample request for dinner for two in 20 minutes, using recipes from [Arby’s starter collection](../../app/core/inspiration.py). The cooking view shows a 10-minute sauce timer with 6:42 remaining.

| Direction | What to look for |
| --- | --- |
| **Zest** · Quiet iOS | Can you spot the next action immediately and still recognize Arby? |
| **Edition** · Personal cookbook | Does the illustrated recommendation help you choose? Is its source easy to find? |
| **Ember** · Immersive color | Does the warmth hold up in dark mode? Can you read the step from across the counter? |

Keep Ember’s large countdown as a reference for the later Cooking phase. Use the [decision log](../../TODO.md#design-decision) to track changes after the phone review.

## The experience to aim for

Open Arby with an empty pantry, ask for dinner in 20 minutes and compare three choices. Cook one immediately or put it on any day. Adjust servings by hand or by voice. Check the shopping list during a simmer, then return to the exact step with the timer running. A single drink or snack should be just as easy.

### Home

Keep the orange gradient wordmark, rotating hand-drawn produce, chef quote and composer underneath. Let the illustration lead. Balance the lines, omit opening and closing quotation marks, and keep the chef credit visible. Use a real attributed quote at every phone size. Keep the author directly underneath. Let two small red and orange highlights drift across the bottom of the screen for 3.6 seconds once the screen is ready. Restart on every New, including on an already empty Home, and when returning from the background to idle Home. Keep the settled frame on return from a tool. Respect Reduce Motion and the account menu’s Animated background setting. Leave enough room for a long quote and larger text on a compact phone.

The quote list lives in [kitchen.py](../../app/web/kitchen.py). Include the author with each entry. The additional lines draw on Anthony Bourdain’s *Kitchen Confidential* and [Julia Child’s remark about people who love to eat](https://barrypopik.com/blog/people_who_love_to_eat_are_always_the_best_people_julia_child).

Use a single header with history at the left, the wordmark centered and the account at the right. In a thread, keep actions on the right. Keep New and account access in the sidebar. Match the header and keyboard margins to the current canvas. Keep the illustration and credit above the keyboard when space permits. Keep titles in history and the wordmark out of replies. Generate a short topic alongside the regular answer, with a local fallback. Keep user edits and avoid a second inference.

Search groups matches across chats, recipes, plans, pantry, shopping, cooking, history, ideas and settings. Use Command-K or Control-K on desktop. Select a match to jump to the relevant entry, with a brief highlight for rows and messages. Search stays within the signed-in kitchen and uses no AI credits.

Replace the suggestion pills with two or three left-aligned text rows and small icons. A shared ingredient, a favorite or the time of day can suggest a useful starting point. For example, offer a familiar smoothie in the morning, help use fresh basil at dinner, or finish the shopping list on a planning day. Only mention kitchen details the person has chosen to share. Cache suggestions during ordinary conversations and offer local ideas for a first visit. Rotate on New. Tapping a suggestion prepares an editable message and preserves existing text.

### Conversation

Keep the input in place on focus. Follow the keyboard, grow with the text and offer full-screen editing for a long paste. Use removable attachment previews, an inline voice waveform, Send while typing and Stop while waiting. Keep the model name short. Open the full choice, provider and effort together. Keep Preferences close to the composer and kitchen sources inside Preferences.

When someone asks for ideas, lead with one reason to choose a dish. Show comparable rows with name, duration, source and **Cook**. Open a preview for ingredients, servings and scheduling. Prefer real saved recipes. Honor a request limited to the cookbook. For a general search with no match, let the chosen provider offer clearly identified new ideas.

For a plan, show a compact schedule with **Add to plan** and **Edit**. Keep selection, timing, bulk changes and advanced controls inside Edit. Revise the same draft in place, preserving manual edits and excluded items. After approval show the result and Undo. Suggested buttons can open relevant app screens or prepare follow-ups. Changes to the kitchen need review.

### Cooking

Keep unfinished items for today first, then upcoming dates. Give a ready-to-eat snack a checkmark, a guided recipe **Cook**, and work in progress **Resume**. In the full-screen view, put the current instruction and relevant quantities together, with tappable durations, large Back and Next targets, hands-free controls, and a way to keep the screen awake.

Keep the cooking mini-player above the phone toolbar, including sessions without a timer. Show the dish, step and remaining time, for example **Rigatoni · Step 2 of 5 · 06:42**. One tap returns to that step, even with multiple timers or a paused session. A cook can start directly from Recipes and choose when to log the meal.

## The rest of the kitchen

| Area | Design direction |
| --- | --- |
| Navigation | Agent is the parent. Show **Plan · Recipes · Pantry · Shop · Cook** as equal tools. Float the tabs at the bottom on iPhone and keep them at the top on desktop. Preserve each destination’s scroll position, filters and draft. |
| Sidebar | A button or swipe opens the full-height left drawer with New, Search, the five kitchen tools, pinned and recent conversations and account controls. Group account and preference controls into familiar settings lists. |
| Recipes | Personal cookbook with favorites, collections, recent imports and recent meals. Search by ingredient, cuisine, time or plain language. Use verified photos, original sources and legible titles when a photo is missing. |
| Plan | Use Agent for AI planning. Old planning bookmarks prepare an editable message there. Use Plan directly for manual additions, edits and repeats. Swipe between dates or use visible controls. A timeline accepts any quantity of meals, drinks and snacks, including simultaneous entries and items without a time. |
| Shop and Pantry | Fast list entry, grouped groceries and immediate checkmarks with Undo. Offer pantry quantities and an easy “on hand” option. Let the cook skip inventory entirely. |

## Starting visual specifications

| Element | Starting point |
| --- | --- |
| Surfaces | Neutral `#FAFAFA` and `#0C0C0C`, including the native launch surface. Keep reading surfaces solid. Reserve translucency for navigation, the composer, menus and active timers. |
| Accent | Use the logo gradient from `#FF5660` to `#FF8736`, with `#FF714B` for actions. Keep status and selection legible using symbols and weight. Use contrast-tested variants for small text and button labels. |
| Type | Use the Apple system family on iOS, with DM Sans on other platforms. Use relative sizes, support text scaling and keep recipe titles in the same family. |
| Geometry | 16–20 pt phone margins, 44 × 44 pt minimum touch targets and 14, 22 or 28–30 pt radii. Use consistent lightweight symbols and subtle shadows on floating controls. |
| Feedback | Interruptible transitions, gentle completion haptics, bottom sheets that track the finger and quick, reversible edits. Provide visible alternatives to swipes and long presses. Keep empty states short. |

## 2.9.4 checks

- `app/web/templates/settings.html:72` · About identifies the active version. Check for updates explicitly or on resume. Preserve unsent input until the cook chooses to reload.
- `app/web/templates/cooking_mode.html:36` · Aa switches to larger text. Keep the current instruction prominent, distinguish recipe totals from step quantities and retain timer controls at small widths.
- `app/web/templates/admin.html:22` · Explain whose connection pays and how to revoke access. Show an invitation in the tester’s account only after an explicit grant. Follow the [friend walkthrough](FRIENDS.md).

## iPhone review

### Native Agent · 2.12.0

1. **Navigation.** Keep the wordmark centered. Open the kitchen from the leading menu. New and Search precede Plan, Recipes, Pantry, Shop and Cook. Open Search and find a chat by message, a recipe by ingredient and a grocery item hidden by filters. Confirm the right item opens and is briefly highlighted where applicable. Test pinned chats, swipe actions, long presses and their visible menu equivalents. Close a kitchen page to return to the same conversation.
2. **Composer.** Keep the draft above the keyboard, with a continuous 30-point corner radius and 44-point controls. Let the field grow with content. Move long edits into a full-screen editor on request. Keep the active kitchen strip and any recipient confirmation above the composer. Review photo text before insertion and review the draft before sending.
3. **Conversation.** Keep the transcript and reviewed actions shared with the web beta. Follow the end while reading there, preserve the reader's place when scrolling away, and offer one jump back. Give amounts, steps, repeated dates and unsaved changes enough structure to scan quickly. Announce the latest reply once.

The signed app enables native controls only after the page and the app agree on the session. Test browser and older-build behavior separately. Follow [the release checklist](../../TODO.md) for real-device checks.

Open [a fresh beta chat](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat?new=1) on your iPhone. Use your normal kitchen. No inventory setup is needed.

1. Open a fresh chat in light and dark mode. Keep the gradient in the bottom 42% of the screen, up to 410px. Tap **New** twice, including on an empty chat. Each time it should drift for 3.6 seconds, settle, then fade away when the first reply arrives. Toggle **Animated background** from the avatar to check the still version.
2. Tap a suggestion, edit it, then try a long paste. Set dark appearance inside Arby while iOS is light, then reverse them. Check that the header and keyboard margins match the canvas. Confirm the drawer enters from the left and the text stays legible throughout. Check that the composer stays above the keyboard, expands only on request and returns to normal when the keyboard closes.
3. Switch to Plan or Shop, type without submitting and return. Check that the text and selected day survive. Switch back to Agent.
4. Send a question, open the top-left menu, pin the chat, search for it and start a new chat. Reopen Home. Confirm you can still find the pinned chat without it opening automatically.
5. Switch through all five destinations. Close with × and verify the current chat, unsent draft, illustration and position. Check new titles and manual renames in History.
6. Start cooking without a timer, move to Pantry, resume and set a timer. Switch to Shop and resume again. Check offline and lock-screen behavior separately.
7. Sign out, check the appearance of sign-in and recovery, then sign back in. Test both appearances and a larger font size.
8. Try live voice and dictation with the real microphone. From **+ → Read text into chat**, scan a printed ingredient list. Remove it or insert and edit the text before sending.

For each issue, note the screen, the last tap and what happened. Review the results before expanding distribution. Browser checks cover simulated keyboards and speech. Physical keyboard movement, the home indicator, microphone permissions and background interruptions still need a device pass.

## Release checks

Build 2 uses the same web views in the signed iPhone app with native sharing, passkeys and haptics. Keep each kitchen question editable until Send. The provider returns a title with the ordinary response. Built-in replies and older threads get a compact local topic when needed. Streaming previews contain only reply text and are best effort. After an interruption, recover the completed answer using the original request ID. Reveal actions only after validation.

Check password recovery with a previously registered passkey. Treat email delivery as a separate deployment check. Verify the domain association, Face ID prompt, successful sign-in and session revocation on a phone.

## Delivery

Start from the [web workspace](../../DEVELOPMENT.md#find-your-way-around) and the existing [SwiftUI and WebKit app](../../ios/README.md#code-map). Test each phase with fictional data on a phone and desktop. Introduce native navigation, sheets, keyboard handling and cooking controls incrementally, sharing a single source of truth for the active chat, step and timer. The [checklist](../../TODO.md) tracks device reviews and TestFlight separately from the visual decision.

### Suggested Codex workflow

Use **GPT-6.3 Astra · Medium** for translating the chosen mockups into the first working screens and for the visual review of each phase. Use **GPT-6.2 Sol · Medium** to repeat approved patterns across screens, add regression checks and fix focused issues. When a problem spans several systems, such as restoring a live cooking session across a native app interruption, try **Astra · High**. These are development recommendations. The in-app model picker is a separate user preference. [OpenAI model selection](https://developers.openai.com/api/docs/guides/model-selection)

For each phase, give the coding model the approved reference, a short list of interactions to preserve and a realistic test case. Compare the implementation to the reference at the same viewport and text size, check both themes, then record the outcome before expanding the pattern. Review the working Home screen with the keyboard open and closed before applying the design elsewhere.
