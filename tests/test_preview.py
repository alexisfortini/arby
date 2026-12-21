"""The Mac simulator selector can be tested without Xcode."""
import unittest
from ios.preview import choose_device


class SimulatorChoice(unittest.TestCase):
    def setUp(self):
        def phone(name, id, booted=False, available=True):
            return dict(name=name, udid=id, state='Booted' if booted else 'Shutdown', isAvailable=available)
        self.devices={
            'com.apple.CoreSimulator.SimRuntime.iOS-16-4':[phone('iPhone 14','old', True)],
            'com.apple.CoreSimulator.SimRuntime.iOS-17-5':[phone('iPhone 15','active',True)],
            'com.apple.CoreSimulator.SimRuntime.iOS-26-2':[phone('iPhone 17 Pro','pro'), phone('iPhone 17 Pro Max','large'),
                phone('iPhone unavailable','blocked',True,False), phone('iPad Pro','ipad',True)],
        }

    def test_prefer_active_or_specific(self):
        self.assertEqual(choose_device(self.devices)['udid'],'active')
        self.assertEqual(choose_device(self.devices,requested='large')['name'],'iPhone 17 Pro Max')
        self.assertEqual(choose_device(self.devices,requested='iPhone 17 Pro')['udid'],'pro')
        with self.assertRaises(SystemExit):
            choose_device(self.devices,requested='blocked')
        with self.assertRaises(SystemExit):
            choose_device(self.devices,requested='old')

    def test_no_ambiguous_captures(self):
        self.devices['com.apple.CoreSimulator.SimRuntime.iOS-26-2'][0]['state']='Booted'
        with self.assertRaises(SystemExit):
            choose_device(self.devices,booted=True)
        self.assertEqual(choose_device(self.devices,'active',booted=True)['udid'],'active')
        with self.assertRaises(SystemExit):
            choose_device(self.devices,'large',booted=True)


class DeploymentBoundary(unittest.TestCase):
    def test_keep_local_snapshots_and_beta_files_out_of_legacy_transfers(self):
        from app.scripts.transfer_policy import eligible, EXCLUDED
        self.assertNotIn(',', EXCLUDED)
        for path in ('.snapshots/before-rb/Arby.zip', '.qa/guest/users.json', '.arby-locks/item',
                     'previews/rb2/state/users/user.jpg', '.release-backups/test/user.png', '.session-secret',
                     'users/demo/.env', 'preview-5017.log', 'arby.sqlite3-wal', 'arby.sqlite3',
                     'release/app.zip', 'arby.sqlite3-shm', 'server.key', 'secret.p8'):
            self.assertFalse(eligible(path), path)
        for path in ('users/owner/recipe_images/raspberry.webp', 'users.json', 'users/owner/history.json'):
            self.assertTrue(eligible(path), path)
