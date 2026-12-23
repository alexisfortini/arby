"""Source-backed chat suggestions rank saved recipes without copying or rewriting them."""
from copy import deepcopy
from unittest import TestCase

from app.core.recipe_choices import (
    asks_for_other_choices, choice_card, is_recipe_discovery, is_saved_recipe, recipe_choices, starter_choices,
)


def recipe(identity, name, *ingredients, source='pdf', category='Main', **details):
    return {
        'id': identity, 'name': name, 'source': source, 'category': category,
        'ingredients': list(ingredients), 'instructions': ['Use the original steps.'],
        'servings': 4, 'prep_minutes': 8, 'cook_minutes': 12, **details,
    }


class RecipeChoicesTests(TestCase):
    def test_discovery_preserves_explicit_actions_and_imports(self):
        for question in (
            'What can I make tonight?', 'What should we cook with rice and eggs?',
            'I’m not sure what to make', 'Any ideas for lunch?', 'Give me dinner ideas',
            'Recipe for red lentil soup', 'Surprise me', 'What else can I make?',
        ):
            with self.subTest(question=question):
                self.assertTrue(is_recipe_discovery(question))
        for message in (
            'Plan dinner for the next three days', 'What could I make every weekday?',
            'Could you add chili to tomorrow?', 'Show me my current shopping list',
            'Save this recipe for dinner', 'Macaroni\nIngredients: pasta\nInstructions: cook it',
            'Something else',
        ):
            with self.subTest(message=message):
                self.assertFalse(is_recipe_discovery(message))
        for message in ('Something else', 'Any other options?', 'What else could I make?'):
            self.assertTrue(asks_for_other_choices(message))
            self.assertTrue(is_recipe_discovery(message, following_choices=True))

    def test_broad_ideas_are_real_distinct_and_kept_exactly(self):
        rice = recipe('rice-pdf', 'Wild Rice Casserole', '2 cups wild rice', '2 carrots',
                      filename='editorial-library.pdf', original_text='Private PDF transcription')
        chicken = recipe('chicken-pdf', 'Skillet Chicken', '2 chicken thighs')
        soup = recipe('soup-user', 'Lentil Soup', '1 cup lentils', source='manual')
        duplicate = recipe('rice-manual', 'Wild rice casserole', 'rice', source='user')
        starter = recipe('starter', 'AI Rice', 'rice', source='arby', starter='rice')
        invented = recipe('ai', 'Generated Chicken', 'chicken', source='AI-generated')
        dessert = recipe('dessert', 'Chocolate Pudding', 'cocoa', category='Dessert')
        draft = {**recipe('draft-1', 'Missing directions', 'rice'), 'instructions': []}
        context = {'recipes':[duplicate, starter, chicken, invented, rice, soup, dessert, draft],
                   'pantry':[{'item': 'wild rice', 'quantity': 1}]}
        frozen = deepcopy(context)
        output = recipe_choices('What can I make tonight?', context)
        self.assertEqual([r['id'] for r in output], ['rice-pdf', 'chicken-pdf', 'soup-user'])
        self.assertEqual(output[0]['ingredients'], ['2 cups wild rice', '2 carrots'])
        self.assertEqual(output[0]['instructions'], rice['instructions'])
        self.assertEqual(context, frozen)
        self.assertFalse(is_saved_recipe(draft))

    def test_saved_recipe_matches_rank_by_intent_and_filters(self):
        exact = recipe('p1', 'Wild Rice and Egg Bowl', 'rice', 'eggs', 'milk')
        alternate = recipe('p2', 'Fried Rice with Egg', 'rice', 'eggs', 'sesame oil')
        partial = recipe('r3', 'Rice Pilaf', 'rice', 'chicken stock', source='manual')
        quick = {**recipe('p4', 'Egg Drop Salad', 'eggs', 'onion'), 'cook_minutes':2}
        context = {'recipes':[partial, alternate, exact, quick]}
        by_topic = recipe_choices('What can we make with rice and eggs?', context)
        self.assertEqual([row['id'] for row in by_topic[:2]], ['p2', 'p1'])
        self.assertEqual(recipe_choices('What can we make with rice without milk?', context)[0]['id'], 'p2')
        fast = recipe_choices('What can we make with eggs in 15 minutes?', context)
        self.assertEqual([row['id'] for row in fast], ['p4'])
        self.assertEqual(recipe_choices('What can we make with asparagus?', context), [])

    def test_starters_honor_meal_time_food_preferences_and_search_scope(self):
        context = {'preferences': {'long_term_preferences': 'vegan'}}
        choices = starter_choices('What can I make for dinner under 20 minutes without garlic?', context)
        self.assertTrue(choices)
        for row in choices:
            self.assertLess(row['prep_minutes'] + row['cook_minutes'], 20)
            self.assertIn('vegan', row['tags'])
            self.assertNotIn('garlic', ' '.join(row['ingredients']).casefold())
        self.assertEqual(starter_choices('What can I make in 1 minute?', context), [])
        self.assertEqual(starter_choices('What can I make from my PDFs?', context), [])
        self.assertEqual(starter_choices('What can I make with lobster and rice?', context), [])
        pots = starter_choices('Suggest three dinners I can make in one pot.', {})
        self.assertTrue(pots)
        self.assertTrue(all('one-pot' in row['tags'] for row in pots))

    def test_pdf_filter_and_previous_choices(self):
        pdf = recipe('from-pdf', 'Garlic Soup', 'garlic')
        manual = recipe('from-link', 'Garlic Pasta', 'garlic', source='user', source_url='https://example.test/garlic')
        context = {'recipes':[manual, pdf]}
        self.assertEqual([r['id'] for r in recipe_choices('Which recipe from my PDFs?', context)], ['from-pdf'])
        self.assertEqual([r['id'] for r in recipe_choices('Something else', context, exclude=('from-pdf',))], ['from-link'])
        self.assertEqual(recipe_choices('Give me more ideas', context, exclude=('from-pdf','from-link')), [])

    def test_preview_preserves_real_image_and_omits_source_content(self):
        saved = recipe('from-pdf', 'Tuna Salad', 'tuna', filename='private-filename.pdf',
                       original_text='Private source content', image_url='/media/recipe_images/my-tuna.webp')
        preview_url = '/library/view/from-pdf'
        view = choice_card(saved, preview_url)
        self.assertEqual(view['recipe_url'], preview_url)
        self.assertEqual(view['source_label'], 'From your PDF library')
        self.assertEqual(view['image_url'], '/media/recipe_images/my-tuna.webp')
        self.assertNotIn('filename', view)
        self.assertNotIn('original_text', view)
        fallback = choice_card({**saved, 'image_url':'/static/food/salad.webp'}, preview_url)
        self.assertIsNone(fallback['image_url'])
        self.assertIsNone(choice_card({**saved, 'image_url':None}, preview_url)['image_url'])
        self.assertEqual(view['cook_url'], '/library/cook/from-pdf')
