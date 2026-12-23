"""Transactional mail tests use synthetic inboxes and a mocked transport."""
import os
import smtplib
import time
from unittest.mock import patch

from app.core import storage
from app.web import recovery

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class RecoveryMailTests(KitchenTestCase):
    settings = '/admin/recovery-email'
    check = settings + '/check'

    def setUp(self):
        super().setUp()
        self.owner = self.register()
        self.path = self.state / 'recovery_mail.json'
        storage.write_json(self.path, {})
        self.enterContext(patch.dict(os.environ, {
            'ARBY_OWNER_ID':self.owner, 'EMAIL_SENDER':'sender@example.test',
            'EMAIL_PASSWORD':'smtp-testing-only', 'SMTP_HOST':'smtp.example.test',
            'SMTP_PORT':'587', 'SMTP_USERNAME':'user',
        }))
        self.form = dict(password=self.password, sender='sender@example.test', username='user',
                         host='smtp.example.test', port='587', enabled='on')
        self.connect = self.enterContext(patch('app.web.recovery.open_mail_connection'))
        self.send = self.connect.return_value.__enter__.return_value.send_message

    def test_owner_delivery_check_only_to_self_without_reset(self):
        page = self.get(self.settings)
        self.assertIn(b'Send me a test email', page.data)
        self.assertNotIn(b'smtp-testing-only', page.data)
        self.post(self.check, form={'password':self.password})
        self.connect.assert_called_once()
        self.send.assert_not_called()
        self.post(self.check, form={'password':self.password, 'action':'send-test',
                                    'to':'ignored@example.test'})
        self.send.assert_called_once()
        message = self.send.call_args.args[0]
        self.assertEqual(str(message['To']), self.email)
        self.assertEqual(str(message['From']), self.form['sender'])
        self.assertNotIn('reset-password', message.get_content())
        self.assertFalse(self.server.user_manager.get_user(self.owner).reset_digest)

    def test_no_delivery_for_non_owner_or_wrong_confirmation(self):
        self.post(self.check, form={'password':'wrong', 'action':'send-test'})
        visitor = self.app.test_client()
        self.get('/login',visitor)
        form = {'password':'test-admin-only', 'action':'send-test'}
        self.post(self.check,form=form,client=visitor)
        with visitor.session_transaction() as session:
            session.update(is_admin=True,admin_until=time.time()+60)
        self.assertNotIn(b'Send me a test email',self.get(self.settings,visitor).data)
        self.post(self.check,form=form,client=visitor)
        self.connect.assert_not_called()

    def test_server_credential_stays_rotatable_and_bound_to_destination(self):
        disabled = self.form.copy()
        del disabled['enabled']
        self.assertEqual(self.post(self.settings,form=disabled).status_code,302)
        self.assertFalse(recovery.recovery_status(self.home))
        self.assertEqual(self.post(self.settings,form=self.form).status_code,302)
        self.assertEqual(storage.read_json(self.path,{}),{'enabled':True,'use_environment':True})
        with patch.dict(os.environ, {'EMAIL_PASSWORD':'rotation-test'}):
            self.post(self.check,form={'password':self.password})
            self.assertEqual(self.connect.call_args.args[0]['password'],'rotation-test')
        self.assertEqual(self.post(self.settings,form={**self.form,'host':'new.example.test'}).status_code,400)
        self.assertTrue(recovery.recovery_status(self.home))

    def test_saved_credential_is_encrypted_and_cannot_be_moved(self):
        changed = {**self.form,'host':'alternate.example.test','mail_password':'changed-test-only'}
        self.assertEqual(self.post(self.settings,form=changed).status_code,302)
        self.assertNotIn('changed-test-only',str(storage.read_json(self.path,{})))
        self.assertEqual(self.post(self.settings,form=self.form).status_code,400)
        self.post(self.check,form={'password':self.password})
        config = self.connect.call_args.args[0]
        self.assertEqual((config['host'],config['password']),('alternate.example.test','changed-test-only'))
        self.assertIn('checked_at',storage.read_json(self.path,{}))

    def test_invalid_setup_keeps_passkey_fallback_and_does_not_send(self):
        for config in ({'SMTP_PORT':'25'}, {'EMAIL_SENDER':'a@example.test,b@example.test'},
                       {'ARBY_PUBLIC_URL':'http://app.example.test'},
                       {'ARBY_PUBLIC_URL':'https://user@example.test'},
                       {'ARBY_PUBLIC_URL':'https://example.test/path?token=foo'},
                       {'ARBY_PUBLIC_URL':'https://example.test:bad'}):
            with self.subTest(config=config), patch.dict(os.environ,config):
                form = self.get('/forgot-password').data
                self.assertIn(b'Reset with a passkey',form)
                self.assertNotIn(b'Send recovery link',form)
        self.connect.assert_not_called()

    def test_delivery_failure_and_unknown_account_have_same_reply(self):
        visitor = self.app.test_client()
        self.get('/forgot-password',visitor)
        self.send.side_effect=smtplib.SMTPException('never show SMTP details')
        with self.assertLogs(self.app.logger,level='WARNING') as logs:
            for email in (self.email,'unknown@example.test','invalid,recipient@example.test'):
                response = self.post('/forgot-password',form={'email':email},client=visitor)
                self.assertEqual(response.location,'/forgot-password')
                page = self.get('/forgot-password',visitor).data
                self.assertIn(b'If you have an account',page)
                self.assertNotIn(b'never show SMTP details',page)
        self.assertNotIn('never show SMTP details',str(logs.output))
        self.assertNotIn(self.email,str(logs.output))
        self.send.assert_called_once()
