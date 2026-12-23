# First friends beta

[Open Arby](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat) · [Remaining work](../../TODO.md) · [Recipe sources](../RECIPE_SOURCES.md)

## Who should try this version?

Start with two or three people who will cook an actual dinner. Give each a separate web beta account. Let them register themselves. The default Built-in experience can find starter recipes, use a personal cookbook, plan and shop. It has a limited vocabulary. An included model requires a configured allowance for that kitchen and consent. A personal connection uses the tester’s key. Keep owner credentials and private cookbooks out of the test.

Before an unattended test, verify email recovery from an actual inbox. In a short supervised test, have each person save their password, enroll a passkey in Settings and sign back in immediately. A passkey helps with recovery only if it was already enrolled. Check external tester availability separately before promising TestFlight access.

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
