"""A saved recipe plan is free to draft and preserves the cookbook recipe."""
import json
from unittest.mock import patch

from app.core.cookbook_manager import CookbookManager
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class SavedPlanTests(KitchenTestCase):
    def library(self):
        owner = self.register()
        cookbook = CookbookManager(str(self.state / 'users' / owner), {})
        for recipe in (
            {'id':'pdf-rice', 'name':'Saffron Rice', 'source':'pdf', 'filename':'rice.pdf',
             'category':'Main', 'ingredients':['2 cups rice', '1 pinch saffron'],
             'instructions':['Cover the pan and simmer for 15 minutes.'], 'servings':4},
            {'id':'notes-salmon', 'name':'Roast Salmon', 'source':'manual', 'category':'Main',
             'ingredients':['1 sake-marinated salmon fillet'], 'instructions':['Roast on a rimmed pan.']},
            {'id':'starter-old', 'name':'Invented Rice', 'source':'Arby', 'starter':'rice',
             'category':'Main', 'ingredients':['1 cup rice'], 'instructions':['Cook.']},
        ):
            cookbook.add_recipe(recipe)
        return {'model':'test', 'mix':50, 'start':self.day, 'duration':3, 'labels':'Dinner',
                'providerOptIn':True, 'use_cookbook':True}

    def draft(self, body):
        target = self.api('/api/kitchen/plan', body)['url']
        return self.get('/api/conversations/' + target.split('id=',1)[1]).get_json()['messages'][-1]

    def test_default_plan_uses_real_saved_recipes_and_repeats_instead_of_generating(self):
        body = self.library()
        with patch.object(ModelManager, 'choose', return_value='test'), patch.object(ModelManager, 'generate') as call:
            result = self.draft(body)
            call.assert_not_called()
        meals = [step['payload']['meal_data'] for step in result['proposal']['actions']]
        self.assertEqual(result['model'], 'builtin')
        self.assertEqual([meal['recipe_id'] for meal in meals], ['pdf-rice', 'notes-salmon', 'pdf-rice'])
        self.assertEqual(meals[0]['ingredients'], ['2 cups rice', '1 pinch saffron'])
        self.assertEqual(meals[0]['instructions'], ['Cover the pan and simmer for 15 minutes.'])
        self.assertEqual(meals[0]['servings'], 4)
        self.assertEqual(self.calendar(), {})

    def test_chat_uses_saved_recipes_with_an_external_model_selected(self):
        self.library()
        body = {'message':'Plan three dinners starting today.', 'model_id':'test',
                'context':{'today':self.day, 'library':True}}
        with patch.object(ModelManager, 'choose', return_value='test'), patch.object(ModelManager, 'generate') as call:
            result = self.api('/api/conversations/new/messages', body)['messages'][-1]
            call.assert_not_called()
        self.assertIn('from your saved recipes', result['content'])
        meals = [step['payload']['meal_data'] for step in result['proposal']['actions']]
        self.assertEqual([meal['recipe_id'] for meal in meals], ['pdf-rice', 'notes-salmon', 'pdf-rice'])
        self.assertEqual(meals[0]['ingredients'], ['2 cups rice', '1 pinch saffron'])
        self.assertEqual(self.calendar(), {})

    def test_calendar_handoff_uses_date_for_scheduling_not_recipe_matching(self):
        self.library()
        body = {'message':'Plan dinner for 3 days starting 2030-01-20.', 'model_id':'builtin',
                'context':{'today':'2030-01-12', 'library':True}}
        result = self.api('/api/conversations/new/messages', body)['messages'][-1]
        actions = result['proposal']['actions']
        self.assertEqual([a['payload']['date'] for a in actions], ['2030-01-20','2030-01-21','2030-01-22'])
        self.assertEqual(actions[0]['payload']['meal_data']['recipe_id'], 'pdf-rice')
        self.assertEqual(self.calendar(), {})

    def test_unmatched_slots_stay_open_and_an_empty_match_reports_the_problem(self):
        body = self.library()
        with patch.object(ModelManager, 'choose', return_value='test'), patch.object(ModelManager, 'generate') as call:
            result = self.draft({**body, 'duration':1, 'labels':'Dinner, Drink'})
            self.assertEqual(len(result['proposal']['actions']),1)
            self.assertIn('1 request is still open', result['content'])
            none = self.post('/api/kitchen/plan', {**body, 'ideas':'Trout'})
            self.assertEqual(none.status_code,400)
            self.assertIn('None of your saved recipes', none.get_json()['message'])
            call.assert_not_called()

    def test_explicit_new_mode_does_not_share_saved_recipes(self):
        body = self.library()
        def generation(**kwargs):
            prompt = json.loads(kwargs['user_prompt'])
            self.assertNotIn('recipes', prompt['kitchen'])
            return {'summary_message':'Plan', 'meals':[
                {'date':request['date'], 'meal_type':request['meal_type'], 'recipe':{'name':'Made to order'}}
                for request in prompt['requests']
            ]}
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', side_effect=generation) as call:
            selected = self.draft({**body, 'duration':1, 'mix':100})
            call.assert_called_once()
        self.assertEqual(selected['proposal']['actions'][0]['summary'], 'Made to order')
