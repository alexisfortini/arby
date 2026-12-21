"""Editable starter recipes. Nothing is inserted into a kitchen until selected."""
import copy
import re

from app.core.recipe_tools import scale_ingredients


def _dish(key, title, category, serves, prep, cook, items, steps, tags):
    return {
        'name': title, 'category': category, 'servings': serves, 'prep_minutes': prep,
        'cook_minutes': cook, 'source': 'Arby', 'protein': 'Unspecified', 'starter': key,
        'ingredients': items.split('|'), 'instructions': steps.split('|'), 'tags': tags.split(','),
        'notes': '',
    }


RECIPES = [
    _dish('rigatoni', 'Spicy tomato rigatoni', 'Dinner', 2, 5, 15,
          '6 oz rigatoni|1 tbsp olive oil|2 garlic cloves, sliced|1/4 tsp chili flakes|1 cup crushed tomatoes|2 tbsp grated Parmesan|1 handful fresh basil|Salt to taste',
          'Boil the rigatoni in salted water until just tender. Save a mug of cooking water, then drain.|Meanwhile, warm the oil in a skillet. Stir in the garlic and chili flakes for 30 seconds. Add the tomatoes and simmer for 10 minutes.|Toss in the pasta with a splash of cooking water. Stir until glossy, season and finish with Parmesan and torn basil.',
          'pasta,quick,weeknight'),
    _dish('toast', 'Avocado & egg toast', 'Breakfast', 1, 4, 8,
          '1 egg|1 thick slice sourdough|1/2 ripe avocado|1 lemon wedge|1 tsp chopped chives|1 pinch chili flakes|Salt and pepper to taste',
          'Lower the egg into gently boiling water. Cook until both white and yolk are firm, then cool under cold water and peel.|Toast the bread. Mash the avocado with a squeeze of lemon, salt and pepper.|Spread the avocado over the toast. Slice the egg on top and sprinkle with chives and chili.',
          'breakfast,quick,vegetarian,brunch'),
    _dish('spritz', 'Grapefruit mint spritz', 'Drink', 1, 5, 0,
          '4 mint leaves|1 tsp maple syrup|1/2 cup pink grapefruit juice|1/2 cup sparkling water|1 slice pink grapefruit|Ice',
          'Clap the mint leaves between your palms to release their scent. Stir them with the maple syrup and grapefruit juice in a glass.|Fill with ice. Top with sparkling water, stir once and tuck the grapefruit slice against the glass.',
          'drink,mocktail,citrus,vegan,quick,gluten-free'),
    _dish('bowl', 'Lemony chickpea bowl', 'Lunch', 2, 10, 0,
          '1 can chickpeas, rinsed and drained|1/2 cucumber, diced|1 cup cherry tomatoes, halved|1/4 red onion, sliced|1/4 cup pitted olives|2 tbsp olive oil|1 lemon|1 handful parsley|2 pita breads|Salt and pepper to taste',
          'Whisk the olive oil with the zest and juice of half the lemon. Season to taste.|Toss the chickpeas, cucumber, tomatoes, onion and olives with the dressing.|Scatter torn parsley on top. Serve with warm pita and wedges of the remaining lemon.',
          'salad,vegan,quick,no-cook,lunch'),
    _dish('pancakes', 'Berry buttermilk pancakes', 'Breakfast', 2, 8, 12,
          '1 cup all-purpose flour|1 tsp baking powder|1/4 tsp baking soda|1 tbsp sugar|1 pinch salt|1 egg|1 cup buttermilk|2 tbsp melted butter|1/2 cup mixed berries|1 tbsp maple syrup',
          'Mix the flour, baking powder, baking soda, sugar and salt. Beat the egg with the buttermilk and half the butter.|Fold wet into dry just until combined. Heat a lightly buttered skillet over medium heat.|Pour in quarter cups of batter. When bubbles form and edges set, flip and cook until golden and cooked through.|Stack with berries, the remaining butter and maple syrup.',
          'sweet,vegetarian,brunch'),
    _dish('noodles', 'Sesame garlic noodles', 'Dinner', 2, 8, 7,
          '6 oz wheat noodles|2 tbsp soy sauce|1 tbsp rice vinegar|1 tbsp toasted sesame oil|1 garlic clove, grated|1 tsp chili crisp|1 carrot, shredded|1/2 cucumber, sliced|2 scallions, sliced|1 tbsp sesame seeds',
          'Cook the noodles according to the package and drain.|Whisk the soy sauce, rice vinegar, oil, garlic and chili crisp in a large bowl.|Toss in the noodles, carrot and cucumber. Scatter scallions and sesame seeds over each bowl.',
          'noodles,quick,vegetarian,weeknight'),
    _dish('smoothie', 'Mango lime smoothie', 'Drink', 1, 4, 0,
          '1 cup frozen mango|3/4 cup coconut water|1/2 lime, juiced|1 small slice peeled ginger',
          'Blend everything until smooth, adding a splash more coconut water to loosen.|Pour into a chilled glass.',
          'vegan,gluten-free,drink,smoothie,quick'),
    _dish('coffee', 'Iced maple oat latte', 'Drink', 1, 3, 2,
          '2 shots espresso|1 tsp maple syrup|3/4 cup oat milk|Ice',
          'Stir the maple syrup into the espresso until dissolved.|Fill a tall glass with ice, add oat milk and pour the espresso on top.',
          'coffee,vegan,drink,latte,quick'),
    _dish('oats', 'Apple cinnamon oats', 'Breakfast', 1, 3, 5,
          '1/2 cup rolled oats|1 cup oat milk|1/2 apple, diced|1/4 tsp cinnamon|1 tsp maple syrup',
          'Bring the oats, milk, apple and cinnamon to a simmer.|Stir for about 5 minutes until creamy. Finish with maple syrup.',
          'vegan,quick,breakfast'),
    _dish('tacos', 'Black bean & lime tacos', 'Dinner', 2, 8, 7,
          '1 can black beans, drained|1 tsp cumin|1 tbsp olive oil|4 corn tortillas|1 cup shredded cabbage|1 lime|1 avocado|Salt to taste',
          'Warm the beans with cumin, oil and a splash of water. Mash about half and season.|Toss cabbage with the juice of half the lime. Warm the tortillas in a dry pan.|Fill with beans, cabbage and avocado slices. Serve with the remaining lime.',
          'vegan,gluten-free,quick,weeknight'),
    _dish('chocolate', 'Chocolate banana bites', 'Snack', 2, 5, 0,
          '1 banana|2 tbsp almond butter|1 tbsp dark chocolate chips|1 pinch flaky salt',
          'Cut the banana into thick rounds. Spoon a dab of almond butter onto each one.|Top with chocolate and a little salt. Eat right away or chill for a firmer texture.',
          'sweet,snack,dessert,quick,vegetarian,gluten-free'),
    _dish('rice', 'Ginger mushroom rice', 'Lunch', 2, 5, 10,
          '1 tbsp vegetable oil|8 oz sliced mushrooms|1 tsp grated ginger|2 cups hot cooked rice|1 tbsp soy sauce|1 scallion, sliced',
          'Heat the oil in a wide skillet. Sauté mushrooms until browned and tender.|Stir in ginger, rice and soy sauce. If using leftovers, reheat to 165°F (74°C) throughout.|Top with sliced scallion.',
          'vegan,quick,weeknight'),
    _dish('tea', 'Fresh mint tea', 'Drink', 1, 1, 5,
          '8 fresh mint leaves|1 cup water|1 lemon wedge',
          'Bring water to a boil. Gently bruise the mint leaves and place them in a heatproof mug.|Pour the water over the mint. Cover and steep for 5 minutes.|Remove the mint, squeeze in the lemon and let the tea cool to your liking.',
          'drink,tea,vegan,gluten-free,quick'),
    _dish('cocoa', 'Cinnamon chocolate milk', 'Drink', 1, 3, 0,
          '2 tsp cocoa powder|1 tsp maple syrup|1 tbsp warm water|1 cup milk|1 pinch cinnamon',
          'Stir the cocoa, syrup and warm water into a smooth paste.|Add the milk and cinnamon, then whisk until frothy. Serve cold.',
          'drink,chocolate,milk,cocoa,sweet,vegetarian,gluten-free,quick'),
    _dish('lemonade', 'Strawberry lemonade', 'Drink', 2, 6, 0,
          '6 strawberries, hulled|1/4 cup lemon juice|2 tbsp maple syrup|1 1/2 cups cold water|Ice',
          'Crush the strawberries in a small pitcher with the lemon juice and maple syrup.|Stir in the water, taste and adjust the sweetness. Serve over ice.',
          'drink,lemonade,fruit,vegan,gluten-free,quick'),
    _dish('matcha', 'Iced vanilla matcha', 'Drink', 1, 4, 0,
          '1 tsp matcha powder|3 tbsp warm water|1 tsp maple syrup|1/4 tsp vanilla extract|3/4 cup oat milk|Ice',
          'Sift matcha into a cup and whisk in warm water until smooth and foamy.|Add maple syrup, vanilla and ice to a glass. Pour in oat milk and top with the whisked tea.',
          'drink,latte,matcha,tea,vegan,quick'),
    _dish('soda', 'Lime and cucumber soda', 'Drink', 1, 3, 0,
          '4 thin cucumber slices|1/2 lime, juiced|1 cup chilled sparkling water|Ice',
          'Press cucumber and lime together gently in a glass with the back of a spoon.|Fill with ice, add sparkling water and stir once.',
          'drink,mocktail,soda,vegan,gluten-free,quick'),
    _dish('chicken-salad', 'Crunchy lemon chicken salad', 'Lunch', 2, 10, 0,
          '1 cup chilled cooked chicken, shredded|1 celery stalk, diced|1 apple, diced|1/4 cup plain yogurt|1 tbsp lemon juice|1 tsp Dijon mustard|4 large lettuce leaves|Black pepper',
          'Whisk the yogurt, lemon and mustard together. Add pepper to taste.|Fold in chicken, celery and apple. Divide between the lettuce leaves and serve right away.',
          'chicken,rotisserie,salad,leftover,quick,no-cook'),
    _dish('soup', 'Tomato and white bean soup', 'Dinner', 3, 5, 20,
          '1 tbsp olive oil|1 onion, diced|2 garlic cloves, chopped|1 can crushed tomatoes|1 can white beans, rinsed|2 cups vegetable broth|1 tsp dried oregano|Salt and pepper',
          'Soften the onion in the oil over medium heat for 5 minutes. Stir in garlic and oregano.|Add the tomatoes, beans and broth. Simmer for 15 minutes.|Mash some of the beans with a spoon to thicken the soup, then season to taste.',
          'soup,vegan,one-pot'),
    _dish('hummus', 'Lemon hummus with cucumber', 'Snack', 3, 8, 0,
          '1 can chickpeas, rinsed|2 tbsp tahini|1 lemon, juiced|1 tbsp olive oil|2 tbsp cold water|1 pinch salt|1 cucumber',
          'Blend the chickpeas, tahini, lemon, oil, water and salt to a creamy dip. Add a splash of water if needed.|Slice the cucumber into sticks and serve with the hummus.',
          'snack,quick,vegan,gluten-free,dip'),
    _dish('apple', 'Peanut butter apple stacks', 'Snack', 1, 4, 0,
          '1 apple|1 tbsp peanut butter|1 tbsp raisins|1 pinch cinnamon',
          'Core the apple and slice into rings.|Spread each ring with peanut butter. Dot with raisins, sprinkle with cinnamon and stack two rings together.',
          'snack,quick,vegan,gluten-free'),
    _dish('yogurt', 'Blueberry yogurt swirl', 'Breakfast', 1, 4, 0,
          '1/2 cup blueberries|3/4 cup plain yogurt|1 tsp honey|1 tbsp toasted sunflower seeds',
          'Lightly mash half the berries with the honey.|Swirl into the yogurt. Finish with the whole berries and sunflower seeds.',
          'breakfast,snack,quick,vegetarian,gluten-free'),
    _dish('banana-smoothie', 'Banana and peanut butter shake', 'Drink', 1, 3, 0,
          '1 frozen sliced banana|1 tbsp peanut butter|3/4 cup milk|1 pinch cinnamon',
          'Blend the ingredients until smooth. Thin with extra milk as needed.|Pour into a tall glass and serve.',
          'drink,shake,breakfast,smoothie,vegetarian,gluten-free,quick'),
    _dish('pesto', 'Spinach pesto pasta', 'Dinner', 2, 5, 12,
          '6 oz spaghetti|2 cups baby spinach|2 tbsp sunflower seeds|1 lemon, zested and juiced|3 tbsp olive oil|1 garlic clove|Salt and pepper',
          'Boil spaghetti according to package directions. Reserve a cup of cooking water and drain.|Blend spinach, sunflower seeds, zest, oil, garlic and half the lemon juice. Add enough warm pasta water to make a sauce.|Toss the pasta with the sauce and loosen with more cooking water if needed. Season and add lemon to taste.',
          'pasta,vegetarian,vegan,weeknight'),
    _dish('curry', 'Coconut chickpea curry', 'Dinner', 3, 6, 18,
          '1 tbsp vegetable oil|1 small onion, sliced|1 tbsp curry powder|1 can chickpeas, rinsed|1 can coconut milk|2 cups spinach|1 lime|Salt to taste',
          'Cook the onion in oil until soft, about 5 minutes. Stir in curry powder until fragrant.|Add chickpeas and coconut milk. Simmer for about 12 minutes until slightly thickened.|Fold in spinach and cook until wilted. Season with lime and salt.',
          'curry,vegan,one-pot'),
    _dish('berries', 'Warm balsamic berries', 'Dessert', 2, 4, 5,
          '1 cup strawberries, quartered|1/2 cup blueberries|1 tbsp maple syrup|1 tsp balsamic vinegar|1/2 cup vanilla yogurt',
          'Warm the fruit and maple syrup in a small pan until the berries release their juices.|Take off the heat and stir in the vinegar. Spoon over yogurt.',
          'dessert,quick,vegetarian,gluten-free'),
]


def ideas():
    return copy.deepcopy(RECIPES)


def starter(key):
    dish = next((r for r in RECIPES if r['starter'] == key), None)
    if not dish:
        raise ValueError('Choose a current recipe suggestion.')
    return copy.deepcopy(dish)


PLURALS = {'berries': 'berry', 'strawberries': 'strawberry', 'blueberries': 'blueberry',
           'tomatoes': 'tomato', 'potatoes': 'potato', 'leaves': 'leaf', 'mangoes': 'mango',
           'peaches': 'peach', 'sandwiches': 'sandwich', 'lunches': 'lunch'}
DESCRIPTORS = set('bottle bag can bunch handful cup tbsp tsp gallon pint ounce slice clove box piece kilo pinch pound some few little only food leftover fresh dried chopped grated diced small medium large frozen plain cooked raw crushed sliced and the with for from use have got just make what how can which recipe could should pantry dinner lunch breakfast snack drink day idea that this want any using cook around simple leftover under minute one two three four five six seven eight nine ten'.split())


def words(text):
    return {PLURALS.get(w, w[:-1] if w.endswith('s') and not w.endswith(('ss', 'us')) else w)
            for w in re.findall(r"[\w-]{3,}", str(text).casefold())}


def ingredients_in(text):
    """Words for ranking, never an inventory or dietary guarantee."""
    return {w for w in words(text) - DESCRIPTORS if w.isalpha() or '-' in w}


def pantry_terms(context):
    from datetime import date
    current = context.get('today', '')
    pantry, soon = set(), set()
    for item in context.get('pantry', ()):
        if not item.get('quantity', 1):
            continue
        terms = ingredients_in(item.get('item', ''))
        if current and item.get('expiry_date'):
            try:
                days = (date.fromisoformat(item['expiry_date']) - date.fromisoformat(current)).days
                if days < 0:
                    continue
                if days <= 3:
                    soon.update(terms)
            except (TypeError, ValueError):
                pass
        pantry.update(terms)
    return pantry, soon


def matches_preferences(dietary, tags, foods):
    if re.search(r'\bvegan\b', dietary) and 'vegan' not in tags:
        return False
    if 'vegetarian' in dietary and not ({'vegan', 'vegetarian'} & tags):
        return False
    if re.search(r'gluten[ -]free|no gluten', dietary) and 'gluten-free' not in tags:
        return False
    if re.search(r'dairy[ -]free|no dairy', dietary) and not ({'dairy-free', 'vegan'} & tags):
        return False
    for value in re.findall(r'\b(?:no|without|avoid|allergic to)\s+([\w-]+)', dietary):
        if words(value) & foods:
            return False
    return True


def home_ideas(context, planned):
    """Reorder eligible originals using what's on hand, without writing a profile."""
    pantry, soon = pantry_terms(context)
    preference = str(context.get('preferences', {}).get('long_term_preferences') or '').casefold()
    likes = ingredients_in(preference)
    choices = []
    for row in RECIPES:
        ingredients = ingredients_in(' '.join(row['ingredients']))
        tags = words(' '.join(row['tags']))
        names = words(row['name'])
        if not matches_preferences(preference, tags, names | ingredients):
            continue
        rank = 2 * len(pantry & ingredients) + 2 * len(soon & ingredients)
        rank += len(likes & (ingredients | tags | names))
        if row['name'] in planned:
            rank -= 2
        choices.append((rank, row))
    return [row for _, row in sorted(choices, key=lambda pair: -pair[0])]


NUMBER_WORDS = ('zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve')
_AMOUNT = r'(?:\d{1,3}|'+'|'.join(NUMBER_WORDS)+r')'
_DURATION = r'(?:days?|min(?:ute)?s?|hours?|weeks?|meals?|dinners?|lunch(?:es)?|snacks?|drinks?|recipes?|breakfasts?|nights?|times?)'


def servings_requested(text):
    text = text.casefold()
    explicit = re.search(rf'\b({_AMOUNT})\s+(?:people|guests?|adults?|servings?|portions?)\b', text)
    match = explicit or re.search(rf'\b(?:serves?|servings?|for|feeds?)\s+(?:(?:a |my )?(?:family|group|party) of )?({_AMOUNT})\b(?![\s-]*{_DURATION}\b)',text)
    if not match:
        return None
    value = int(match[1]) if match[1].isnumeric() else NUMBER_WORDS.index(match[1])
    if not value:
        raise ValueError('Use at least one serving, or skip the number.')
    return value


def suggest(query, context, index=0, offset=0, pool=None):
    """Rank by explicit request first, then pantry overlap and remembered recipes."""
    request = query.casefold()
    prefs = context.get('preferences', {})
    preference = str(prefs.get('long_term_preferences') or '').casefold()
    terms = words(request) - {'with', 'and', 'for', 'have', 'plan', 'make', 'day', 'recipe',
                              'the', 'use', 'something', 'meal', 'what', 'can', 'few', 'from', 'this'}
    pantry, soon = pantry_terms(context)
    max_time = re.search(r'\b(under|less than|in|within|at most|up to)?\s*(\d{1,3})[ -]*(?:min(?:ute)?s?)\b', request)
    limit = int(max_time[2]) - int(max_time[1] in ('under', 'less than')) if max_time else None
    planned = set(context.get('recent_meals', []))
    preferred = ingredients_in(preference)
    drink = bool(re.search(r'\b(drinks?|smoothies?|coffee|latte|beverage|cocktail|mocktail|juice|spritz|tea|matcha|lemonade|soda|shake|chocolate milk|cocoa)\b', request))
    candidates = pool if pool is not None else context.get('recipes', []) + RECIPES
    options = []
    for row in candidates:
        ingredients = words(' '.join(row.get('ingredients') or []))
        name = words(row.get('name', ''))
        tags = words(' '.join(row.get('tags') or []) + ' ' + str(row.get('category', '')))
        if drink != bool((tags | name) & {'drink', 'beverage', 'smoothie', 'cocktail', 'mocktail', 'latte', 'tea', 'lemonade', 'juice', 'spritz', 'shake', 'coffee'}):
            continue
        if not matches_preferences(request + ' ' + preference, tags, ingredients | name):
            continue
        minutes = row.get('prep_minutes', 0) + row.get('cook_minutes', 0)
        if limit is not None and (not minutes or minutes > limit):
            continue
        score = 9 * len(terms & name) + 8 * len(terms & tags) + 5 * len(terms & ingredients)
        requested_style = next((t for t in ('tea','matcha','coffee','latte','lemonade','smoothie','cocoa','shake','soda','pasta','soup','salad','noodle','sandwich','dessert') if t in terms), None)
        if requested_style and requested_style in (name | tags):
            score += 22
        score += 2 * len(pantry & ingredients) + 2 * len(soon & ingredients)
        score += 2 if row.get('id') else 0
        score += min(3, len(preferred & (ingredients | tags | name)))
        score += 1 if (row.get('rating') or 0) >= 4 else 0
        score -= 3 if row.get('name') in planned else 0
        if 'quick' in request and minutes and minutes <= 15:
            score += 4
        options.append((score, row))
    if not options:
        raise ValueError('No close match in the selected recipes. Try another request or add your own recipe.')
    options.sort(key=lambda item: -item[0])
    # A saved original and its built-in card count as one suggestion.
    unique = {}
    for score, row in options:
        unique.setdefault(row['name'].casefold(), (score, row))
    options = list(unique.values())
    top = [r for s, r in options if s == options[0][0]]
    choices = top if offset == 0 else [r for _, r in options]
    # Rotate recipes within the requested category, including when an offset is set.
    slot = next((word for word in ('breakfast','lunch','dinner','snack','dessert') if word in terms), None)
    if slot and not drink and offset:
        relevant = [r for r in choices if slot in words(' '.join(r.get('tags') or [])+' '+str(r.get('category','')))]
        if relevant:
            choices = relevant
    selected = copy.deepcopy(choices[(index + offset) % len(choices)])
    if selected.get('id'):
        selected['recipe_id'] = selected.pop('id')
    target = servings_requested(request) or prefs.get('default_servings')
    if target and float(target) != float(selected.get('servings') or 1):
        result = scale_ingredients(selected.get('ingredients', []), selected.get('servings', 1), target, 'original')
        selected['ingredients'] = result['ingredients']
        selected['servings'] = target
    return selected
