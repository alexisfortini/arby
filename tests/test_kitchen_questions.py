"""Read-only questions follow the same sources, clocks and grocery rules as the UI."""
from app.core.capture import quick_reply
from app.core.inspiration import servings_requested
from app.core.shopping_view import meal_item_key

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class KitchenAnswers(KitchenTestCase):
    def ask(self, question, **sources):
        message = self.api('/api/conversations/new/messages',
            {'message':question,'model_id':'builtin','context':{'today':self.day,**sources}})['messages'][-1]
        self.assertNotIn('proposal',message)
        return message['content']

    def test_groceries_use_the_same_meals_checkmarks_and_dates(self):
        self.guest()
        active = self.add(recipe={'name':'Toast','ingredients':['2 eggs','1 bun']})
        self.add(recipe={'name':'Leftovers','ingredients':['1 apple']},is_leftover=True)
        old = self.add(recipe={'name':'Finished','ingredients':['Yogurt']})
        self.api('/api/kitchen/entry', {'op':'complete', 'key':old['key'], 'date':self.day,
            'version':self.server.digest(self.calendar()[self.day][old['key']])})
        self.add(day='2027-03-22', recipe={'name':'Lemonade','ingredients':['2 lemons']})
        self.add(day='2027-04-04', recipe={'name':'In two weeks','ingredients':['Kiwi']})
        self.api('/api/kitchen/shop',{'items':['Rice', 'Rice']})
        identity = meal_item_key({'name':'Toast','meal_type':active['key'],'date':self.day,'ingredients':['2 eggs','1 bun']},1)
        self.api('/api/kitchen/shop',{'ids':[identity],'checked':True})
        today = self.ask('What do I need to buy today?')
        self.assertIn('2 eggs',today)
        self.assertIn('Rice × 2',today)
        for item in ('bun','Yogurt','apple','lemons','Kiwi'):
            self.assertNotIn(item,today)
        current = self.ask('What’s on my shopping list?')
        self.assertIn('lemons',current)
        self.assertNotIn('Kiwi',current)
        private = self.ask('Show me my grocery list', calendar=False)
        self.assertNotIn('Rice',private)
        self.assertIn('enable',private)

    def test_plan_lookups_do_not_suggest_instead_of_reading(self):
        self.guest()
        self.add('Toast',time='08:30',label='Breakfast')
        self.add('Bolognese',time='18:45',label='Dinner')
        self.add('Ice tea',day='2027-03-22',time='11:20')
        before=self.calendar()
        dinner = self.ask('When is dinner?')
        self.assertIn('6:45 PM',dinner)
        self.assertIn('Bolognese',self.ask('What’s for dinner?'))
        self.assertIn('don’t see',self.ask('What is planned for lunch today?'))
        suggestion = quick_reply('What’s for lunch tomorrow?', {'today':self.day,'calendar':before},[])
        self.assertIn('How about',suggestion['reply'])
        self.assertEqual(suggestion['actions'][0]['payload']['meal_data']['label'],'Lunch')
        self.assertEqual(suggestion['actions'][0]['payload']['date'],'2027-03-22')
        self.assertIn('Bolognese',dinner)
        self.assertNotIn('Toast',dinner)
        self.assertIn('Ice tea',self.ask('What is planned tomorrow?'))
        self.assertIn('Toast',self.ask('What’s next?'))
        self.assertIn('Toast',self.ask('What’s on the menu today?'))
        self.assertIn('Ice tea',self.ask('Show me my calendar for this week'))
        self.assertNotIn('Toast',self.ask('What’s on the menu?',calendar=False))
        self.assertEqual(self.calendar(),before)

    def test_named_recipes_respect_source_selection(self):
        self.guest()
        item=self.api('/api/kitchen/recipe',{'starter':'toast'})
        self.assertIn('/library/view/'+item['id'],self.ask('Find my recipes with avocado'))
        self.assertNotIn(item['id'],self.ask('Open my cookbook',library=False))

    def test_spoken_servings_and_time_count_are_independent(self):
        for value, expected in [('serves five',5), ('for a family of four',4),
                ('for two days',None), ('for 2 nights',None), ('for 30 min',None),
                ('for 4 days for 3',3),('for twelve people',12),('2 portions',2)]:
            self.assertEqual(servings_requested(value),expected,value)
        full=quick_reply('Plan three dinners starting today for six people',{'today':self.day},[])['actions']
        self.assertEqual([row['payload']['meal_data']['servings'] for row in full],[6,6,6])
        self.assertIn('18 oz rigatoni', ' '.join(full[0]['payload']['meal_data']['ingredients']))
        for text in ['What can I make for dinner?', 'What’s a good dinner for two?', 'What should I make for dinner?']:
            self.assertTrue(quick_reply(text,{'today':self.day},[])['actions'],text)
