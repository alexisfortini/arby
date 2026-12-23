# Arby beta handoff

For each turn that changes the app, leave the owner a working update to test.

- Verify the affected flows, commit only the intended changes, push to main and deploy the isolated web beta with `./deploy.ps1 -IsolatedBeta`. Follow the owner's scope if they request local work or a plan only. Keep public traffic and personal data untouched.
- Verify the served version, sign-in and affected screens. The current TestFlight app reads this beta. A web update needs a fresh page load. Distinguish it from a new native build.
- Include the [live Arby beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/chat) in every handoff. State what changed, how to try it, and what actually shipped. If a check or deployment is blocked, give the last verified version and the blocker. Never imply an unpublished change is live.

The owner approved the export answer in the app and Share extension while encryption stays limited to Apple’s built-in features. Review new dependencies and any changes to encryption before signing. If the scope changes, stop and get a fresh decision from the owner. See [export review](ios/README.md#export-review).

See [verification](DEVELOPMENT.md#verify-a-change) and [iPhone releases](ios/README.md).
