"""Cookbooks and recipe threads use isolated drafts and one undoable append."""
import json
import unittest
import uuid

from app.core.capture import quick_reply, read_recipe
from app.core.cookbook_import import read_cookbook
from app.core.households import Households

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase

TEA = 'Mint tea\nServes 1\nIngredients\n1 cup water\n8 mint leaves\nSteps\nSteep.'
PIE = 'Plum pie\nMakes 6 servings\nIngredients\n2 plums\n1 pie crust\nSteps\nBake.'
REVIEW = '/api/recipes/import-review'
SAVE = '/api/recipes/import-save'


class CookbookIntakeTests(unittest.TestCase):
    def test_conversation_and_ordinal_markdown_titles(self):
        chat = ('Two ideas from a friend\n[11:10 AM] Ana: '+TEA+
                '\n\n### 2. Plum pie\n**Makes 6 servings**\n**Ingredients:**\n2 plums\n**Directions:** Bake.')
        rows = read_cookbook(chat)
        self.assertEqual([r['name'] for r in rows], ['Mint tea', 'Plum pie'])
        self.assertEqual([r['servings'] for r in rows], [1, 6])
        self.assertIn('Two ideas from a friend', rows[0]['original_text'])
        self.assertIn('**Ingredients:**', rows[1]['original_text'])
        self.assertEqual(rows[1]['instructions'], ['Bake.'])
        reply = quick_reply(chat, {'today':'2026-12-15'}, [])
        self.assertEqual([a['tool'] for a in reply['actions']], ['save_recipe','save_recipe'])
        self.assertEqual([a['payload']['recipe']['name'] for a in reply['actions']], ['Mint tea','Plum pie'])

    def test_inline_explicit_break_and_manual_single_options(self):
        chat = 'Pear ingredients: 1 pear Steps: Slice.\nPlum ingredients: 1 plum Steps: Cut.'
        self.assertEqual([r['name'] for r in read_cookbook(chat)], ['Pear','Plum'])
        combined = TEA+'\r\n---\r\n'+PIE
        self.assertEqual(len(read_cookbook(combined, mode='divider')),2)
        self.assertEqual(len(read_cookbook(combined, mode='one')),1)
        notes = 'Creamy soup\nIngredients\n2 mushrooms\nSteps\nCook.\nFor the topping\nIngredients\nCheese\nSteps\nGrate.'
        self.assertEqual(len(read_cookbook(notes)),1)
        self.assertEqual(read_recipe('Water\n2.5 servings\nIngredients\nWater\nSteps\nPour.')['servings'],2.5)
        self.assertEqual(read_cookbook('Tea: My favorite\nIngredients\nTea\nSteps\nSteep.')[0]['name'],'Tea: My favorite')
        self.assertEqual(read_cookbook('3 bean dip\nIngredients\nBeans\nSteps\nMash.')[0]['name'],'3 bean dip')

    def test_large_thread_multiple_chapters_and_sizes(self):
        rows = read_cookbook('\n'.join(f'{i}. {TEA}\nNotes:\n'+('Recipe notes. '*90) for i in range(1,81)))
        self.assertEqual(len(rows),80)
        self.assertEqual(rows[-1]['ingredients'],['1 cup water','8 mint leaves'])
        for raw in ['', '---', 3, {}, 'a'*60001, '\n---\n'.join(['A']*251)]:
            with self.subTest(raw=str(raw)[:20]), self.assertRaises(ValueError):
                read_cookbook(raw)
        with self.assertRaises(ValueError):
            read_cookbook('not json',strict_json=True)

    def test_jsonld_and_portable_exports_strip_private_attributes(self):
        one = {'@type':'Recipe','name':'Lime tea','recipeYield':['3 portions'],
               'recipeIngredient':['Tea','Lime'],'recipeInstructions':[{'@type':'HowToStep','text':'Steep.'}]}
        two = {'name':'Tart','ingredients':['1 pear'], 'instructions':['Slice.'], 'servings':1.5,
               'original_text':'An old favorite', 'id':'other-kitchen', 'revision':23, 'filename':'old.pdf',
               'source_url':'https://example.test/tart', 'tags':['Favorites'],'image_url':'/media/recipe_images/private.jpg'}
        rows = read_cookbook(json.dumps({'@graph':[{'@type':'BreadcrumbList'},one,two]}),strict_json=True)
        self.assertEqual(rows[0]['servings'],3)
        self.assertEqual(rows[0]['instructions'],['Steep.'])
        self.assertEqual(rows[1]['tags'],['Favorites'])
        self.assertEqual(rows[1]['source_url'],two['source_url'])
        self.assertEqual(rows[1]['id'],'draft')
        self.assertFalse(rows[1].keys() & {'revision','filename','image_url'})
        self.assertEqual(rows[1]['original_text'],'An old favorite')
        self.assertEqual(read_cookbook(json.dumps({'recipes':[one,two]})),rows)


class CookbookImportTests(KitchenTestCase):
    def test_review_select_edit_collision_retry_and_undo(self):
        self.register()
        result = self.api(REVIEW, {'text':TEA+'\n'+PIE+'\n'+PIE})
        self.assertFalse(self.export()['data']['cookbook.json'])
        self.assertEqual([r['conflict'] for r in result['rows']],['','','Repeated name'])
        tea, pie = [row['recipe'] for row in result['rows'][:2]]
        pie.update(name='Plum tart',servings=4.5,filename='other.pdf',image_url='/media/recipe_images/private.jpg')
        batch = {'batch':result['batch'],'recipes':[tea,pie]}
        reply = self.api(SAVE, batch)
        self.assertEqual(reply['count'],2)
        self.assertEqual(self.post(SAVE, batch).status_code,400)
        saved = self.export()['data']['cookbook.json']
        self.assertEqual([x['name'] for x in saved],['Mint tea','Plum tart'])
        self.assertEqual(saved[1]['servings'],4.5)
        self.assertFalse(saved[1].get('filename'))
        self.assertFalse(saved[1].get('image_url'))
        self.assertEqual(saved[1]['original_text'],PIE)
        conflict = self.api(REVIEW, {'text':TEA})['rows'][0]
        self.assertEqual(conflict['conflict'],'Already in Recipes')
        self.api('/api/kitchen/undo',{'token':reply['undo']})
        self.assertFalse(self.export()['data']['cookbook.json'])

    def test_one_invalid_draft_prevents_the_entire_batch(self):
        self.register()
        batch = self.api(REVIEW, {'text':TEA})['batch']
        for invalid in [{'name':'  '},{'name':'Plum','servings':0},{'name':'Plum','instructions':{}},
                        {'name':'Tea','source_url':'file:///notes'},None]:
            result = self.post(SAVE, {'batch':batch, 'recipes':[{'name':'Valid'},invalid]})
            self.assertEqual(result.status_code,400)
            self.assertFalse(self.export()['data']['cookbook.json'])
        for body in [[],{'text':[]},{'mode':'anything','text':TEA}]:
            self.assertEqual(self.post(REVIEW,body).status_code,400)

    def test_export_round_trip_and_late_name_conflicts(self):
        self.register()
        result = self.api(REVIEW, {'text':TEA+'\n'+PIE})
        rows = [r['recipe'] for r in result['rows']]
        rows[1]['notes']='Secret family note'
        self.api(SAVE, {'batch':result['batch'], 'recipes':rows})
        another = {'batch':uuid.uuid4().hex, 'recipes':rows}
        reply = self.api(SAVE, another)
        self.assertEqual(reply['status'],'review')
        self.assertEqual(reply['conflicts'],['Mint tea','Plum pie'])
        original = self.export()['data']['cookbook.json']
        self.assertEqual(len(original),2)
        target = '/library/cookbook/export'
        partial = self.post(target, form={'ids':original[1]['id']})
        self.assertEqual(partial.status_code,200)
        self.assertIn('attachment',partial.headers['Content-Disposition'])
        portable = partial.get_json()['recipes']
        self.assertEqual(len(portable),1)
        self.assertEqual(portable[0]['name'],'Plum pie')
        self.assertFalse(portable[0].keys() & {'id','image_url','filename','revision','notes','original_text'})
        full = self.post(target, form={'ids':','.join(r['id'] for r in original),'notes':'on','original_text':'on'})
        review = self.api(REVIEW, {'text':full.get_data(as_text=True), 'json':True})
        self.assertEqual(review['rows'][1]['recipe']['notes'],'Secret family note')
        self.assertEqual(review['rows'][0]['recipe']['original_text'],TEA)
        saved = self.api(SAVE, {**another, 'copies':reply['conflicts']})
        self.assertEqual(saved['count'],2)
        self.assertEqual(len(self.export()['data']['cookbook.json']),4)

    def test_shared_viewer_cannot_import(self):
        owner = self.register()
        visitor = self.app.test_client()
        self.get('/login', visitor)
        viewer = self.register(visitor, f'{uuid.uuid4().hex}@example.test')
        token = Households(self.home).invite(owner,viewer,'viewer','Shared')
        self.post('/household',form={'action':'accept','token':token},client=visitor)
        self.assertEqual(self.post(REVIEW,{'text':TEA},client=visitor).status_code,403)
        self.assertEqual(self.post(SAVE,{'batch':uuid.uuid4().hex,'recipes':[{'name':'Toast'}]},client=visitor).status_code,403)
        self.assertEqual(self.post('/library/cookbook/export',form={'ids':'x'},client=visitor).status_code,403)
        self.assertFalse(self.export()['data']['cookbook.json'])
