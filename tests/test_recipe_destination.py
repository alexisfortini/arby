"""Bind recipe drafts and imports to the destination reviewed by the cook."""
from io import BytesIO
from unittest.mock import patch

from bs4 import BeautifulSoup
from PIL import Image

from app.core.model_manager import ModelManager, recipient_id

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class RecipeDestinations(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.register()
        self.option = {'id': 'recipe-model', 'name': 'Test model', 'provider': 'xai',
                       'locked': False, 'health': {'status': 'ok'}, 'recipient': recipient_id('xai', 'recipe-model')}
        result = {'id': 'draft', 'name': 'Mint tea'}
        self.enterContext(patch.object(ModelManager, 'get_available_models', return_value=[self.option]))
        self.generate = self.enterContext(patch.object(ModelManager, 'generate', return_value=result))
        self.image = self.enterContext(patch.object(ModelManager, 'generate_image', return_value=result))

    def choice(self, path):
        page = self.get(path)
        self.assertEqual(page.status_code, 200)
        doc = BeautifulSoup(page.data, 'html.parser')
        option = doc.find('option', attrs={'data-recipient': True, 'value': self.option['id']})
        self.assertIsNotNone(option)
        return option

    def test_draft_checks_destination_before_sending(self):
        option = self.choice('/library/add')
        self.assertIn('xAI', option.text)
        request = {'model_id': option['value'], 'prompt': 'Less sugar', 'recipe': {'name': 'Tea'}}
        for invalid in ({}, {'recipient': 'wrong'}, {'recipient': option['data-recipient'], 'model_id': 'auto'}):
            self.assertEqual(self.post('/api/library/draft', {**request, **invalid}).status_code, 400)
        request['recipient'] = option['data-recipient']
        self.option.update(provider='google', recipient=recipient_id('google', self.option['id']))
        self.assertEqual(self.post('/api/library/draft', request).status_code, 400)
        self.generate.assert_not_called()
        request['recipient'] = self.choice('/library/add')['data-recipient']
        self.assertEqual(self.api('/api/library/draft', request)['name'], 'Mint tea')
        self.generate.assert_called_once()

    def test_import_binds_text_and_photos_to_custom_endpoint(self):
        url = 'https://model.example.test/first'
        self.option.update(provider='custom', base_url=url, recipient=recipient_id('custom', self.option['id'], url))
        path = '/library/import-review'
        option = self.choice(path)
        self.assertIn('model.example.test', option.text)
        self.assertNotIn('/first', str(option))
        body = {'model_id': option['value'], 'kind': 'text', 'text': 'Mint tea'}
        self.assertEqual(self.post(path, form=body).status_code, 400)
        body['recipient'] = option['data-recipient']
        url = 'https://model.example.test/second'
        self.option.update(base_url=url, recipient=recipient_id('custom', self.option['id'], url))
        self.assertEqual(self.post(path, form=body).status_code, 400)
        stale_photo = self.post(path, form={**body, 'kind': 'photo'})
        self.assertEqual(stale_photo.status_code, 400)
        self.assertIn('connection changed', stale_photo.get_data(as_text=True))
        self.generate.assert_not_called()
        self.image.assert_not_called()
        body['recipient'] = self.choice(path)['data-recipient']
        self.assertEqual(self.post(path, form=body).status_code, 200)
        self.generate.assert_called_once()
        photo = BytesIO()
        Image.new('RGB', (4, 4)).save(photo, format='PNG')
        photo.seek(0)
        self.assertEqual(self.post(path, form={**body, 'kind':'photo', 'photo':(photo, 'tea.png')}).status_code, 200)
        self.image.assert_called_once()

    def test_local_text_stays_local_and_locked_destination_fails_closed(self):
        path = '/library/import-review'
        text = 'Mint tea\nIngredients\n1 cup hot water\n5 mint leaves\nSteps\nSteep the leaves.'
        self.assertEqual(self.post(path, form={'kind': 'text', 'text': text}).status_code, 200)
        self.option['locked'] = True
        self.assertEqual(self.post(path, form={'kind': 'text', 'text': text,
            'model_id': self.option['id'], 'recipient': self.option['recipient']}).status_code, 400)
        self.generate.assert_not_called()
        self.image.assert_not_called()

    def test_included_model_change_requires_a_fresh_selection(self):
        self.option.update(id='arby-included', included=True, provider='google', name='Included · Google',
                           recipient=recipient_id('google', 'model-one', 'included'))
        option = self.choice('/library/add')
        request = {'model_id': option['value'], 'recipient': option['data-recipient'], 'prompt': 'Make tea'}
        self.option['recipient'] = recipient_id('google', 'model-two', 'included')
        self.assertEqual(self.post('/api/library/draft', request).status_code, 400)
        self.generate.assert_not_called()
