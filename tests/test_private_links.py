"""No real mail, accounts, passwords or provider requests."""
import os
import re
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

from app.core import trial
from app.core.households import Households

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class PrivateLinkTests(KitchenTestCase):
    def test_recovery_during_guest_visit_replaces_password_once_and_revokes_sessions(self):
        owner = self.register()
        visitor = self.app.test_client()
        self.get('/login', visitor)
        guest = self.guest(visitor)
        self.api('/api/kitchen/pantry', {'text': 'Olives'}, client=visitor)
        with patch.dict(os.environ, {'EMAIL_SENDER': 'sender@example.test', 'EMAIL_PASSWORD': 'test-only'}), \
                patch('app.web.recovery.open_mail_connection') as connection:
            response = self.post('/forgot-password', form={'email': self.email}, client=visitor)
            self.assertEqual(response.status_code, 302)
            sender = connection.return_value.__enter__.return_value.send_message
            sender.assert_called_once()
            msg = sender.call_args.args[0]
            self.assertEqual(str(msg['To']), self.email)
            url = urlsplit(re.search(r'https://\S+', msg.get_content())[0])
            self.assertEqual(url.path, '/reset-password')
            self.assertEqual(url.query, '')
            self.assertTrue(url.fragment.startswith('token=' + owner + '.'))
            token = url.fragment.split('=', 1)[1]
        self.assertIn(b'Set a new password', self.get('/reset-password', visitor).data)
        updated = 'new-example-only-password'
        form = {'password': updated, 'confirm_password': updated, 'token': token}
        response = self.post('/reset-password', form=form, client=visitor)
        self.assertEqual(response.location, '/login')
        self.assertTrue(trial.active(guest))
        self.assertEqual(self.get('/').location, '/login')
        self.assertIsNone(self.server.user_manager.verify_login(self.email, self.password))
        self.assertEqual(self.server.user_manager.verify_login(self.email, updated).id, owner)
        response = self.post('/reset-password', form=form, client=visitor)
        self.assertEqual(response.location, '/forgot-password')
        self.assertEqual(self.post('/login', form={'email':self.email, 'password':updated}, client=visitor).status_code,302)
        self.assertTrue(trial.offer(guest, owner))

    def test_invitation_preview_is_bound_to_the_target_and_rechecks_expiry(self):
        owner = self.register()
        another = self.app.test_client()
        self.get('/login', another)
        target = self.register(another, 'invited@example.test')
        homes = Households(self.home)
        token = homes.invite(owner, target, 'viewer', 'Book club')
        path = '/api/household/invitation'
        self.assertIn('error', self.api(path, {'token':token}))
        self.assertEqual(self.api(path, {'token':token}, client=another), {'name':'Book club','role':'viewer'})
        self.assertIsNone(homes.access(target, owner))
        homes.cancel_invitation(owner, target)
        self.assertIn('error', self.api(path, {'token':token}, client=another))
        with self.assertRaises(ValueError):
            homes.accept(target, token)

    def test_private_exception_content_does_not_reach_application_logs(self):
        with self.app.test_request_context('/login'):
            with self.assertLogs(self.app.logger,level='ERROR') as record:
                try:
                    raise RuntimeError('confidential-sample-input')
                except RuntimeError:
                    self.app.log_exception(sys.exc_info())
        output = '\n'.join(record.output)
        self.assertIn('RuntimeError', output)
        self.assertIn('test_private_links.py:', output)
        self.assertNotIn('confidential-sample-input', output)
