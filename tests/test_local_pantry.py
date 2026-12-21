"""Older forms and cooking shortcuts must not spend provider credits."""
from unittest.mock import patch

from app.core.inventory_manager import InventoryManager
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class LocalPantryTests(KitchenTestCase):
    remove_path = '/api/pantry/remove_by_recipe_item'

    def setUp(self):
        super().setUp()
        self.register()
        for owner, method in ((InventoryManager, 'parse_and_add'),
                              (InventoryManager, 'remove_by_recipe_item'),
                              (ModelManager, 'generate')):
            provider = self.enterContext(patch.object(owner, method, side_effect=AssertionError('Unexpected AI call')))
            self.addCleanup(provider.assert_not_called)

    def items(self):
        return self.export()['data']['inventory.json'] or []

    def test_form_uses_local_parser_with_optional_quantities(self):
        response = self.post('/pantry/add', form={'ingredients':'Two eggs, olive oil and ½ lb peaches'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/pantry')
        eggs, oil, peaches = self.items()
        self.assertEqual((eggs['item'], eggs['quantity']), ('Eggs', 2))
        self.assertTrue(oil['unmeasured'])
        self.assertEqual((peaches['item'], peaches['quantity'], peaches['unit']), ('Peaches', .5, 'lb'))

    def test_bad_lists_never_add_partial_items(self):
        for text in ('', 'eggs, ' + 'x' * 201, 'milk, ' * 201):
            self.assertEqual(self.post('/pantry/add', form={'ingredients': text}).status_code, 302)
        self.assertEqual(self.items(), [])
        save = InventoryManager.add_item

        def fail_second(manager, item):
            return False if item['item'] == 'milk' else save(manager, item)

        with patch.object(InventoryManager, 'add_item', fail_second):
            self.assertEqual(self.post('/pantry/add', form={'ingredients':'eggs, milk'}).status_code, 400)
        self.assertEqual(self.items(), [])

    def test_cooking_removal_is_exact_local_and_reversible(self):
        self.api('/api/kitchen/pantry', {'text':'Brown rice, rice, pepper'})
        before = self.items()
        result = self.api(self.remove_path, {'ingredient':'2 cups BROWN    rice'})
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(self.items(), before[1:])
        self.api('/api/kitchen/undo', {'token':result['undo']})
        self.assertEqual(self.items(), before)

    def test_ambiguous_or_partial_name_leaves_pantry_unchanged(self):
        self.api('/api/kitchen/pantry', {'text':'Brown rice, milk, milk'})
        before = self.items()
        for name in ('rice', '1 cup milk', 'garlic'):
            self.assertEqual(self.api(self.remove_path, {'ingredient':name})['status'], 'not_found')
        for name in ('', None, 2):
            self.assertEqual(self.post(self.remove_path, {'ingredient':name}).status_code, 400)
        self.assertEqual(self.items(), before)
