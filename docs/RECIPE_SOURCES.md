# Where Arby gets its recipes

**Spend $0 on recipe services for the friends beta.** Start with each cook’s private PDFs, pasted recipes and reviewed starters. Use a known original for quantities, timing and technique. Let the assistant explain and propose changes separately. A real creator and link improve traceability, but recipe quality still needs a cook’s review. No new provider is enabled.

## Free options first

- Start with one recipe you know. For crab cakes, verify the exact crab and binder amounts, yield and resting steps across import, Plan, Shop and Cook. Record where Arby made a guess or an unwanted substitution.
- [Recipy](https://recipyapp.com/developers) offers public rate-limited tools. If coverage becomes a problem, evaluate a few complete recipes with visible [creator attribution and links](https://recipyapp.com/licensing). Verify rights for any intended offline storage and adaptation before adding it.
- [Spoonacular](https://spoonacular.com/food-api/faq) has a limited free developer plan. Keep to link discovery under its [storage restrictions](https://spoonacular.com/food-api/terms). [TheMealDB](https://www.themealdb.com/api.php) allows a development key and requires support for a public app store release.
- Defer the commercial options below until cooks have identified real gaps in the reviewed library.

## Which source fits which job?

| Source | What it gives Arby | What to check before connecting |
| --- | --- | --- |
| [People Inc. Recipe API](https://peopleinccontentlicensing.com/content-types/recipes/) | Best editorial fit. Its test kitchens cover Allrecipes, EatingWell, Serious Eats and Food & Wine. The API includes complete methods, images, filtering and caching. [Cooking articles and video](https://peopleinccontentlicensing.com/content-licensing/food-cooking/) could support technique questions. | Ask which brands, authors, recipes and technique pieces the quote actually covers. Request a small commercial pilot with AI, voice and retention terms. |
| [Recipy developers](https://recipyapp.com/developers) | Best initial AI experiment. The read-only search and recipe tools provide quantities, steps and creator credits. The commerce REST endpoint has a different field list. | Its [licensing page](https://recipyapp.com/licensing) explicitly permits retrieval, internal indexing and attributed AI answers with a working creator recipe link. Training is separate. Verify paid in-app display, adaptation, offline saves and permitted access rates. Screen creator recipes for quality. |
| [SideChef](https://www.sidechef.com/business/recipe-licensing) | Best fit for Cook. Professionally tested steps, photos and ingredient lists can arrive through an API or structured files. | Request a sample to check whether each step includes quantities, timers and doneness cues. Quote mobile and voice rights by territory and term. |
| [Edamam licensed recipes](https://developer.edamam.com/recipe-database-licensing) | Good fit for dietary filters and nutrient data alongside full instructions. | Select the licensed collection. [Standard web search](https://developer.edamam.com/edamam-recipe-api) links to publisher instructions and restricts caching and automation. Verify the permitted collection and AI usage in writing. |
| [Spoonacular](https://spoonacular.com/food-api/terms) and [TheMealDB](https://www.themealdb.com/api.php) | Arby already has optional adapters in [connectors.py](../app/web/connectors.py). Spoonacular returns attributed links. TheMealDB can return draft recipes. | Keep Spoonacular as discovery under its standard storage restrictions. Review TheMealDB coverage and rights before using any recipe as model context. Neither connector alone guarantees a tested method. |

## How a grounded reply should work

1. **Find the original first.** Search sources allowed for this kitchen. A request for “my PDFs” stays there. Keep private imports private. Retrieve candidate IDs, names, time, yield and relevant tags before paying to send full text. Prefer three useful choices over one elaborate guess. Start with roughly four everyday meals per weekend project.
2. **Use one recipe as the reference.** After selection, load that specific version and keep the source, creator, link or PDF page, original yield, ingredient amounts, units and ordered instructions together. If only a link is available, offer to open it. Never fill in unseen steps under a chef’s name.
3. **Ground techniques separately.** Ask a cook to review short technique notes or license them separately. For “why is my sauce splitting?”, retrieve a note on that method with visual cues and corrections. Identify it separately from the recipe author’s directions.
4. **Make changes inspectable.** Scale quantities in code using the original yield. Flag ambiguous units, pan changes and indivisible items. Keep heat, timing and doneness cues from the source unless the change has separate support. Check for amounts mentioned only in the steps, missing ingredients, overlooked garnishes and incompatible constraints.
5. **Let the recipe disagree.** For “make this overnight dough in 20 minutes”, explain the resting time and offer a tested quicker dish. For “swap baking soda for powder one for one”, look for a tested variant before agreeing. Show proposed changes beside the original. Label an untested variation as an Arby adaptation and let the cook decline it.
6. **Keep the choice consistent.** Plan, Shop, Cook and voice should read the same approved version. A later question should never silently rewrite the shopping list. Allow a return to the original.

## Small pilot before buying a catalog

- Compare 40 weeknight recipes and 10 more involved dishes, including a sauce, bread, a drink, a vegetarian main and a multi-part dinner. Include one-person and family servings. Ask two home cooks to prepare a small sample and note missing cues.
- Test impossible deadlines, forbidden ingredients, an empty pantry, unusual unit conversions, an unsupported swap and an exact-source request. Record wrong quantities, missing steps, false source claims, unnecessary follow-ups, time to first useful choice and cost per completed dish. Block a recipe with unresolved discrepancies.
- Ask vendors for a 50-recipe evaluation package, minimum fee, per-user or per-call charges, request caps, overage controls and a way to end the pilot. Request explicit terms for commercial display, search indexes and embeddings, sending excerpts to each model provider, voice, edits, images, attribution, offline use and what users retain after cancellation.
- Put catalog credentials on the server. Limit initial integration to read-only functions and minimal ingredient or dish queries. Enforce a separate provider budget, timeouts and a fallback to local results. Keep account data, chat history and private documents out of catalog requests.
