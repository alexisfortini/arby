# 🛠️ Arby developer guide

Run the app with Python 3.12 and a fresh local account. The first launch installs the pinned dependencies and serves the included web assets. No cloud login, API key, .env file or production data is needed.

## Get the code

Accept your GitHub invitation if you have one. Anyone can clone this public repository. A collaborator can also push a branch.

```sh
git clone https://github.com/alexisfortini/arby.git
cd arby
```

If you have a ZIP, extract it and open the folder containing `verify_app.py` instead. A Git clone is easier to update.

## Run locally

**Windows** — Double-click **RB Kitchen.cmd** or use PowerShell in this folder.

```powershell
.\start-rb.ps1
```

Use `-Restart` after Python changes and `-Stop` to shut down. If your machine restricts scripts, use the Python commands below in a virtual environment.

**macOS and Linux** — From this folder, run `sh run_arby.sh`. Press Control-C to stop.

**Manual setup** — If you need to run the app without a launcher, create and activate a virtual environment first.

| Platform | Create | Activate |
| --- | --- | --- |
| Windows PowerShell | `python -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

From the project root in that environment, run these commands.

```sh
python -m pip install -r requirements.txt
python verify_app.py
python -m app.scripts.preview 5005
```

Open [localhost:5005](http://localhost:5005), register a fictional account and stick to the same hostname for cookies, passkeys and drafts. The [shared online beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/) uses separate accounts. Use your own test login there. The source package contains no sign-in details.

## First five minutes

The [API key guide](docs/API_KEYS.md) covers Google, OpenAI, Anthropic and xAI. You can skip it for these checks.

1. Try an idea above the message box in **Agent**. It opens an editable draft. Start a new chat to change the ideas. From Recipes, tap **+** and paste or import a few of your own recipes. In **Agent**, try “What can I cook tonight?” and then “Something else.” The original ingredients and directions should be preserved.
2. Ask to plan a lemonade for tomorrow. Switch to Plan and use **×** to return to Agent while Arby is thinking. Check for one reply. Review the draft before applying, then undo it. Open the top-left menu in Agent, search the topic and pin the conversation. From another tool, open Chat history through the account menu.
3. In Agent, tap **Preferences → Food preferences** to set your tastes and share a separate kitchen note. Check **Preferences → Servings**, then return to your draft. Open a saved recipe in **Recipes** to cook it without adding it to Plan. **Cook** shows unfinished planned meals for today and upcoming dates.

### Chat model checks

A new automatic Google chat prefers Gemini 4 Helium (API ID `gemini-helium`) when available. The picker follows the connected account’s catalog. Google offers Helium, Hydrogen and Carbon. OpenAI offers Astra, Sol and Terra. Anthropic offers Sonnet, Opus and Fable. Show one current stable numbered Grok. Keep Built-in available without keys and keep explicit selections and existing threads intact. The full model catalog stays in Settings.

Voice uses the selected model. Helium uses Low for live turns and keeps the typed setting (initially Medium) for the next message. Other models use their selected effort. Browser speech recognition supplies the transcript and speech synthesis reads the completed reply. Use `tools/voice-flow.cjs` for simulated speech, `tools/viewport-flow.cjs` for the full picker and `tests/test_key_controls.py` for discovery and pins. These checks do not measure a live provider’s latency.

## Find your way around

| Area | Start here |
| --- | --- |
| HTTP, account and kitchen boundaries | `app/web/server.py`, `app/web/workspace.py`, `app/web/kitchen.py` |
| Navigation and screens | `app/web/templates/base.html`, `app/web/static/rb.css`, `screens.css`, `kitchen-pages.css`, `ios-ui.js` |
| Chat, drafts and interruption recovery | `app/web/static/chat.js`, `app/core/assistant_workspace.py`, `app/core/chat_titles.py`, `app/core/reply_preview.py` |
| [Agent illustrations](docs/screens/produce.png) | `app/web/templates/chef_produce.html`, `app/web/templates/produce/`, `tools/produce-flow.cjs` |
| New chat ideas and live voice | `app/core/quick_suggestions.py`, `app/web/static/live-voice.js` |
| Cooking and timers | `app/web/templates/cooking.html`, `app/web/static/cook.js`, `timer.js`, `player.css`, `tools/cooking-tab-flow.cjs` |
| Cookbook suggestions | `app/core/recipe_choices.py`, `tools/ask-library-flow.cjs` |
| Optional model connections | `app/core/model_manager.py`, `app/core/model_catalog.py` |
| Native app and Share extension | [iPhone guide](ios/README.md) · Debug uses the online beta |

Work with the built-in assistant first. For paid tests use only your own restricted key and check provider billing controls. Model discovery reads metadata on eligible page visits, once a day after success. It can also be refreshed manually. A chat can send selected kitchen data to the chosen provider. Keep test fixtures fictional.

## Verify a change

See the [beta handoff rule](AGENTS.md) for changes to the live beta.

Use a second terminal in the project folder and activate the environment as described above. Run the unit suite from the project root.

```sh
python -X utf8 -m unittest discover -s tests
python tools/check_ios_files.py
```

For browser work use Node.js 24, npm and a local Chrome installation. Run `npm ci`, `npx playwright install webkit` and `npm run test:ios`. Rebuild vendored browser assets with `npm run assets` only after changing their inputs. On Windows, run either suite in PowerShell. Each uses disposable kitchens on port 5017. Run one suite at a time.

```powershell
.\tools\qa-flows.ps1 -Browser chrome -Width 390 -Audit
.\tools\qa-flows.ps1 -Browser webkit -Width 390 -Dark -Audit
```

The iPhone checks on Windows cover source and configuration. Test signing, real keyboards, voice, timers and app switching on Apple hardware.

## Share your changes

With collaborator access, start a branch from an up-to-date `main`. Replace `my-change` with a short description.

```sh
git switch main
git pull --ff-only
git switch -c feature/my-change
```

After editing, run the relevant tests. Use `git status` and `git add` with the paths you changed. Review `git diff --cached` before committing.

```sh
git commit -m "Describe the change"
git push -u origin HEAD
```

[Open a pull request](https://github.com/alexisfortini/arby/compare) against `main`. Include what changed, how to try it and the tests you ran. Use fictional kitchen data in screenshots. A UI change benefits from both a narrow phone screenshot and a desktop check.

## Keep local work private

- The repository and its issue tracker are public. Leave `state/`, credentials, personal cookbooks and local signing settings out of commits. Never share an API key to help someone reproduce a bug.
- New collaborators need only the local launcher. Deployment, cloud data transfers, owner workbooks and live-account testing are separate from development. The beta and local preview have different accounts.
- For a portable source copy, run `python tools/package-release.py --developer` in a clean checkout with the project Python environment. It tests the extracted files before writing the ZIP and checksum under `state/release/`.
