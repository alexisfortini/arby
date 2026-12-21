"""A pasted schedule is a reviewable draft. Names, dates and repeats survive editing."""
import unittest
from datetime import date
from app.core.plan_capture import plan_text
from app.core.capture import quick_reply

START = date(2026, 12, 15)


def entries(text, **extra):
    result = plan_text(text, START, **extra)
    return [(a['payload']['date'], *(a['payload']['meal_data'][k] for k in ('label','name','time'))) for a in result]


class PlanCaptureTests(unittest.TestCase):
    def test_shared_plan_round_trip(self):
        plan = 'Tue, Dec 15, 2026\n• 9:30 AM · Breakfast · Coffee\n• 11:45 AM · Pear\n• Break · Toast\n• Cake\n\nFri, Jan 8, 2027\n• 12:00 PM · My own label · Soup and crackers'
        self.assertEqual(entries(plan),[
            ('2026-12-15','Breakfast','Coffee','09:30'),('2026-12-15','','Pear','11:45'),
            ('2026-12-15','Break','Toast',''),('2026-12-15','','Cake',''),
            ('2027-01-08','My own label','Soup and crackers','12:00')])
        self.assertEqual(len(quick_reply(plan, {'today':START.isoformat()}, [])['actions']),5)

    def test_shared_recipes_join_repeat_entries_without_inventing_meals(self):
        note='Tue, Dec 15, 2026\n• 3:00 PM · Afternoon · Hibiscus tea\n• Hibiscus tea\n• Pear\n\n— Recipes from RB —\nHibiscus tea\nServes 1.5\nIngredients\n2 hibiscus bags\nSteps\n1. Steep for 5 minutes.'
        for source in (note,'Plan:\n'+note):
            draft=plan_text(source, START, [{'id':'saved','name':'Hibiscus tea','ingredients':['Different version']}])
            self.assertEqual(len(draft),3)
            for entry in draft[:2]:
                tea=entry['payload']['meal_data']
                self.assertEqual(tea['ingredients'],['2 hibiscus bags'])
                self.assertEqual(tea['servings'],1.5)
                self.assertEqual(tea['instructions'],['Steep for 5 minutes.'])
                self.assertNotIn('recipe_id',tea)
            self.assertEqual(draft[0]['payload']['meal_data']['time'],'15:00')
            self.assertEqual(draft[1]['payload']['meal_data']['time'],'')
            self.assertNotIn('ingredients',draft[2]['payload']['meal_data'])
        with self.assertRaisesRegex(ValueError,'same name'):
            plan_text(note+'\n\nHibiscus tea\nIngredients\nA different ingredient',START)

    def test_mixed_and_repeated(self):
        self.assertEqual(entries('Plan:\nMonday: 7 pm Cold brew; 7 pm Cold brew\nTuesday\n- 10:30 — Matcha\n- Post-run: Rice & beans at noon\nDay 3: Midnight coffee'),[
            ('2026-12-21','','Cold brew','19:00'),('2026-12-21','','Cold brew','19:00'),
            ('2026-12-22','','Matcha','10:30'),('2026-12-22','Post-run','Rice & beans','12:00'),
            ('2026-12-17','','coffee','00:00')])
        self.assertEqual(entries('Paste plan:\nSunday roast\nCucumber and dill\nTomorrow: Chai at 3pm')[-1],
            ('2026-12-16','','Chai','15:00'))

    def test_saved_recipe_link_always_unambiguous(self):
        draft = {'id':'toast-1','name':'Toast','ingredients':['Bread']}
        original = dict(draft)
        for recipes, link in [([draft],'toast-1'), ([draft,dict(draft,id='toast-2')],None), ([],None)]:
            recipe = plan_text('Paste plan:\n12 pm toast', START,recipes)[0]['payload']['meal_data']
            self.assertEqual(recipe.get('recipe_id'),link)
        self.assertEqual(draft,original)

    def test_lines_are_not_always_plans(self):
        for text in ['Tea\n1 tsp tea\n2 cups water', 'My cake\nIngredients: fresh fruit\nDirections: mix fruit',
                     'Sunday roast\nPotatoes at 3pm\n1 tsp salt','12 pm tea','Groceries:\nLimes\nGinger']:
            self.assertIsNone(plan_text(text, START),text)
        self.assertEqual(entries('Matcha at noon\nHot cocoa at 4 pm')[1][-1],'16:00')

    def test_errors_preserve_preview(self):
        for text in ['Plan:\nMonday\nTuesday', 'Plan:\n26:59 Meal', 'Plan:\n2026-02-30: Lime soda',
                     'Plan:\n'+('Tea\n'*201), 'Plan:\n'+'x'*201]:
            with self.assertRaises(ValueError, msg=text[:60]):
                plan_text(text, START)
