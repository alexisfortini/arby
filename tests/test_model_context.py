"""Connections see selected kitchen fields and the estimate uses the same plan."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from app.core.model_context import for_provider, draft_for_provider, carry_sources
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class SelectedFields(unittest.TestCase):
    def test_unmeasured_staples_do_not_claim_a_quantity(self):
        row = {'item':'Olive oil','quantity':1,'unit':'ct','unmeasured':True,'staple':True}
        self.assertEqual(for_provider({'pantry':[row]},'what can I use?')['pantry'],
                         [{'item':'Olive oil','unmeasured':True,'staple':True}])

    def test_long_imports_do_not_displace_current_meals(self):
        def dish(i):
            return {'id':'rec-'+str(i), 'name': 'Family dish '+str(i),
                    'source_url':'https://example.test/private', 'image_url':'/media/private.webp',
                    'ingredients':['1 potato'], 'instructions':['Bake until tender.'],
                    'original_text':'not part of this request' * 500, 'notes':'private note',
                    'filename':'/folder/private.pdf'}
        source={'today':'2026-12-15', 'recipes':[dish(i) for i in range(150)],
                'calendar':{'2026-12-16':{'dinner':dish(5)}, '2026-12-17':{'lunch':dish(7)}},
                'pantry':[{'item':'potatoes','quantity':3,'private':'other data'}],
                'preferences':{'default_servings':2,'provider_keys':'private'}}
        previous=deepcopy(source)
        result=for_provider(source,'Help with 2026-12-16')
        self.assertEqual(source,previous)
        self.assertEqual(result['pantry'],[{'item':'potatoes','quantity':3}])
        self.assertNotIn('private',json.dumps(result))
        self.assertNotIn('not part',json.dumps(result))
        self.assertLess(len(json.dumps(result)),18000)
        self.assertIn('instructions',result['calendar']['2026-12-16']['dinner'])
        self.assertTrue(result['calendar']['2026-12-17']['lunch']['summary_only'])
        self.assertIn('ingredients',result['recipes'][0])
        self.assertTrue(result['recipes'][-1]['summary_only'])
        self.assertNotIn('ideas',result)

    def test_carry_attribution_without_media_or_rewriting_a_new_recipe(self):
        payload={'recipe':{'name':'Spiced tea','original_text':'original','ingredients':['Tea'],
            'notes':'sweet','image_url':'private','source_url':'https://example.test/menu'}}
        original=[{'tool':'save_recipe','payload':payload}]
        work=draft_for_provider(original)
        self.assertNotIn('original',json.dumps(work))
        self.assertNotIn('private',json.dumps(work))
        self.assertEqual(work[0]['payload']['recipe']['notes'],'sweet')
        new=[{'tool':'add_meal','payload':{'meal_data':{'name':'Spiced tea'}}},
             {'tool':'add_meal','payload':{'meal_data':{'name':'Coffee'}}}]
        carry_sources(new,original)
        self.assertEqual(new[0]['payload']['meal_data']['original_text'],'original')
        self.assertNotIn('original_text',new[1]['payload']['meal_data'])


class ModelRequestTests(KitchenTestCase):
    def test_empty_kitchen_discovery_offers_real_starters_without_writes_or_model_calls(self):
        self.register()
        with patch.object(ModelManager, 'generate', side_effect=AssertionError('Unexpected provider call')):
            def ask(text, thread='new', **context):
                return self.api(f'/api/conversations/{thread}/messages', {
                    'message': text, 'model_id': 'builtin', 'context': context})

            first = ask('Give me three dinner ideas I can make in 20 minutes.')
            reply = first['messages'][-1]
            self.assertNotIn('proposal', reply)
            self.assertEqual(len(reply['choices']), 3)
            for card in reply['choices']:
                self.assertLessEqual(card['prep_minutes'] + card['cook_minutes'], 20)
                self.assertEqual(card['source_label'], 'Starter recipe')
                self.assertTrue(card['recipe_url'].startswith('/inspiration/'))
                self.assertIsNone(card['cook_url'])
                page = self.get(card['recipe_url'])
                self.assertEqual(page.status_code, 200)
                self.assertIn(b'Starter recipe', page.data)
                self.assertIn(b'id="cookNow"', page.data)
            again = ask('More options', first['id'])['messages'][-1]['choices']
            self.assertTrue(again)
            self.assertFalse({c['id'] for c in again} & {c['id'] for c in reply['choices']})
            for question in ('I’m not sure what to make', 'I don’t know what to cook',
                             'What can I make for breakfast?', 'What can I make tonight?'):
                self.assertEqual(len(ask(question)['messages'][-1]['choices']), 3)
            rice = ask('What can I make with rice, mushrooms and ginger?')['messages'][-1]
            self.assertEqual([row['name'] for row in rice['choices']], ['Ginger mushroom rice'])
            self.assertEqual(rice['choices'][0]['recipe_url'], '/inspiration/rice')
            for question in ('Only from my PDFs', 'What can I make from my saved recipes?'):
                restricted = ask(question)['messages'][-1]
                self.assertEqual(restricted['choices'], [])
                self.assertIn('Import PDF', [b['label'] for b in restricted['buttons']])
            off = ask('What can I make from my PDFs?', library=False)['messages'][-1]
            self.assertEqual(off['choices'], [])
            self.assertEqual(off['buttons'][0]['sheet'], 'chatSources')

    def test_general_dinner_request_reaches_model_when_saved_recipes_do_not_fit(self):
        self.register()
        self.api('/api/kitchen/recipe', {'recipe':{'name':'Slow beans', 'category':'Dinner', 'source':'pdf',
                 'ingredients':['beans'], 'instructions':['Simmer the beans.'], 'cook_minutes':45}})
        body = {'model_id':'model', 'context':{'providerOptIn':True, 'library':True}}
        path = '/api/conversations/new/messages'
        with (
            patch.object(ModelManager, 'choose', return_value='model'),
            patch.object(ModelManager, 'generate', return_value={
                'reply':'Here are three new dinner ideas.', 'actions':[]}) as provider,
        ):
            question = 'Give me three dinner ideas I can make in 20 minutes.\nWhat should I m'
            messages = self.api(path, {**body, 'message':question})['messages']
            self.assertEqual(messages[-1]['content'], 'Here are three new dinner ideas.')
            self.assertEqual(json.loads(provider.call_args.kwargs['user_prompt'])['request'], question)

            strict = self.api(path, {**body, 'message':
                'Give me three dinner ideas from my PDFs that I can make in 20 minutes.'})['messages'][-1]
            self.assertEqual(strict['choices'], [])
            self.assertEqual(strict['buttons'][0]['url'], '/library')

            fast = self.api('/api/kitchen/recipe', {'recipe':{'name':'Quick beans', 'category':'Dinner',
                'source':'pdf', 'ingredients':['beans'], 'instructions':['Warm the beans.'], 'cook_minutes':15}})
            saved = self.api(path, {**body, 'message':question})['messages'][-1]
            self.assertEqual([card['id'] for card in saved['choices']], [fast['id']])
            provider.assert_called_once()

    def test_reply_buttons_resolve_app_actions_and_require_visible_recipe_ids(self):
        self.register()
        saved = self.api('/api/kitchen/recipe', {'recipe':{'name':'Ginger rice', 'ingredients':['rice'],
                 'instructions':['Steam the rice.']}})
        result = {'reply':'Here are some options.', 'actions':[], 'buttons':[
            {'action':'external', 'value':'https://example.test/'},
            {'action':'view_recipe', 'value':'unknown'},
            {'action':'browse_recipes', 'label':'Untrusted label', 'url':'https://example.test/'},
            {'action':'browse_recipes'},
            {'action':'cook_recipe', 'value':saved['id']},
            {'action':'search_recipes', 'value':'ginger rice'},
            {'action':'follow_up', 'label':'Make it quicker', 'value':'How could I make this in 15 minutes?'},
        ]}
        path = '/api/conversations/new/messages'
        body = {'message':'Help me figure out where to start.', 'model_id':'model'}
        with (
            patch.object(ModelManager, 'choose', return_value='model'),
            patch.object(ModelManager, 'generate', return_value=result) as provider,
        ):
            answer = self.api(path, {**body, 'context':{'providerOptIn':True, 'library':True}})['messages'][-1]
            self.assertEqual(answer['buttons'], [
                {'label':'Browse recipes', 'url':'/library'},
                {'label':'Cook Ginger rice', 'url':'/library/cook/' + saved['id']},
                {'label':'Search recipes', 'search':'ginger rice'},
                {'label':'Make it quicker', 'prompt':'How could I make this in 15 minutes?'},
            ])
            self.assertIn('cook_recipe', provider.call_args.kwargs['system_instruction'])
            self.assertNotIn('proposal', answer)
            self.assertEqual(self.calendar(), {})
            private = self.api(path, body)['messages'][-1]
            self.assertNotIn('/library/cook/', json.dumps(private['buttons']))
            self.assertNotIn('Ginger rice', provider.call_args.kwargs['user_prompt'])

    def test_same_model_redirect_requires_refresh_and_explicit_transfer(self):
        self.register()
        option = {'id':'model', 'name':'My model', 'locked':False, 'is_custom':True,
                  'provider':'custom', 'recipient':'a'*64}
        context = {'expectedModel':'model'}
        body = {'message':'Ideas for tea?', 'model_id':'model', 'context':context}
        path = '/api/conversations/new/messages'
        with patch.object(ModelManager,'choose',return_value='model'), \
                patch.object(ModelManager,'get_available_models',return_value=[option]), \
                patch.object(ModelManager,'generate',return_value={'reply':'Try mint.', 'actions':[]}) as provider:
            for recipient in (None, 'b'*64):
                context['expectedRecipient'] = recipient
                self.assertEqual(self.post(path,body).status_code,400)
            provider.assert_not_called()
            context['expectedRecipient'] = option['recipient']
            first = self.api(path,body)
            last = first['messages'][-1]
            self.assertEqual(last['recipient'],option['recipient'])
            path = '/api/conversations/'+first['id']+'/messages'
            option['recipient'] = 'b'*64
            self.assertEqual(self.post(path,body).status_code,400)
            context['expectedRecipient'] = option['recipient']
            self.assertEqual(self.post(path,body).status_code,400)
            provider.assert_called_once()
            context['shareThread'] = last['id']
            latest = self.api(path,body)
            self.assertEqual(latest['messages'][-1]['recipient'],option['recipient'])
            del context['shareThread']
            self.api(path,body)
            self.assertEqual(provider.call_count,3)

    def test_old_unmarked_threads_must_opt_in_to_custom_or_included_connections(self):
        self.register()
        for kind in ('included','is_custom'):
            with self.subTest(kind=kind):
                option = {'id':'model',kind:True}
                context = {'expectedModel':'model'}
                body = {'message':'Ideas?', 'model_id':'model', 'context':context}
                with patch.object(ModelManager,'choose',return_value='model'), \
                        patch.object(ModelManager,'get_available_models',return_value=[option]), \
                        patch.object(ModelManager,'generate',return_value={'reply':'Try tea.', 'actions':[]}) as provider:
                    row = self.api('/api/conversations/new/messages',body)
                    path = '/api/conversations/'+row['id']+'/messages'
                    option['recipient'] = context['expectedRecipient'] = 'b'*64
                    self.assertEqual(self.post(path,body).status_code,400)
                    provider.assert_called_once()
                    context['shareThread'] = row['messages'][-1]['id']
                    self.api(path,body)
                    self.assertEqual(provider.call_count,2)

    def test_recipe_revisions_keep_source_and_comparison_out_of_next_request(self):
        self.register()
        dish = self.api('/api/kitchen/recipe',{'recipe':{'name':'Soup','ingredients':['Old'],
                    'notes':'Private old note','source_url':'https://example.test/source'}})
        action = {'tool':'save_recipe', 'summary':'Update soup',
                  'payload':json.dumps({'recipe_id':dish['id'],'recipe':{'name':'Soup','ingredients':['New'],
                             'notes':'Updated','source_url':'https://example.test/replacement'}})}
        body = {'message':'Revise soup','model_id':'fake'}
        with patch.object(ModelManager,'choose',return_value='fake'), \
                patch.object(ModelManager,'generate',return_value={'reply':'Here it is.', 'actions':[action]}) as provider:
            row = self.api('/api/conversations/new/messages',body)
            proposal = row['messages'][-1]['proposal']
            self.assertEqual(proposal['comparisons']['0']['before'],{'ingredients':['Old'],'notes':'Private old note'})
            self.assertNotIn('source_url',proposal['actions'][0]['payload']['recipe'])
            self.api('/api/conversations/'+row['id']+'/messages',body)
            sent = provider.call_args.kwargs['user_prompt']
            self.assertIn('Updated',sent)
            self.assertNotIn('Private old note',sent)
            self.assertNotIn('example.test',sent)

    def test_provider_cannot_request_more_paid_calls(self):
        from app.core.assistant_workspace import WireReply
        self.assertNotIn('plan_meals',json.dumps(WireReply.model_json_schema()))
        self.register()
        legacy = {'tool':'plan_meals', 'summary':'Draft meals',
                  'payload':json.dumps({'slots':[{'date':self.day,'label':'Tea'}]})}
        with patch.object(ModelManager,'choose',return_value='test'), \
                patch.object(ModelManager,'generate',return_value={'reply':'Menu','actions':[legacy]*10}) as provider:
            self.assertEqual(self.post('/api/conversations/new/messages',{'message':'Plan a week'}).status_code,400)
            provider.assert_called_once()
            self.assertEqual(self.calendar(),{})

    def test_switching_models_requires_one_explicit_conversation_transfer(self):
        self.register()
        first = self.api('/api/conversations/new/messages', {'message':'Add my private tea tomorrow', 'model_id':'builtin'})
        path = '/api/conversations/'+first['id']+'/messages'
        message = {'message':'Suggest something else', 'model_id':'other'}
        with patch.object(ModelManager,'choose', return_value='other'), \
                patch.object(ModelManager,'generate', return_value={'reply':'Try matcha.', 'actions':[]}) as provider:
            for context in ({}, {'expectedModel':'other'}, {'expectedModel':'other','shareThread':'outdated'},
                            {'expectedModel':'old','shareThread':first['messages'][-1]['id']}):
                self.assertEqual(self.post(path, {**message,'context':context}).status_code,400)
            provider.assert_not_called()
            self.api(path,{**message,'context':{'expectedModel':'other','shareThread':first['messages'][-1]['id']}})
            self.assertIn('private tea',provider.call_args.kwargs['user_prompt'])
            self.api(path,message)
            self.assertEqual(provider.call_count,2)

    def test_external_sources_start_off_and_only_selected_fields_are_shared(self):
        self.register()
        self.api('/api/kitchen/pantry', {'text': 'Secret pears'})
        self.api('/api/kitchen/recipe', {'recipe': {'name': 'Secret tart'}})
        self.api('/api/kitchen/entry', {'date':self.day, 'name':'Secret tea'})
        self.api('/api/ideas', {'ideas': 'Secret cravings', 'long_term_preferences': 'Secret notes'})
        data = {'model_id': 'fake', 'message': 'How do I use the saved details?'}
        with patch.object(ModelManager, 'choose', return_value='fake'), \
                patch.object(ModelManager, 'generate', return_value={'reply':'Try tea.', 'actions':[]}) as provider:
            # This older client used to include all source flags implicitly.
            self.api('/api/conversations/new/messages', {**data, 'context': {'pantry': True, 'calendar': True}})
            sent = provider.call_args.kwargs['user_prompt']
            self.assertNotIn('secret', sent.casefold())
            self.assertEqual(set(json.loads(sent)['context']), {'today','scope_note'})
            self.post('/settings/kitchen', form={'includes_ai_sources':'yes','ai_use_preferences':'on',
                      'long_term_preferences':'My saved tastes','use_inventory':'on'})
            self.api('/api/conversations/new/messages', data)
            sent = provider.call_args.kwargs['user_prompt']
            self.assertIn('My saved tastes', sent)
            self.assertNotIn('secret', sent.casefold())
            self.api('/api/conversations/new/messages', {**data, 'context':{
                     'providerOptIn': True, 'preferences': False, 'calendar': True}})
            sent = provider.call_args.kwargs['user_prompt']
            self.assertIn('Secret tea', sent)
            self.assertNotIn('My saved tastes', sent)
            self.assertNotIn('Secret tart', sent)

    def test_voice_tone_style_and_explicit_memory_require_review(self):
        self.register()
        out = self.post('/settings/assistant/style', form={'assistant_tone':'coach',
                        'assistant_instructions':'Include one swap.'})
        self.assertEqual(out.status_code,302)
        with patch.object(ModelManager, 'choose', return_value='fake'), \
                patch.object(ModelManager, 'generate', return_value={'reply':'Try tea.', 'actions':[]}) as provider:
            row = self.api('/api/conversations/new/messages', {'message':'Remember that I prefer oat milk'})
            provider.assert_not_called()
            self.assertNotIn('oat milk', self.get('/settings?tab=data').get_data(as_text=True))
            proposal = row['messages'][-1]['proposal']
            self.assertEqual(proposal['actions'][0]['payload'],{'fact':'I prefer oat milk'})
            self.api('/api/conversations/'+row['id']+'/proposals/'+proposal['id'],{'decision':'apply'})
            self.assertIn('I prefer oat milk', self.get('/settings?tab=data').get_data(as_text=True))
            self.api('/api/conversations/new/messages',{'message':'Any ideas?', 'context':{'live':True}})
            sent = provider.call_args.kwargs
            self.assertIn('cooking cue',sent['system_instruction'])
            self.assertIn('spoken exchange',sent['system_instruction'])
            self.assertIn('Include one swap.',sent['user_prompt'])
            self.assertNotIn('oat milk',sent['user_prompt'])
            self.api('/api/workspace/undo', {'proposal_id':proposal['id']})
            self.assertNotIn('oat milk',self.get('/settings?tab=data').get_data(as_text=True))

    def test_recipe_editor_excludes_unselected_preferences_and_unrelated_metadata(self):
        self.register()
        self.api('/api/ideas',{'long_term_preferences':'Private preferences'})
        request = {'model_id': 'fake', 'recipient':'a'*64, 'prompt':'Adapt this', 'recipe':{
            'name':'Tea', 'original_text':'Private cookbook', 'image_url':'Private image',
            'ingredients':['Mint'],'source_url':'Private URL'}}
        with patch.object(ModelManager, 'choose', return_value='fake'), \
                patch.object(ModelManager, 'get_available_models',return_value=[{'id':'fake','locked':False,'recipient':'a'*64}]), \
                patch.object(ModelManager, 'generate', return_value={'id':'draft','name':'Tisane'}) as provider:
            self.api('/api/library/draft',request)
            self.assertNotIn('Private',provider.call_args.kwargs['user_prompt'])
            self.assertIn('Mint',provider.call_args.kwargs['user_prompt'])

    def test_yield_survives_saving_other_preferences(self):
        self.register()
        self.api('/api/kitchen/recipe', {'recipe':{'name':'Cardamom waffle', 'servings':5, 'ingredients':['5 eggs']}})
        settings = {'includes_ai_sources':'yes','default_servings':'3', 'long_term_preferences':'I like waffles'}
        self.post('/settings/kitchen', form=settings)
        def ask():
            row = self.api('/api/conversations/new/messages', {'model_id':'builtin', 'message':'Make cardamom waffle'})
            return row['messages'][-1]['proposal']['actions'][0]['payload']['meal_data']['servings']
        self.assertEqual(ask(),5)
        self.post('/settings/kitchen', form={**settings, 'scale_suggestions':'on'})
        self.assertEqual(ask(),3)

    def test_price_preview_uses_actual_request_fields_and_count_without_generation(self):
        self.register()
        self.api('/api/kitchen/pantry',{'text':'Kiwifruit'})
        self.api('/api/kitchen/recipe',{'starter':'rice'})
        params={'start':self.day,'model_id':'fake','model':'fake','duration':2,
                'mix':50,'labels':'Drink, Drink','ideas':'Black tea','use_inventory':False,
                'use_cookbook':False,'use_history':False,'use_ideas':False}
        def generate(**kwargs):
            request=json.loads(kwargs['user_prompt'])
            return {'summary_message':'Four drinks', 'meals':[
                {'date':item['date'],'meal_type':item['meal_type'],'recipe':{'name':'Tea'}}
                for item in request['requests']]}
        options=[{'id':'fake','locked':False,'cost_in':1,'cost_out':4}]
        with patch.object(ModelManager,'choose',return_value='fake'), \
                patch.object(ModelManager,'get_available_models',return_value=options), \
                patch.object(ModelManager,'generate',side_effect=generate) as provider:
            self.assertEqual(self.api('/api/estimate',{**params,'mix':'0'})['cost'],0)
            quote=self.api('/api/estimate',params)
            self.assertEqual(quote['output_tokens'],4*500)
            provider.assert_not_called()
            self.assertEqual(self.get('/api/conversations').get_json(),[])
            self.api('/api/kitchen/plan',params)
            provider.assert_called_once()
            prompt=provider.call_args.kwargs['user_prompt']
        self.assertEqual(quote['input_tokens'],len(prompt)//4+400)
        self.assertEqual(quote['cost'],(quote['input_tokens']+8000)/1_000_000)
        kitchen=json.loads(prompt)['kitchen']
        for field in ('pantry','recipes','recent_meals','ideas'):
            self.assertNotIn(field,kitchen)
        self.assertNotIn('Kiwifruit',prompt)
        self.assertEqual(self.calendar(),{})

    def test_external_chat_uses_limited_sources_and_retains_message(self):
        self.register()
        self.api('/api/kitchen/pantry',{'text':'Kiwifruit'})
        self.api('/api/kitchen/recipe',{'recipe':{'name':'Fruit bowl','ingredients':['Apple'],
                 'original_text':'Full unrelated original','instructions':['Cut up the apple.']}})
        question='Please help with my fruit bowl'
        with patch.object(ModelManager,'choose',return_value='fake'), \
                patch.object(ModelManager,'generate',return_value={'reply':'Try pears.','actions':[]}) as provider:
            self.api('/api/conversations/new/messages',
                     {'message':question,'model_id':'fake','context':{'providerOptIn':True,
                         'library':True,'pantry':False,'calendar':False}})
            sent=provider.call_args.kwargs['user_prompt']
        prompt=json.loads(sent)
        self.assertEqual(prompt['request'],question)
        self.assertIn('Cut up the apple.',sent)
        self.assertNotIn('Kiwifruit',sent)
        self.assertNotIn('Full unrelated original',sent)
        self.assertNotIn('calendar',prompt['context'])
