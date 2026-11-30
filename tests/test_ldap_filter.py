import unittest
from unittest.mock import MagicMock, patch

try:
    import ldap  # noqa: F401
    from alerta.auth import basic_ldap
    LDAP_AVAILABLE = True
except ImportError:  # python-ldap is optional
    LDAP_AVAILABLE = False

from flask import Flask


@unittest.skipUnless(LDAP_AVAILABLE, 'python-ldap not installed')
class LDAPUserFilterTestCase(unittest.TestCase):

    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update({
            'ALLOWED_EMAIL_DOMAINS': ['example.com'],
            'LDAP_DOMAINS': {},
            'LDAP_DEFAULT_DOMAIN': '',
            'LDAP_URL': 'ldap://localhost:389',
            'LDAP_CACERT': None,
            'LDAP_ALLOW_SELF_SIGNED_CERT': False,
            'LDAP_TIMEOUT': 0,
            'LDAP_CONFIG': {},
            'LDAP_BIND_USERNAME': '',
            'LDAP_BIND_PASSWORD': '',
            'LDAP_BASEDN': 'dc=example,dc=com',
            'LDAP_USER_BASEDN': '',
            'LDAP_USER_FILTER': '(&(uid={username})(objectClass=person))',
            'LDAP_USER_NAME_ATTR': 'cn',
            'LDAP_USER_EMAIL_ATTR': 'mail',
            'LDAP_GROUP_BASEDN': '',
            'LDAP_GROUP_FILTER': '',
            'LDAP_GROUP_NAME_ATTR': 'dn',
            'ALLOWED_LDAP_GROUPS': ['*'],
            'USER_ROLES': ['user'],
        })

    def _login(self, login, **config):
        self.app.config.update(config)
        connection = MagicMock()
        connection.search_s.return_value = [
            ('uid=bender,dc=example,dc=com', {'cn': [b'Bender'], 'mail': [b'bender@example.com']})
        ]
        user = MagicMock(status='active', roles=['user'], email='bender@example.com', email_verified=True)
        with self.app.test_request_context('/auth/login', method='POST',
                                           json={'username': login, 'password': 'secret'}), \
                patch.object(basic_ldap.ldap, 'initialize', return_value=connection), \
                patch.object(basic_ldap, 'User') as user_class, \
                patch.object(basic_ldap, 'Permission'), \
                patch.object(basic_ldap, 'get_customers', return_value=[]), \
                patch.object(basic_ldap, 'not_authorized', return_value=False), \
                patch.object(basic_ldap, 'auth_audit_trail'), \
                patch.object(basic_ldap, 'create_token') as create_token:
            user_class.find_by_username.return_value = user
            create_token.return_value.tokenize.return_value = 'token'
            basic_ldap.login()
        return connection.search_s.call_args.kwargs['filterstr']

    def test_filter_without_domain_placeholder_is_unchanged(self):
        self.assertEqual(self._login('bender@example.com'), '(&(uid=bender)(objectClass=person))')

    def test_domain_placeholder_is_replaced(self):
        filterstr = self._login('bender@example.com',
                                LDAP_USER_FILTER='(&(uid={username})(dc={domain}))')
        self.assertEqual(filterstr, '(&(uid=bender)(dc=example.com))')

    def test_domain_placeholder_with_backslash_login(self):
        filterstr = self._login('example.com\\bender',
                                LDAP_USER_FILTER='(&(uid={username})(dc={domain}))')
        self.assertEqual(filterstr, '(&(uid=bender)(dc=example.com))')

    def test_domain_is_escaped(self):
        # The domain comes from the login name; it is only restricted when the domain whitelist is enabled
        filterstr = self._login('bender@evil)(uid=*',
                                LDAP_USER_FILTER='(&(uid={username})(dc={domain}))',
                                LDAP_USE_EMAIL_DOMAIN_WHITELIST=False)
        self.assertEqual(filterstr, '(&(uid=bender)(dc=evil\\29\\28uid=\\2a))')

    def test_username_is_escaped(self):
        filterstr = self._login('be*nder@example.com')
        self.assertEqual(filterstr, '(&(uid=be\\2ander)(objectClass=person))')
