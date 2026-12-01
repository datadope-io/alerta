import unittest
from unittest.mock import patch

from alerta.commands import create_app
from alerta.commands import key as key_cmd
from alerta.commands import keys as keys_cmd
from alerta.commands import user as user_cmd
from alerta.commands import users as users_cmd


class CommandsTestCase(unittest.TestCase):

    def setUp(self):
        test_config = {
            'TESTING': True,
            'ADMIN_USERS': ['admin@alerta.io', 'foo@bar.com', 'satterly', 'me@work.com'],
            'AUTH_PROVIDER': 'basic'
        }
        self.app = create_app(test_config)
        self.runner = self.app.test_cli_runner(echo_stdin=True)

    def test_key_cmd(self):

        result = self.runner.invoke(key_cmd, ['--all'])
        self.assertEqual(result.exit_code, 0)
        self.assertIn('me@work.com', result.output.strip())

    def test_key_cmd_all_fails_if_a_key_cannot_be_created(self):

        with patch('alerta.commands.ApiKey.create', side_effect=Exception('cannot create')):
            result = self.runner.invoke(key_cmd, ['--all', '--force'])
        self.assertEqual(result.exit_code, 1)
        self.assertIn('ERROR: cannot create', result.output)
        self.assertNotIn('Traceback', result.output)
        self.assertIsInstance(result.exception, SystemExit)

    def test_keys_cmd(self):

        result = self.runner.invoke(keys_cmd)
        self.assertEqual(result.exit_code, 0)
        self.assertIn('me@work.com', result.output.strip())

    def test_user_cmd(self):

        result = self.runner.invoke(user_cmd, ['--password', 'pa55w0rd', '--all'])
        self.assertEqual(result.exit_code, 0)
        self.assertIn('me@work.com', result.output.strip())

    def test_users_cmd(self):

        result = self.runner.invoke(users_cmd)
        self.assertEqual(result.exit_code, 0)
        self.assertIn('me@work.com', result.output.strip())
