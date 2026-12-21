"""Regression coverage for the flexible plan, guests, backups and shared kitchens."""
import json
import os
import re
from datetime import datetime, timezone
from unittest.mock import patch
import uuid

from app.core import backups, storage, trial
from app.core.calendar_manager import CalendarManager
from app.core.households import Households
from app.web.kitchen import digest, today

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class FlexibleKitchenTests(KitchenTestCase):
    def test_unlimited_duplicates_time_order_edit_undo_and_stale_rejection(self):
        self.guest()
        for index in range(16):
            self.add(label='Drinks', time=f'{15-index:02d}:30')
        calendar = self.calendar()
        day = calendar[self.day]
        self.assertEqual(len(day), 16)
        self.assertTrue(all(CalendarManager.is_entry(key) for key in day))
        key, first = CalendarManager.ordered(day)[0]
        self.assertEqual(first['time'], '00:30')
        move = {'date': self.day, 'key': key, 'version': digest(first), 'op': 'down'}
        reply = self.api('/api/kitchen/entry', move)
        self.assertEqual(CalendarManager.ordered(self.calendar()[self.day])[1][0], key)
        self.assertEqual(self.post('/api/kitchen/entry', move).status_code, 400)
        self.api('/api/kitchen/undo', {'token': reply['undo']})
        self.assertEqual(self.calendar(), calendar)
        renamed = self.api('/api/kitchen/entry', {**move, 'op': 'edit', 'name': 'Sparkling water',
                                                 'time': '23:59', 'label': 'After the show 🍋'})
        self.assertEqual(renamed['key'], key)
        self.assertEqual(CalendarManager.ordered(self.calendar()[self.day])[-1][1]['name'], 'Sparkling water')
        self.add('Toast')
        self.assertEqual(self.post('/api/kitchen/undo', {'token': renamed['undo']}).status_code, 400)
        self.assertEqual(len(self.calendar()[self.day]), 17)

    def test_invalid_inputs_do_not_partially_save_or_echo_content(self):
        self.guest()
        self.add()
        before = self.calendar()
        for fields in [{'name': '  '}, {'time': '25:00'}, {'label': ['a']}, {'date': '2027-02-30'},
                       {'repeat': 380}, {'interval': -1}, {'date': '9999-12-31', 'repeat': 2},
                       {'recipe': {'name': 'Tea', 'servings': -1}}]:
            with self.subTest(fields=fields):
                response = self.post('/api/kitchen/entry', {'date': self.day, 'name': 'Tea', **fields})
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.post('/api/kitchen/entry', [1, 2]).status_code, 400)
        self.assertEqual(self.calendar(), before)

    def test_backup_round_trip_duplicate_drinks_templates_and_no_shortcuts(self):
        self.register()
        for i in range(16):
            self.add('Hibiscus tea', time='12:01', label=f'Afternoon drinks {i % 2}')
        self.post('/calendar/planning', form={'action': 'slots', 'slots': ''})
        self.post('/calendar/settings', form={'duration_days': 42})
        self.post('/calendar/planning', form={'action': 'save_template', 'start': self.day, 'name': 'Slow days'})
        self.api('/api/kitchen/shop', {'items': ['Tea', 'Whole milk']})
        original = self.export()
        checked = backups.validate(original)
        self.assertEqual(checked['schedule_config.json']['duration_days'], 42)
        self.assertEqual(len(checked['plan_templates.json'][0]['days'][0]), 16)
        self.assertEqual(checked['schedule_config.json']['meal_slots'], [])
        self.add('Newer meal')
        old_basis = self.preview(original)
        pending = self.add('Another drink')
        stale = self.post('/settings/backups', form={'action': 'restore', 'basis': old_basis})
        self.assertEqual(stale.status_code, 400)
        self.assertEqual(len(self.calendar()[self.day]), 18)
        basis = self.preview(original)
        self.assertEqual(self.post('/settings/backups', form={'action': 'restore', 'basis': basis}).status_code, 302)
        self.assertEqual(backups.validate(self.export()), checked)
        self.assertEqual(self.post('/api/kitchen/undo', {'token': pending['undo']}).status_code, 400)
        self.get('/calendar')
        rows = self.get('/settings/backups').data
        self.assertIn(b'Before restoring', rows)
        identity = re.search(rb'/settings/backups/([a-f0-9]+)/download', rows)[1].decode()
        prior = self.get(f'/settings/backups/{identity}/download').get_json()
        self.assertEqual(len(backups.validate(prior)['calendar.json'][self.day]), 18)

    def test_restore_legacy_entries_and_long_shortcuts(self):
        self.register()
        payload = {'format': 'arby-kitchen-v1', 'data': {
            'calendar.json': {self.day: {'lunch': 'Cheese toast', 'after school': {'name': 'Juice'}}},
            'schedule_config.json': {'meal_slots': [f'snack for the long walk home after class {i}' for i in range(15)]},
            'preferences.json': {'private': 'local-only'},
        }}
        basis = self.preview(payload)
        self.post('/settings/backups', form={'action': 'restore', 'basis': basis})
        result = self.export()['data']
        self.assertEqual(result['calendar.json'][self.day]['lunch']['name'], 'Cheese toast')
        self.assertEqual(result['schedule_config.json'], payload['data']['schedule_config.json'])
        self.assertNotIn('private', result['preferences.json'])
        for broken in [{'calendar.json': {self.day: {'lunch': {'name': 'Tea', 'time': '12.30'}}}},
                       {'plan_templates.json': [{'id': '1', 'name': '', 'days': ['tea']}]},
                       {'schedule_config.json': {'meal_slots': [['nested']]}},
                       {'schedule_config.json': {'meal_slots': [CalendarManager.entry_id()]}},
                       {'schedule_config.json': {'duration_days': 0}}]:
            with self.subTest(broken=broken):
                with self.assertRaises(ValueError):
                    backups.validate({**payload, 'data': broken})
        self.assertEqual(self.get('/calendar?date=' + self.day).status_code, 200)

    def test_guest_separation_signup_transfer_and_permanent_delete(self):
        trial_id = self.guest()
        self.add('My test lemonade', label='Night cap')
        other = self.app.test_client()
        self.get('/login', other)
        other_id = self.guest(other)
        self.assertNotEqual(trial_id, other_id)
        self.assertFalse(self.calendar(other))
        self.assertEqual(self.get('/settings/backups').location, '/register')
        self.assertEqual(self.post('/settings/models', {'test': True}).status_code, 403)
        self.post('/logout', form={}, client=other)
        self.assertFalse(trial.active(other_id))
        account = self.register()
        self.assertFalse(trial.active(trial_id))
        self.assertIn('My test lemonade', json.dumps(self.calendar()))
        self.assertFalse((self.state / 'users' / trial_id).exists())
        self.post('/logout', form={})
        self.assertEqual(self.get('/').location, '/login')
        self.get('/login')
        self.post('/login', form={'email': self.email, 'password': self.password})
        self.assertEqual(len(self.calendar()[self.day]), 1)
        self.post('/settings/account/delete', form={'current_password': 'wrong', 'confirmation': 'DELETE'})
        self.assertIn(self.day, self.calendar())
        self.post('/settings/account/delete', form={'current_password': self.password, 'confirmation': 'DELETE'})
        self.assertIsNone(self.server.user_manager.get_user(account))
        self.assertIsNone(storage.read_json(self.state / 'users' / account / 'calendar.json', None))
        self.assertEqual(self.get('/').location, '/login')

    def test_losing_access_or_view_only_cannot_change_shared_calendar(self):
        owner = self.register()
        self.add('Owner breakfast')
        visitor = self.app.test_client()
        self.get('/login', visitor)
        viewer = self.register(visitor, f'{uuid.uuid4().hex}@example.test')
        homes = Households(self.home)
        token = homes.invite(owner, viewer, 'viewer', 'Weekends')
        self.assertEqual(self.post('/household', form={'action': 'accept', 'token': token}, client=visitor).status_code, 302)
        self.assertEqual(self.calendar(visitor), self.calendar())
        self.assertEqual(self.get('/settings/backups', visitor).status_code, 403)
        for url in ['/api/kitchen/entry', '/api/kitchen/undo', '/api/kitchen/pantry',
                    '/api/kitchen/shop', '/calendar/planning', '/settings/backups']:
            self.assertEqual(self.post(url, {'name': 'No change', 'date': self.day}, client=visitor).status_code, 403)
        self.assertEqual(len(self.calendar()[self.day]), 1)
        homes.remove(owner, viewer)
        self.assertFalse(self.calendar(visitor))
        self.assertEqual(self.post('/household', form={'action': 'accept', 'token': token}, client=visitor).status_code, 400)
        self.assertEqual(len(self.calendar()[self.day]), 1)

    def test_history_delete_keeps_plan_and_requires_current_revision(self):
        self.guest()
        reply = self.api('/api/kitchen/entry', {'op': 'log', 'recipe': {'name': 'Short espresso'}})
        original = self.calendar()
        history = self.export()['data']['history.json']
        self.assertTrue(original[reply['date']][reply['key']]['completed'])
        self.assertEqual(self.post('/history/delete/0', form={'version': 'old'}).status_code, 400)
        self.assertEqual(self.post('/history/delete/0', form={'version': digest(history[0])}).status_code, 302)
        self.assertEqual(self.calendar(), original)
        self.assertFalse(self.export()['data']['history.json'])
        self.assertEqual(self.post('/api/kitchen/undo', {'token': reply['undo']}).status_code, 400)

    def test_csrf_protection_cache_headers_and_privileged_session_timeout(self):
        bad = self.client.post('/try', json={}, base_url=self.origin)
        self.assertEqual(bad.status_code, 400)
        with self.client.session_transaction() as session:
            invalidated = session['csrf_token']
        self.register()
        bad = self.client.post('/api/kitchen/entry', json={'date': self.day, 'name': 'Tea'},
                               base_url=self.origin, headers={'X-CSRF-Token': invalidated})
        self.assertEqual(bad.status_code, 400)
        response = self.get('/settings')
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
        self.assertIn('noindex', response.headers['X-Robots-Tag'])
        self.assertEqual(self.get('/admin').location, '/admin/login')
        self.post('/admin/login', form={'password': os.environ['ADMIN_PASSWORD']})
        self.assertEqual(self.get('/admin').status_code, 200)
        with self.client.session_transaction() as session:
            session['admin_until'] = 1
        self.assertEqual(self.get('/admin').location, '/admin/login')
        self.assertEqual(self.get('/settings').status_code, 200)

    def test_today_follows_browser_offset_around_midnight(self):
        with patch('app.web.kitchen.datetime') as clock:
            clock.now.return_value = datetime(2027, 1, 1, 2, 15, tzinfo=timezone.utc)
            for offset, expected in [('480', '2026-12-31'), ('-840', '2027-01-01')]:
                with self.app.test_request_context('/', headers={'Cookie': 'rb-offset=' + offset}):
                    self.assertEqual(today().isoformat(), expected)


    def test_shift_overlapping_dates_reject_changed_selection_and_undo_once(self):
        self.guest()
        self.add('Black tea', repeat=7, interval=1, time='07:20')
        self.add('Snack', day='2027-03-22', time='08:00')
        entries = self.get('/api/kitchen/entries?start=2027-03-21&end=2027-03-27').get_json()['entries']
        self.assertEqual(len(entries), 8)
        selected = [row for row in entries if row['name'] == 'Black tea']
        payload = {'entries': selected, 'op': 'move', 'target': '2027-03-22'}
        before = self.calendar()
        malformed = {**payload, 'entries': [*selected[:-1], {**selected[-1], 'version': 'stale'}]}
        self.assertEqual(self.post('/api/kitchen/batch', malformed).status_code, 400)
        self.assertEqual(self.calendar(), before)
        shift = self.api('/api/kitchen/batch', payload)
        self.assertEqual(shift['count'], 7)
        updated = self.calendar()
        self.assertEqual(sum(len(day) for day in updated.values()), 8)
        self.assertNotIn('2027-03-21', updated)
        self.assertEqual(len(updated['2027-03-22']), 2)
        self.assertEqual(len(updated['2027-03-28']), 1)
        self.assertEqual(self.post('/api/kitchen/batch', payload).status_code, 400)
        self.api('/api/kitchen/undo', {'token': shift['undo']})
        self.assertEqual(self.calendar(), before)
        self.api('/api/kitchen/batch', {'op': 'edit', 'time': '12:34', 'entries': selected})
        self.assertEqual(sum(meal['time'] == '12:34' for day in self.calendar().values()
                             for meal in day.values()), 7)

    def test_quick_add_understands_explicit_time_and_keeps_an_ordinary_title(self):
        self.guest()
        for name, expected, at in [('2:30 pm Tea', 'Tea', '14:30'), ('Cookies at noon', 'Cookies', '12:00'),
                                   ('7 am — Juice', 'Juice', '07:00'), ('Midnight oats', 'Midnight oats', None),
                                   ('Chicken for 2', 'Chicken for 2', None), ('Quiche 22:30', 'Quiche', '22:30')]:
            key = self.add(name, quick=True)['key']
            meal = self.calendar()[self.day][key]
            self.assertEqual((meal['name'], meal.get('time')), (expected, at))
        saved = self.add('Dessert at midnight', time='13:20', quick=True)
        self.assertEqual(self.calendar()[self.day][saved['key']]['name'], 'Dessert at midnight')


    def test_photos_do_not_accumulate_after_validation_or_conflict(self):
        import io
        from PIL import Image
        identity = self.register()
        photos = self.state / 'users' / identity / 'recipe_images'

        def file():
            source = io.BytesIO()
            Image.new('RGB', (64, 48), '#e7edda').save(source, format='PNG')
            source.seek(0)
            return source, 'user.png'

        data = {'name': '', 'image_file': file()}
        self.assertEqual(self.post('/library/add', form=data).status_code, 400)
        self.assertEqual(list(photos.glob('*')), [])
        self.assertEqual(self.post('/library/add', form={'name': 'Juice', 'image_file': file()}).status_code, 302)
        recipe = self.export()['data']['cookbook.json'][0]
        with self.get(recipe['image_url']) as image:
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.mimetype, 'image/jpeg')
            self.assertTrue(image.get_data().startswith(b'\xff\xd8'))
        original = list(photos.glob('*.jpg'))
        self.assertEqual(len(original), 1)
        response = self.post('/library/edit/' + recipe['id'], form={'name': 'Cake', 'revision': '0', 'image_file': file()})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(list(photos.glob('*.jpg')), original)

    def test_folder_sync_only_sends_to_selected_google_model_and_keeps_user_title(self):
        from unittest.mock import Mock
        from app.core.cookbook_manager import CookbookManager
        identity = self.register()
        folder = self.state / 'users' / identity / 'recipes'
        folder.mkdir(exist_ok=True)
        book = CookbookManager(str(folder.parent), {'cookbook_dir': str(folder)})
        manager = Mock()
        manager.get_available_models.return_value = [{'provider': 'google', 'id': 'chosen', 'locked': False}]
        manager.generate_pdf.return_value = {'name': 'Quick 5 minute breakfast', 'category': 'Bento', 'id': 'draft'}
        (folder / 'test.pdf').write_bytes(b'%PDF-1.7 dummy')
        with self.assertRaises(ValueError):
            book.sync_library(model_id='other', model_manager=manager)
        manager.generate_pdf.assert_not_called()
        self.assertEqual(book.sync_library(model_id='chosen', model_manager=manager), ['Quick 5 minute breakfast'])
        self.assertEqual(book.sync_library(model_id='chosen', model_manager=manager), [])
        self.assertEqual(manager.generate_pdf.call_count, 1)
        self.assertEqual(manager.generate_pdf.call_args.args[0], 'chosen')
        recipe = self.export()['data']['cookbook.json'][0]
        self.assertEqual((recipe['category'], recipe['filename']), ('Bento', 'test.pdf'))


    def test_background_assets_cannot_replace_a_rotated_session(self):
        for path in ['/service-worker.js', '/manifest.json', '/health', '/static/rb-mark.svg']:
            with self.subTest(path=path):
                resource = self.get(path)
                self.assertEqual(resource.status_code, 200)
                self.assertNotIn('Set-Cookie', resource.headers)
                resource.close()

    def test_chat_first_request_is_atomic_and_has_no_empty_thread_on_failure(self):
        self.guest()
        url = '/api/conversations/new/messages'
        self.assertEqual(self.post(url, {'message': ' '}).status_code, 400)
        self.assertFalse(self.get('/api/conversations').get_json())
        first = self.api(url, {'message': 'Make a drink', 'model_id': 'builtin'})
        second = self.api(url, {'message': 'Plan three dinners', 'model_id': 'builtin'})
        self.assertEqual(len(first['messages']), 2)
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(len(self.get('/api/conversations').get_json()), 2)
