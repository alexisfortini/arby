# Agent, recipe cards and cooking

The December 23 iPhone test confirmed one saved recipe at two servings and one dinner at four. The ingredient list and instructions disagreed about whole eggs and egg whites. Earlier versions remained actionable, and a shortcut continued to point to the first cooking preview.

## 1. Navigation

Start the Agent sidebar with New chat and Search chats. Put Plan, Recipes, Pantry, Shop and Cook below them, followed by chat history and account settings. Use the same orange outline icons and neutral labels throughout the first two groups. Give desktop the same navigation in a collapsible side panel. Remove the top and bottom kitchen navigation bars. Tool pages keep a close button and direct links. Preserve the originating chat, draft and reading position.

## 2. In-app activity

Place one compact activity directly above the composer. It stays visible when the thread scrolls without moving the bottom edge of the composer. Prefer a finished or running timer, then active cooking, then a current shopping list or recent relevant change to Plan, Recipes, Pantry or Shop. Use a short, neutral row with an orange icon and a real link. Fade recent confirmations after a short interval. Hiding a row preserves the timer and cooking progress. Respect Reduce Motion. Lock Screen Live Activities and Dynamic Island remain a separate project.

## 3. Cards

Give each result a short title and only its useful details. Use one action row with a primary action, a relevant secondary action and overflow. Keep authentic thumbnails when available. Place ingredients, instructions, per-item selection, before-and-after comparisons, editing and original sources behind a disclosure or details sheet. Keep dismiss, undo and authorized shortcuts accessible. Keep committed actions compact and link to the affected records.

## 4. Revisions

Keep one actionable version of a related draft while leaving independent requests intact. Show older versions as compact history with an explicit way to restore a draft. Enforce this server-side. Separate the saved recipe, the meal for a specific day and a cooking session. Scale measurable ingredients deterministically and preserve cooking times, unit portions and the source. Flag an apparent ingredient and instruction mismatch for review. Verify final data instead of treating a proposal as saved.

## 5. Keyboard

Use a single source of viewport geometry for Safari and the TestFlight WebKit shell. Give the resting composer clearance above the iPhone safe area. Keep it close to the keyboard while typing, preserve the reading anchor, and grow only for content with a short maximum and an explicit expansion affordance. Collapse incidental activity while typing and keep important timer status available. Check the native keyboard toolbar on an actual iPhone before changing the shell.

## 6. Ember gradient

Keep the logo palette, rotating orange produce illustrations, chef quote and attribution. Use one continuous glow across the viewport with a gentle drift for three to four seconds, a still idle state and a fade after the first completed reply. Avoid abrupt edges, masked rectangles and continuous animation. Respect Reduce Motion.

## 7. Spacing

Use 44pt touch regions, 8–12pt spacing between toolbar controls, 16–20pt margins, and consistent spacing within cards. On portrait phones, the composer column uses slightly wider 18–24pt side insets. Its lower corners follow the round toolbar buttons with matching side and bottom padding, and the bottom edge clears the reported safe area by 2pt with a 28pt fallback for phones reporting zero. Keep the keyboard gap compact. [Apple layout guidance](https://developer.apple.com/design/human-interface-guidelines/layout) · [Corner alignment](https://developer.apple.com/videos/play/wwdc2025/356/) Give checkboxes dedicated space. Check longer content, larger text, VoiceOver, focus, live voice, short screens and zoom.

## 8. Cook

Open a new session in Overview. Keep ingredients and numbered instructions readable from the counter, and show timer shortcuts where useful. Preserve the last deliberately chosen guided view, completed steps, timers and text size. Keep voice and secondary settings grouped. Opening a preview alone should not advertise an active cook. Validate the meal or recipe revision before showing a shortcut.

## 9. Agent communication

Use brief confirmations with natural dates and one progress indicator. Let the card carry the structured data. Keep long explanations on request and keep copy and ratings with the complete response. Reuse validated actions across the four providers.

## Delivery and acceptance

Implement the Agent shell first, verify cards and the crab cake revision flow next, then verify cooking end to end. Publish the integrated update to the isolated beta once these checks pass. Use a fictional recipe fixture and cover library quantities, one dated meal, ingredient mismatches, invalid old drafts, unsent text, deep links, scrolling and active timers. Verify web behavior in Chrome and WebKit and review keyboard transitions, VoiceOver and legibility on a physical iPhone.
