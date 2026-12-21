# 🔑 Connect your own AI key

Arby works without a key. To try AI, **pick one provider**. One key covers that provider’s compatible models. When your kitchen has shared credits with the same provider, connecting a personal key puts paid requests for that provider on your account. Other connections keep their own billing.

Use a dedicated key named `Arby test`. Create it under your own account, copy it when shown and keep it in a password manager. Each developer should use their own key.

## Choose a provider

### Google Gemini

1. Open [Google AI Studio](https://aistudio.google.com/apikey), sign in and select **Create API key**. Choose a project for Arby. If it’s missing, use **Dashboard → Projects → Import projects**. [Google’s key guide](https://aistudio.google.com/docs/api-key) covers permissions.
2. For paid projects, open [Spend](https://aistudio.google.com/spend) and choose **Monthly spend cap → Edit spend cap** where available. [Enforcement can lag](https://aistudio.google.com/docs/billing#project-spend-caps).

### OpenAI GPT

1. Select your project on the [API keys page](https://platform.openai.com/api-keys). Tap **Create new secret key**. With **Restricted** permissions, allow listing models and creating Responses.
2. Set a monthly key limit if available. If you control the project, set a project limit and enable **Enforce a hard limit**. Alerts alone allow spending to continue, and [enforcement can take time](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform).

### Anthropic Claude

1. Open [Claude Console](https://platform.claude.com/keys/api-keys) and tap **Create key**. Choose **Somewhere else** if prompted. Create a [Developer API key](https://platform.claude.com/docs/en/get-api-key) linked to your name, set an expiry and scope it to one workspace.
2. Check your API credit balance and set a monthly limit under [Spend limits](https://platform.claude.com/spending/spend-limits). Check [who shares that limit](https://platform.claude.com/docs/en/api/rate-limits#spend-limits) before changing it.

### xAI Grok

1. Open [Grok Console](https://console.x.ai/team/default/api-keys), select your team and tap **Create API key**. Allow model listing, Chat Completions and the Grok models you plan to test. See the [Grok quickstart](https://docs.grok.com/developers/quickstart).
2. For prepaid testing, open [Billing](https://console.x.ai/team/default/billing), check your balance, disable automatic top-ups and keep the [invoiced billing limit](https://docs.grok.com/console/billing) at zero.

## Connect and test

1. Sign in to [Arby beta](https://rb2-preview---arby-7om57xrfla-uc.a.run.app/settings?tab=connections) or [your local app](http://localhost:5005/settings?tab=connections). Each has separate accounts and keys. From Ask, open **Preferences → Account → Settings → Connections**.
2. Open **Personal AI limits → Adjust limits**. For a first run, try two requests today, one for the test and one for a chat. Tap **Save limits**. The daily and monthly limits count requests across all your personal keys. The cost of each request can vary. Tests and failed attempts count. Use **Pause AI** to stop new personal requests.
3. Return to **Connections**, select your provider and paste the key in **API key**. Review kitchen sharing, confirm permission and tap **Connect**. Enter your Arby password if asked. Arby discovers models automatically.
4. Open **Models → Available models**, expand one model and choose **Test connection**. Confirm one potentially billable request. Look for **Connected** and check usage at the provider.
5. Choose a **Default** under **Assistant settings** and tap **Save choices**. Start a new chat with fictional ingredients.

**Missing a model?** Try **Refresh catalog**. Check the key’s permissions, access to that model and API billing. Refreshing the list sends no cooking prompt.

**Key exposed?** Revoke it in the provider console above, review usage, then replace or disconnect it in Arby. Never put keys in chat, email, screenshots, source code or GitHub.
