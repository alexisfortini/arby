"""Reproduce the iPhone feedback with a fictional saved recipe."""
from copy import deepcopy
from unittest.mock import patch

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class CrabCakeFlowTests(KitchenTestCase):
    def test_recipe_yield_plan_scale_and_superseded_drafts(self):
        self.register()
        base = {
            'name': 'Test Crab Cakes (without Mayo)', 'servings': 2,
            'ingredients': ['1 large egg', '16 oz crab meat'],
            'instructions': ['Stir the egg white with the crab.',
                             'Shape into 8 patties, about 3 oz each. Cook for 5 minutes.'],
        }
        recipe_id = self.api('/api/kitchen/recipe', {'recipe': base})['id']
        edited = {
            **base, 'name':'Test Crab Cakes (with Mayo)',
            'ingredients': [*base['ingredients'], '3 tbsp mayonnaise'],
            'instructions': ['Stir the egg white, mayonnaise and crab.', base['instructions'][1]],
        }

        def plan(recipe):
            return dict(tool='add_meal', summary=recipe['name'],
                        payload=dict(date=self.day, meal_data={**recipe,'recipe_id':recipe_id}))

        def send(thread, message, actions=()):
            with patch('app.core.capture.quick_reply', return_value=dict(reply='Draft ready.',actions=list(actions))) as stub:
                result = self.api('/api/conversations/'+thread+'/messages',
                                  dict(message=message, model_id='builtin', context={'today':self.day}))
            return result, stub

        thread, _ = send('new', 'Add crab cakes to tonight', [plan(base)])
        chat = thread['id']
        first = thread['messages'][-1]['proposal']
        thread, _ = send(chat, 'Edit the draft to add mayo', [plan(edited)])
        self.assertEqual(thread['messages'][1]['proposal']['status'], 'superseded')
        second = thread['messages'][-1]['proposal']
        expired = f'/api/conversations/{chat}/proposals/{second["id"]}'
        thread, stub = send(chat, 'Double the recipe for tonight')
        stub.assert_not_called()
        scaled = thread['messages'][-1]['proposal']
        self.assertIn('which part', scaled['checks']['0'])
        meal = scaled['actions'][0]['payload']['meal_data']
        self.assertEqual(meal['servings'], 4)
        self.assertIn('6 tbsp mayonnaise', meal['ingredients'])
        self.assertIn('16 patties, about 3 oz each. Cook for 5 minutes', meal['instructions'][1])
        self.assertEqual(self.post(expired, {'decision':'apply'}).status_code, 400)
        self.assertEqual(self.calendar(), {})
        source = {**edited, 'name':'Test Crab Cakes'}
        dinner = deepcopy(meal)
        dinner['name'] = source['name']
        save_recipe = dict(tool='save_recipe', summary=source['name'],
                           payload=dict(recipe_id=recipe_id,recipe=source))
        thread, _ = send(chat, 'Make sure the saved recipe kept its original yield and change the title',
                         [save_recipe, plan(dinner)])
        final = thread['messages'][-1]['proposal']
        applied = self.api(f'/api/conversations/{chat}/proposals/{final["id"]}', {'decision':'apply'})
        self.assertEqual(applied['messages'][-1]['proposal']['status'], 'applied')
        rows = list(self.calendar()[self.day].values())
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['name'],rows[0]['servings']), ('Test Crab Cakes',4))
        self.assertIn('6 tbsp mayonnaise', rows[0]['ingredients'])
        library = self.export()['data']['cookbook.json']
        self.assertEqual(len(library), 1)
        self.assertEqual((library[0]['id'],library[0]['servings']), (recipe_id,2))
        self.assertIn('3 tbsp mayonnaise', library[0]['ingredients'])
        stale = f'/api/conversations/{chat}/proposals/{first["id"]}'
        self.assertEqual(self.post(stale, {'decision':'apply'}).status_code, 400)
        restored = self.api(stale, {'decision':'restore'})['messages'][-1]['proposal']
        self.assertEqual(restored['status'], 'pending')
        self.assertNotEqual(restored['id'], first['id'])
        self.assertEqual(len(self.calendar()[self.day]), 1)

    def test_independent_proposals_for_the_same_day_remain_actionable(self):
        self.register()
        context={'today':self.day}
        first=self.api('/api/conversations/new/messages',
                       dict(message='Add a lemonade at noon',model_id='builtin',context=context))
        thread=self.api('/api/conversations/'+first['id']+'/messages',
                        dict(message='Add a tea at 4 pm',model_id='builtin',context=context))
        self.assertEqual([m['proposal']['status'] for m in thread['messages'] if 'proposal' in m],
                         ['pending','pending'])

    def test_removing_a_choice_retires_the_original_batch(self):
        self.register()
        context={'today':self.day}
        first=self.api('/api/conversations/new/messages',
                       dict(message='Plan three dinners',model_id='builtin',context=context))
        original=first['messages'][-1]['proposal']
        thread=self.api('/api/conversations/'+first['id']+'/messages',
                        dict(message='Skip the second one',model_id='builtin',context=context))
        self.assertEqual(thread['messages'][1]['proposal']['status'],'superseded')
        self.assertEqual(len(thread['messages'][-1]['proposal']['actions']),2)
        obsolete=f'/api/conversations/{first["id"]}/proposals/{original["id"]}'
        self.assertEqual(self.post(obsolete, {'decision':'apply'}).status_code,400)
