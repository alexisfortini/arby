<p align="center">
  <img src="app/web/static/rb-mark.svg" alt="Arby" width="158">
</p>

<p align="center"><strong>Cook from your recipes, plan a meal and build a shopping list in one conversation.</strong></p>
<p align="center">
  <a href="https://rb2-preview---arby-7om57xrfla-uc.a.run.app/">📱 Try the beta</a> ·
  <a href="DEVELOPMENT.md">🛠️ Developer setup</a> ·
  <a href="docs/API_KEYS.md">🔑 API keys</a> ·
  <a href="ios/README.md">🍎 iPhone project</a> ·
  <a href="ios/README.md#upload-from-github-actions">✈️ TestFlight releases</a>
</p>

<p align="center">
  <img src="docs/screens/ask.webp" alt="Ask Arby with room to paste a recipe or dictate a question" width="30%">
  <img src="docs/screens/plan.webp" alt="A flexible day with meals, drinks and a snack" width="30%">
  <img src="docs/screens/cooking.webp" alt="Start a planned meal, cook a saved recipe or set a timer" width="30%">
</p>

## 👋 Start here

Open the [beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/) and create a test account. Try **“What can I make with rice, mushrooms and ginger?”** or paste a recipe into Agent. You can start with an empty pantry and no API key.

**Agent is Home.** Open any of the five kitchen tools in one tap. Use **×** to come back to your conversation.

| Destination | What to try |
| --- | --- |
| 💬 Agent | Type, paste, or tap the waveform to talk. Recent chats pick up where you left off for six hours. Use the top-left menu to search or pin chats, or start fresh with a [kitchen illustration](docs/screens/produce.png) and new ideas. |
| 📅 Plan | Put two drinks at the same time, move one, then undo. |
| 📖 [Recipes](docs/screens/recipes.webp) | Import a cookbook PDF, choose recipes to keep and cook from their original steps. |
| 🥕 Pantry | Scan a receipt, add just a few ingredients or ask for ideas with what’s on hand. |
| 🛒 Shop | Build a list from the plan, check off items and open Pantry. |
| 🍳 Cook | Start or resume an unfinished meal from today’s plan, see what’s coming up and set timers. You can also cook directly from Recipes. |

## 🚀 Run locally

Install Git and Python 3.12. The launcher creates a virtual environment and installs the pinned dependencies on first run.

```sh
git clone https://github.com/alexisfortini/arby.git
cd arby
```

| Platform | Start |
| --- | --- |
| Windows | Double-click **RB Kitchen.cmd** or run `.\start-rb.ps1` in PowerShell. |
| macOS or Linux | Run `sh run_arby.sh` in Terminal. |

Visit [localhost:5005](http://localhost:5005) and register a local test account. The beta and your local app have separate kitchens and sign-ins.

## 🔑 Connect AI if you want it

Tap your profile → **Settings → Connections** to add your own key. One key covers that provider’s compatible models. Pick a default under **Assistant settings** or tap the model name inside the message box for the current chat.

**[Google Gemini](docs/API_KEYS.md#google-gemini)** · **[OpenAI GPT](docs/API_KEYS.md#openai-gpt)** · **[Anthropic Claude](docs/API_KEYS.md#anthropic-claude)** · **[xAI Grok](docs/API_KEYS.md#xai-grok)**

Providers may charge for tests and chat. Set a provider budget and review [Arby’s request limits](docs/API_KEYS.md#connect-and-test) first. Keep keys and private recipes out of commits, issues and screenshots.

## 🧑‍💻 Build with us

Explore the [design brief and three iPhone concepts](docs/design/README.md) and follow the [redesign checklist](TODO.md).

Start with the [developer guide](DEVELOPMENT.md) for the code map, test commands and how to open a pull request. The [iPhone guide](ios/README.md) covers Xcode, the Share extension and device checks. The web app uses Flask, Jinja and JavaScript. Local development uses SQLite.
