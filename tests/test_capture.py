"""Suggestions and edits that must work without a provider, account, or full pantry."""
import unittest
from copy import deepcopy

from app.core.capture import entry_shortcut, pantry_items, quick_reply, read_recipe

TODAY = '2026-12-15'  # Tuesday


def ask(message, previous=None, **context):
    messages = [{'role':'assistant', 'proposal':{'status':'pending', 'actions':previous}}] if previous else []
    return quick_reply(message, {'today':TODAY, **context}, messages)['actions']


def names(rows):
    return [(a['payload'].get('meal_data') or a['payload'].get('recipe'))['name'] for a in rows]


def dates(rows):
    return [row['payload']['date'] for row in rows]


class CaptureTests(unittest.TestCase):
    def test_read_recipe_without_key(self):
        draft = read_recipe('Lime tea ingredients: 2 limes, 2 cups water. Steps: 1. Boil. 2. Stir.')
        self.assertEqual(draft['name'], 'Lime tea')
        self.assertEqual(len(draft['ingredients']), 2)
        self.assertEqual(len(draft['instructions']), 2)
        plain = ask('Add a small drink at 10 AM')
        self.assertEqual(names(plain), ['Small drink'])
        self.assertEqual(plain[0]['payload']['meal_data']['time'], '10:00')

    def test_pending_edit_changes_only_one_meal(self):
        plan = ask('Plan three dinners starting today')
        original = deepcopy(plan)
        self.assertEqual(len(set(names(plan))), 3)
        for target in ('day 2', 'the second dinner', 'the second one', '2nd', 'Wednesday'):
            moved = ask(f'Move {target} to Friday at noon', plan)
            self.assertEqual(names(moved),names(plan), target)
            self.assertEqual(dates(moved),[TODAY, '2026-12-18', '2026-12-17'],target)
            self.assertEqual(moved[1]['payload']['meal_data']['time'],'12:00')
            self.assertEqual(moved[0]['payload']['meal_data']['time'],'')
        self.assertEqual(plan,original)

    def test_swap_replacement_and_skip_keep_order(self):
        plan = ask('Plan three dinners starting today')
        changed = ask('Swap the first and third',plan)
        self.assertEqual(names(changed),names(plan)[::-1])
        self.assertEqual(dates(changed),dates(plan))
        replaced = ask('Replace day two with tacos', changed)
        self.assertIn('tacos',names(replaced)[1])
        self.assertTrue(replaced[1]['payload']['meal_data']['ingredients'])
        self.assertEqual(dates(replaced),dates(plan))
        final = ask('Skip the last one',replaced)
        self.assertEqual(names(final),names(replaced)[:2])
        custom = ask('Change the first to our family dinner', final)
        self.assertEqual(names(custom)[0],'Our family dinner')
        self.assertFalse(custom[0]['payload']['meal_data'].get('ingredients'))

    def test_replacing_a_dish_preserves_servings_and_accepts_overrides(self):
        plan = ask('Plan three dinners for four people')
        changed = ask('Replace the second dinner with tacos',plan)
        self.assertEqual([r['payload']['meal_data']['servings'] for r in changed],[4,4,4])
        resized = ask('Make the second dinner for two',changed)
        self.assertEqual([r['payload']['meal_data']['servings'] for r in resized],[4,2,4])
        self.assertNotEqual(changed[1]['payload']['meal_data']['ingredients'],resized[1]['payload']['meal_data']['ingredients'])
        small = ask('Replace the second dinner with tacos for two',plan)
        self.assertEqual(resized[1]['payload']['meal_data']['ingredients'],small[1]['payload']['meal_data']['ingredients'])
        self.assertEqual(names(resized),names(small))
        self.assertEqual([r['payload']['meal_data']['servings'] for r in plan],[4]*3)

    def test_skip_a_day_with_multiple_entries(self):
        rows=ask('Plan three days of lunch and dinner')
        self.assertEqual(len(rows),6)
        self.assertEqual(dates(ask('Skip tomorrow',rows)),[TODAY,TODAY,'2026-12-17','2026-12-17'])
        changed=ask('Move day one to Friday',rows)
        self.assertEqual(dates(changed),['2026-12-18']*2+dates(rows)[2:])

    def test_freeform_plan_keeps_label_order_times_and_duplicates(self):
        rows = ask('Plan 2 days of coffee at eight am, snack at 9am, snack at noon and supper at 6 pm')
        self.assertEqual(len(rows),8)
        meals = [a['payload']['meal_data'] for a in rows]
        self.assertEqual([m['label'] for m in meals],['Coffee','Snack','Snack','Supper']*2)
        self.assertEqual([m['time'] for m in meals],['08:00','09:00','12:00','18:00']*2)
        self.assertEqual(meals[4]['name'],meals[0]['name'])
        rows = ask('Please plan pre-run fuel, afternoon tea and supper for 2 days')
        labels = [a['payload']['meal_data']['label'] for a in rows]
        self.assertEqual(labels,['Pre-run fuel','Afternoon tea','Supper']*2)
        self.assertEqual(len(ask('Plan three dinners with no coffee')),3)
        self.assertEqual(len(ask('Plan a day of coffee and dessert')),2)

    def test_substitution_preserves_original_and_moves_recipe(self):
        rows = ask('Pear tea\nServes 1\nIngredients: 1 pear\n1 cup tea\nSteps: Slice the pear and serve.')
        original = deepcopy(rows)
        changed=ask('Use plum instead of pear',rows)
        draft=changed[0]['payload']['recipe']
        self.assertEqual(draft['name'],'Plum tea')
        self.assertEqual(draft['ingredients'],['1 plum','1 cup tea'])
        self.assertEqual(draft['instructions'],['Slice the plum and serve.'])
        self.assertEqual(rows, original)
        self.assertIn('pear',draft['original_text'])
        for_four = ask('Make it for four',changed)
        timed = ask('Add it to my plan tomorrow at 2:30 pm',for_four)
        self.assertEqual(timed[0]['tool'],'add_meal')
        meal = timed[0]['payload']['meal_data']
        self.assertEqual(meal['time'],'14:30')
        self.assertEqual(meal['ingredients'],['4 plum','4 cup tea'])
        self.assertEqual(dates(timed),['2026-12-16'])

    def test_substitution_only_replaces_words(self):
        rows = ask('Pineapple cake\nIngredients: 1 pineapple\n1 apple\nSteps: Slice the apple.')
        revised = ask('Replace apple with mango',rows)
        self.assertEqual(revised[0]['payload']['recipe']['ingredients'],['1 pineapple','1 mango'])
        self.assertEqual(names(revised),['Pineapple cake'])

    def test_pantry_fractions_and_many_dates(self):
        items=pantry_items('I have two lemons, ½ lb peaches and some tea')
        self.assertEqual([f['item'] for f in items],['lemons','peaches','tea'])
        self.assertEqual([f['quantity'] for f in items],[2,.5,1])
        extra=pantry_items('1 block Parmesan, 2 sprigs basil')
        self.assertEqual([(f['quantity'],f['unit'],f['item']) for f in extra],[(1,'block','Parmesan'),(2,'sprigs','basil')])
        self.assertEqual(entry_shortcut('3:15 pm Matcha', TODAY),{'name':'Matcha','time':'15:15'})
        self.assertEqual(entry_shortcut('Iced coffee at noon', TODAY),{'name':'Iced coffee','time':'12:00'})
        self.assertEqual(entry_shortcut('Midnight snack', TODAY),{'name':'Midnight snack'})

    def test_dictated_times_and_weekday_repeats(self):
        rows = ask('Add a matcha latte each morning at eight thirty for two weeks')
        self.assertEqual(names(rows), ['Matcha latte'] * 14)
        self.assertEqual({a['payload']['meal_data']['time'] for a in rows}, {'08:30'})
        self.assertEqual(dates(rows)[-1], '2026-12-28')
        edited = ask('Skip tomorrow', rows)
        self.assertEqual(len(edited),13)
        self.assertNotIn('2026-12-16',dates(edited))
        rows = ask('Could you add tea every weekday at half past five in the afternoon for 2 weeks?')
        self.assertEqual(len(rows), 10)
        self.assertEqual(dates(rows)[4], '2026-12-21')
        self.assertEqual(rows[0]['payload']['meal_data']['time'], '17:30')
        self.assertEqual(names(rows)[0], 'Tea')
        self.assertEqual(dates(ask('Add toast every Monday and Thursday for two weeks')),
                         ['2026-12-17','2026-12-21','2026-12-24','2026-12-28'])
        self.assertEqual(dates(ask('Add an orange weekly for three weeks')),
                         [TODAY, '2026-12-22', '2026-12-29'])
        self.assertEqual(dates(ask('Add a bagel daily for two days starting tomorrow')),
                         ['2026-12-16', '2026-12-17'])
        with self.assertRaises(ValueError):
            ask('Add tea daily for 90 weeks')

    def test_spoken_clocks_do_not_consume_food_names_or_measurements(self):
        for line, dish, time in [('Toast at quarter to nine','Toast','08:45'),
                ('Coffee at ten thirty-five pm','Coffee','22:35'),
                ('A bite at 15:40','A bite','15:40')]:
            self.assertEqual(entry_shortcut(line, TODAY),{'name':dish,'time':time})
        items = ask('Log two eggs at quarter to nine this morning')
        self.assertEqual(names(items),['Two eggs'])
        self.assertTrue(items[0]['payload']['log'])
        self.assertEqual(names(ask('Add dinner at Five Guys')), ['Dinner at Five Guys'])
        self.assertEqual(names(ask('Add two eggs and toast at six pm and tea at seven pm')),['Two eggs and toast','Tea'])
        moved = ask('Move the second one to tomorrow at seven pm',ask('Plan three dinners'))
        self.assertEqual(moved[1]['payload']['meal_data']['time'],'19:00')

    def test_repeated_plan_is_different_from_named_entry(self):
        rows = ask('Plan dinner every weekday for a week')
        self.assertEqual(len(rows),5)
        self.assertNotIn('Dinner',names(rows))
        self.assertTrue(all(a['payload']['meal_data']['ingredients'] for a in rows))
        self.assertEqual(names(ask('Add family dinner every Friday for two weeks')), ['Family dinner'] * 2)

    def test_no_cross_draft_changes(self):
        rows = ask('Plan three dinners starting today')
        self.assertEqual(ask('Move my coffee to tomorrow at noon',rows),[])
        message = {'role':'assistant', 'proposal':{'status':'applied', 'actions':rows}}
        result=quick_reply('Move the second one to Friday',{'today':TODAY},[message])
        self.assertFalse(result['actions'])


class PantrySuggestions(unittest.TestCase):
    def test_use_ingredients_does_not_add_to_pantry(self):
        for phrase, match in [
                ('I have rice, mushrooms and ginger', 'Ginger mushroom rice'),
                ('What can I make with rice\nmushrooms\nginger', 'Ginger mushroom rice'),
                ('What can I make with lemons and strawberries', 'Strawberry lemonade'),
                ('What can I make with eggs and avocado', 'Avocado & egg toast')]:
            with self.subTest(phrase=phrase):
                rows = ask(phrase)
                self.assertEqual([row['tool'] for row in rows], ['add_meal'])
                self.assertEqual(names(rows), [match])
        result = quick_reply('What can I make with ground turkey?', {'today': TODAY}, [])
        self.assertIn('couldn’t match', result['reply'])

    def test_do_not_add_a_pantry_question_as_an_item(self):
        context = {'today':TODAY, 'pantry':[{'item':'Mushrooms', 'quantity':2}]}
        for text in ('What’s in my pantry?', 'Show me my pantry'):
            reply = quick_reply(text, context, [])
            self.assertEqual(reply['actions'], [])
            self.assertIn('Mushrooms', reply['reply'])
        self.assertEqual(names(ask('What can I make with what I have?', pantry=context['pantry'])),
                         ['Ginger mushroom rice'])
        self.assertEqual(ask('Add eggs to my pantry')[0]['tool'], 'add_pantry')

    def test_pantry_ranking_dates_disabled_sources_and_time_limits(self):
        from app.core.inspiration import home_ideas, pantry_terms
        context = {'today':TODAY,'pantry':[{'item':'Salt','quantity':0},
                                          {'item':'Tomatoes','expiry_date':'2026-10-10'},
                                          {'item':'Mushrooms','expiry_date':'2026-12-16'}]}
        self.assertEqual(pantry_terms(context), ({'mushroom'}, {'mushroom'}))
        self.assertEqual(home_ideas(context, set())[0]['starter'], 'rice')
        self.assertEqual(home_ideas({'today':TODAY}, set())[0]['starter'], 'rigatoni')
        self.assertNotEqual(home_ideas({'today':TODAY}, {'Spicy tomato rigatoni'})[0]['starter'], 'rigatoni')
        context['preferences']={'long_term_preferences':'Vegan, avoid mushrooms'}
        options = home_ideas(context, set())
        self.assertTrue(options)
        for recipe in options:
            self.assertIn('vegan', recipe['tags'])
            self.assertNotIn('mushroom', str(recipe['ingredients']).lower())
        dish = ask('Suggest a snack in under 8 minutes')[0]['payload']['meal_data']
        self.assertLess(dish['prep_minutes'] + dish['cook_minutes'], 8)

if __name__ == '__main__':
    unittest.main()
