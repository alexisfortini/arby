# First friends beta

[Open Arby](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat) · [Remaining work](../../TODO.md) · [Recipe sources](../RECIPE_SOURCES.md)

## Who should try this version?

Start with two or three people who will cook an actual dinner. Give each a separate web beta account. Let them register themselves. The default Built-in experience can find starter recipes, use a personal cookbook, plan and shop. It has a limited vocabulary. Access to the owner’s connected providers requires a personal invitation and explicit consent. A personal connection uses the tester’s key. Keep owner credentials and private cookbooks out of the test.

Before an unattended test, verify email recovery from an actual inbox. In a short supervised test, have each person save their password, enroll a passkey in Settings and sign back in immediately. A passkey helps with recovery only if it was already enrolled. Check external tester availability separately before promising TestFlight access.

## Before the first invitation

1. In [About](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/settings?tab=system) check the web version. TestFlight updates the native iPhone features independently. Older builds show “Arby for iPhone” without a build number.
2. As the owner, open Settings → Administration → Manage recovery email. Use a dedicated sender with a provider-issued SMTP credential. Enter it only in the private setup form. Save the sender and send a test to yourself. Verify the reset link on a second device before relying on it.
3. Check billing at each provider. Keep account-level caps or prepaid limits wherever available. In Administration → Beta AI, review the available providers and monthly budget. Verify the registered account before selecting **Invite to beta AI**. This does not send email. Only the configured owner on the isolated beta can grant access, using their encrypted connections.
4. The tester opens Settings → Review AI invitation in their personal kitchen and accepts the listed providers. Gemini 4 Helium is the first choice when available. Use the model menu to switch to Neon or another included option. Each personal key takes over its own provider. It is billed separately and uses personal request limits.
5. Ask one short question. Rate the reply, check Settings → Arby Pro, then verify the owner’s Administration → Beta AI usage and ratings. Revocation stops new sponsored requests. Connection replacements and old Google-only invitations require a new invitation and consent. Reinviting the same account preserves its spending.

## How the budget works

- Each tester has **200 credits ($2)**. All testers together share **800 credits ($8)**. The monthly UTC ledger also limits Google to $8 and each of OpenAI, Anthropic and xAI to $5 within the pool. The first limit reached applies. Owner and tester personal-key activity is separate. Pausing the owner’s personal limits pauses sponsorship.
- One credit represents one US cent of estimated usage. The server uses integer nanodollars and [reviewed per-model prices](../../app/core/sponsored_rates.py). Personal price edits and newly discovered, unpriced models never change the meter.
- The server reserves a conservative input and output allowance before a request, including extra room for photos. The provider’s terminal token counts determine the final cost. Cached reads and reported reasoning tokens are counted according to the provider. Sponsored Grok 4.3 disables reasoning since the visible output cap alone does not cover it. Sponsored requests disable automatic SDK retries.
- At 80% usage the app warns the tester. A request can be declined before the balance reaches zero if its reservation will not fit. Switch to a lighter model or Built-in. Unconfirmed calls keep their reservation until the monthly reset. If counts exceed the reservation, sponsored calls pause for review.
- The dashboard reports sponsored calls and optional aggregate ratings on retained replies from active invitees. It does not display message content. Compare usage to provider dashboards before expanding access. Taxes, account-level discounts, rate changes, calls outside Arby and personal-key charges can make invoices differ.

## Observe a dinner, then a second visit

Give one goal in plain language. “Pick something you’d enjoy tonight, get what you need and start cooking.” Avoid naming a button. Use an empty pantry and no recipes to start. After choosing, ask them to change the serving count, recover a mistaken deletion and get back to the same conversation. Record hesitation, wrong turns and any step that required coaching. Skip private chat content and credentials.

1. Check that suggestions link to the promised dish, with the same quantities in the recipe, list and first cooking step. Try an impossible time limit too.
2. Check off one purchase, lose connectivity and reopen the list. Reconnect and verify the checked item and a second device’s change both survive.
3. Start two timers, lock the phone and interrupt voice playback. Reopen and confirm the step, alarms and remaining time. Verify that a denied microphone still leaves manual input available.
4. Repeat with larger text and VoiceOver. Use the visible actions without gestures. Check the keyboard in landscape and return to Agent with ×.
5. Reopen the next day. Find the original dish, start a new chat and find Report an issue. Check for a saved draft before sending feedback. Collect the version, device and last successful action.

Stop expansion if someone loses a change, sees another kitchen’s private data, cannot recover an account, gets an unapproved charge or misses a timer. Track any unclear suggestion or mislabeled source as a recipe quality issue.

## Navigation decision to test

Home is the conversation. Its five equally weighted shortcuts share the prompt’s edges. Inside a tool, its active indicator and the close control answer “where am I?” and “how do I get back?” Keep all five in reach while testing. If people hunt for Home, try a labeled **Back to Agent** in place of × before merging tools. Measure the same return task again.

## Menu review for 2.9.3

Paths below are relative to `app/web`.

| Location | Decision |
| --- | --- |
| `templates/base.html:165` · History and account | Use History for search, new chat, pin, rename and delete. Keep Settings, shared kitchens, sign-out and feedback reachable from the avatar. Remove duplicate Pantry navigation. Keep device-only tools conditional. |
| `templates/base.html:209` · Quick add | Group capture, kitchen entry and recipe tasks. On Home use +. Other pages can reach Quick add from the account menu. |
| `templates/chat.html:115` · Conversation | Keep full screen, rename, export, feedback and delete visible. Put cross-chat undo and JSON in Advanced. Keep food preferences by the composer. |
| `templates/calendar.html:74` · Plan | Keep editing, paste, upcoming meals, repeats and defaults together. Fold cooking destinations and custom date length. Weekly defaults prepare a prompt for review. Different weekday patterns still need a connected model for reliable results. |
| `templates/cookbook.html:72` · Recipes | Keep Add and Filter separate. Use Options for export, recovery, data and owner-only folder tools. Swipe in list view. Leave the grid and multi-select free of delete gestures. |
| `templates/recipe_detail.html:64` · Recipe | Keep Cook and Add to plan visible. Preserve version history, copies, original PDF, file export, print, sharing and confirmed deletion in Options. |
| `templates/inventory.html:5` · Pantry | Keep Scan, search, filters, quick entry and the quantity controls. Add Restock and Delete on swipe. Retain the detail editor for non-gesture use. |
| `templates/grocery_list.html:45` · Shop | Date opens only dates. Options owns receipt input, bulk checks, copy, print and available offline tools. Bulk checks respect search. Swipe custom items to edit or delete. A planned ingredient offers a checkmark so its source stays intact. |
| `templates/cooking.html:5` · Cook | Keep the upcoming queue and timers. Swipe for Plan or Done. Keep cooking history and recipe browsing outside this queue. |
| `templates/settings_data.html:34` · Settings | Link directly to import and export. Keep membership in Settings and device subscription tests on supported membership screens. |

Automated checks include [first meal](../../tools/first-meal-flow.cjs), [swipes](../../tools/swipe-flow.cjs), [history](../../tools/ask-library-flow.cjs) and [viewport checks](../../tools/viewport-flow.cjs). Chrome uses touch emulation. WebKit uses injected pointer events for the swipe and a browser click for the action. Neither validates iPhone hardware.
