"""Review decisions, household AI limits and the multi-day editor."""
import os
from unittest.mock import patch
from app.core.allowance import Allowance, INCLUDED_ID, PersonalLimits, units
from app.core.model_manager import ModelManager, OpenAIProvider
from app.core import document_store
if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class ReviewTests(KitchenTestCase):
    def test_account_gate_and_return(self):
        for path in ('/', '/welcome', '/calendar/organize', '/inspiration/rigatoni', '/settings/pro'):
            self.assertTrue(self.get(path).location.startswith('/login'))
        self.assertEqual(self.post('/try').status_code, 401)
        self.assertEqual(self.get('/api/session').status_code, 401)
        self.assertIn(b'rb-mark.svg?v=', self.get('/login').data)
        response = self.post('/register', form={'email':self.email, 'password':self.password,
                             'next':'/calendar?date=2027-03-21'})
        self.assertEqual(response.location, '/calendar?date=2027-03-21')
        self.assertIn(b'Edit week', self.get(response.location).data)

    def test_many_changes_atomic_and_reversible(self):
        self.register()
        for t in ('08:00','08:00','09:30'):
            self.api('/api/kitchen/entry', {'date':self.day, 'time':t, 'starter':'rigatoni'})
        before = self.calendar()
        entries = self.get('/api/kitchen/entries?start='+self.day+'&end='+self.day).get_json()['entries']
        a,b,c = entries
        day = '2027-03-22'
        moves = [dict(a, op='edit', target=day),dict(b, op='delete'),
                 dict(b, op='duplicate', name='A copy', target=day),
                 dict(c, op='edit', target=self.day, time='00:00'),
                 dict(op='new', target=self.day, name='Espresso')]
        def attempt(steps):
            return self.post('/api/kitchen/rearrange', {'changes':steps})
        for error in (dict(a, op='delete'),dict(c, op='edit', version='stale'),dict(op='new',target=day,name='')):
            self.assertEqual(attempt(moves+[error]).status_code, 400)
            self.assertEqual(self.calendar(),before)
        response = attempt(moves).get_json()
        self.assertEqual(response['count'],5)
        calendar = self.calendar()
        self.assertEqual(len(calendar[day]),2)
        self.assertTrue(all(item['ingredients'] for item in calendar[day].values()))
        self.assertEqual(len(calendar[self.day]),2)
        self.api('/api/kitchen/undo',{'token':response['undo']})
        self.assertEqual(before, self.calendar())

    def test_named_stock_no_made_up_display_amount(self):
        self.register()
        self.api('/api/kitchen/pantry',{'text':'Rice, two eggs'})
        items=self.export()['data']['inventory.json']
        self.assertTrue(items[0]['unmeasured'])
        self.assertEqual(items[1]['quantity'],2)
        self.assertFalse(items[1]['unmeasured'])
        self.api('/api/kitchen/pantry',{'id':items[0]['id'],'item':{'item':'Rice','quantity':'','staple':True}})
        rice=self.export()['data']['inventory.json'][0]
        self.assertTrue(rice['staple'] and rice['unmeasured'])

    def test_any_template_span_and_custom_interval(self):
        self.register()
        self.api('/api/kitchen/entry',{'name':'Tea', 'date':self.day,'repeat':4,'interval':3})
        self.assertEqual(len(self.calendar()),4)
        r=self.post('/calendar/planning',form={'action':'save_template','name':'My ten days','start':self.day,'days':'10'})
        self.assertEqual(r.status_code,302)
        self.assertIn(b'My ten days',self.get('/calendar/planning').data)
        self.assertEqual(len(self.export()['data']['plan_templates.json'][0]['days']),10)

    def test_default_beta_and_private_compare(self):
        self.register()
        self.assertIn(b'$4.99',self.get('/settings/pro').data)
        self.assertNotIn(b'Enable included AI', self.get('/settings/pro').data)
        form = {'action':'enable','model':'gpt-6-luna','permission':'yes'}
        self.assertEqual(self.post('/settings/pro',form=form).status_code,400)
        with patch.object(OpenAIProvider,'generate',return_value={'name':'Tea','servings':1}) as call:
            task={'prompt':'A little drink', 'model':'gpt-6-luna','provider':'openai','permission':True}
            self.assertEqual(self.post('/settings/compare',task).status_code,400)
            self.post('/settings',form={'permission':'openai','openai_key':'temporary-example'})
            self.assertEqual(self.post('/settings/compare',{**task,'permission':False}).status_code,400)
            self.assertEqual(self.post('/settings/compare',{**task,'provider':'google'}).status_code,400)
            self.assertFalse(call.called)
            answer = self.api('/settings/compare',task)
            self.assertEqual(answer['title'],'Tea')
            self.assertEqual(call.call_args.args[2],'A little drink')
            self.assertEqual(call.call_count,1)

    def test_compare_requires_available_personal_keys_and_checks_all_choices_before_spending(self):
        from bs4 import BeautifulSoup
        owner = self.register()
        limits = PersonalLimits(owner)
        path = '/settings/compare'
        choices = []
        with patch.object(ModelManager, 'generate') as generate:
            empty = BeautifulSoup(self.get(path).data, 'html.parser')
            self.assertIsNone(empty.select_one('#compareButton'))
            self.assertIn('Connect xAI', empty.get_text())
            for provider, key in [('google', 'gemini'), ('openai', 'openai'),
                                  ('anthropic', 'anthropic'), ('xai', 'xai')]:
                response = self.post('/settings', form={'permission':provider, key+'_key':'private-example'})
                self.assertEqual(response.status_code, 302)
            page = BeautifulSoup(self.get(path).data, 'html.parser')
            self.assertNotIn('private-example', str(page))
            for select in page.select('[data-model]'):
                self.assertEqual(select.option['value'], '')
                self.assertIsNone(select.select_one('[selected]'))
                choices.append({'provider':select['name'], 'model':select.select('option')[1]['value']})
            self.assertEqual([c['provider'] for c in choices], ['google', 'openai', 'anthropic', 'xai'])
            self.assertIn('disabled', page.select_one('#compareButton').attrs)
            review = {'review':choices, 'permission':True}
            self.assertEqual(self.api(path, review)['status'], 'ok')
            for invalid in ([], [None], [choices[0]]*2, choices+[choices[0]],
                            [dict(choices[0], model=INCLUDED_ID)], [dict(choices[0], provider='xai')]):
                self.assertEqual(self.post(path, dict(review, review=invalid)).status_code, 400)
            limits.configure(3, 6)
            self.assertEqual(self.post(path, review).status_code, 400)
            self.assertEqual(self.api(path, dict(review, review=choices[1:]))['status'], 'ok')
            self.post('/settings', form={'xai_key':''})
            self.assertEqual(self.post(path, dict(review, review=choices[1:])).status_code, 400)
            self.assertEqual(limits.status()['used'], 0)
            generate.assert_not_called()

    def test_xai_compare_sends_one_prompt_after_consent_and_stops_at_limit(self):
        owner = self.register()
        limits = PersonalLimits(owner)
        limits.configure(1, 1)
        path = '/settings/compare'
        with patch.object(OpenAIProvider, 'generate', autospec=True,
                          return_value={'name':'Tea', 'servings':1}) as generate:
            self.post('/settings', form={'permission':'xai', 'xai_key':'private-example'})
            task = {'provider':'xai', 'model':'grok-4.7', 'prompt':'A little drink', 'permission':True}
            self.assertIn(b'Grok 4.7', self.get(path).data)
            for invalid in (dict(task, permission=False), dict(task, provider='openai'), dict(task, prompt='')):
                self.assertEqual(self.post(path, invalid).status_code, 400)
            generate.assert_not_called()
            self.assertEqual(self.api(path, task)['title'], 'Tea')
            provider, model, _, text = generate.call_args.args[:4]
            self.assertEqual(provider.base_url, 'https://api.x.ai/v1')
            self.assertEqual((model, text), (task['model'], task['prompt']))
            self.assertEqual(self.get(path+'?usage=1').get_json()['left'], 0)
            self.assertEqual(self.post(path, task).status_code, 400)
            generate.assert_called_once()

    def test_household_credits_consent_warning_and_cap(self):
        owner=self.register()
        member='household-member'
        opts={'ARBY_INCLUDED_PROVIDER':'openai','ARBY_AI_FREE_KITCHENS':owner,'ARBY_INCLUDED_KEY':'private-hosted'}
        with patch.dict(os.environ,opts), patch.object(OpenAIProvider,'generate',return_value={'name':'Tea'}) as call:
            model=ModelManager(user_id=owner,base_dir=str(self.home))
            pool=model.allowance
            self.assertEqual(model.choose(),'builtin')
            with self.assertRaises(ValueError):
                model.generate(INCLUDED_ID,'Write','Tea')
            self.assertFalse(call.called)
            form={'action':'enable','model':'gpt-6-luna','permission':'yes'}
            self.assertEqual(self.post('/settings/pro',form=form).status_code,302)
            self.assertEqual(model.choose(), INCLUDED_ID)
            self.assertNotIn(b'private-hosted',self.get('/settings/pro').data)
            other=Allowance(member,owner)
            self.assertFalse(other.consented())
            other.choose('enable',pool.model)
            with other.request('','one'):
                pass
            self.assertEqual(pool.status()['left'],4)
            for _ in range(3):
                model.generate(INCLUDED_ID,'Write','Tea')
            self.assertTrue(pool.status()['warning'])
            self.assertIn(b'Use remaining credits',self.get('/settings/pro').data)
            with self.assertRaisesRegex(ValueError,'Confirm'):
                model.generate(INCLUDED_ID,'a','b')
            pool.choose('continue',pool.model)
            with self.assertRaisesRegex(ValueError,'Confirm'):
                with other.request('','x'):
                    pass
            model.generate(INCLUDED_ID,'a','b')
            self.assertEqual(call.call_count,4)
            self.assertEqual(call.call_args.args[0],'gpt-6-luna')
            self.assertEqual(pool.status()['left'],0)
            with self.assertRaisesRegex(ValueError,'0 remain'):
                model.generate(INCLUDED_ID,'a','b')
            with patch('app.core.allowance.period',return_value='2111-03'):
                self.assertEqual(pool.status()['left'],5)
            self.assertEqual(Allowance(owner,member).available,False)
            pool.choose('pause',None)
            self.assertEqual(model.choose(),'builtin')

    def test_failed_request_refund_and_strict_separation(self):
        owner=self.register()
        opts={'ARBY_INCLUDED_PROVIDER':'openai','ARBY_AI_PRO_KITCHENS':owner,'ARBY_INCLUDED_KEY':'private-hosted'}
        with patch.dict(os.environ,opts):
            model=ModelManager(user_id=owner,base_dir=str(self.home))
            personal=ModelManager(user_id=owner,base_dir=str(self.home),user_keys={'openai':'personal'})
            pool=model.allowance
            pool.choose('enable',pool.model)
            self.assertEqual(pool.status()['left'],60)
            with patch.object(OpenAIProvider,'generate',side_effect=ValueError('test secret')):
                with self.assertRaises(ValueError):
                    model.generate(INCLUDED_ID,'recipe','text')
            self.assertEqual(pool.status()['left'],60)
            with patch.object(OpenAIProvider,'generate',return_value={'result':'test'}):
                personal.generate('gpt-6-luna','recipe','text')
                self.assertEqual(pool.status()['left'],60)
                with document_store.atomic() as work:
                    model.generate(INCLUDED_ID,'recipe','x'*33000)
                    work.failed=True
            self.assertEqual(pool.status()['left'],58)
            with self.assertRaises(ValueError):
                model.add_custom_model(INCLUDED_ID,'Invalid','openai')
            with self.assertRaises(ValueError):
                model.generate_pdf(INCLUDED_ID,'prompt',b'bytes',None)
            self.assertEqual(units('','hello',True),2)
            self.assertRaises(ValueError,units,'','x'*96001)
