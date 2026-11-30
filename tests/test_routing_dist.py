import unittest
from importlib.metadata import EntryPoint, PackageNotFoundError
from unittest.mock import MagicMock, patch

from flask import Config

from alerta.utils.plugin import Plugins


def _ep(value):
    ep = MagicMock(spec=EntryPoint)
    ep.name = 'rules'
    ep.group = 'alerta.routing'
    ep.value = value
    ep.load.return_value = value
    return ep


class RoutingDistTestCase(unittest.TestCase):

    def _register(self, **config):
        plugins = Plugins()
        app = MagicMock()
        app.config = Config('/')
        app.config.update({'PLUGINS': []}, **config)
        plugins.register(app)
        return plugins

    def test_first_found_when_not_defined(self):
        first, second = _ep('first:rules'), _ep('second:rules')
        with patch('alerta.utils.plugin._entry_points', side_effect=lambda **kw: [first, second]
                   if kw.get('name') == 'rules' else []):
            with self.assertLogs('alerta.plugins', level='WARNING') as logs:
                plugins = self._register()
        self.assertEqual(plugins.rules, 'first:rules')
        self.assertIn('Set ROUTING_DIST to choose one', logs.output[0])

    def test_single_entry_point_without_warning(self):
        only = _ep('only:rules')
        with patch('alerta.utils.plugin._entry_points', side_effect=lambda **kw: [only]
                   if kw.get('name') == 'rules' else []):
            plugins = self._register()
        self.assertEqual(plugins.rules, 'only:rules')

    def test_no_entry_point_evaluates_all_plugins(self):
        with patch('alerta.utils.plugin._entry_points', return_value=[]):
            plugins = self._register()
        self.assertIsNone(plugins.rules)

    def test_distribution_selected_by_routing_dist(self):
        dist = MagicMock()
        dist.entry_points = [_ep('other:group'), _ep('chosen:rules')]
        dist.entry_points[0].group = 'alerta.plugins'
        with patch('alerta.utils.plugin._distribution', return_value=dist) as distribution, \
                patch('alerta.utils.plugin._entry_points', return_value=[_ep('first:rules')]):
            plugins = self._register(ROUTING_DIST='my-dist')
        distribution.assert_called_once_with('my-dist')
        self.assertEqual(plugins.rules, 'chosen:rules')

    def test_missing_distribution_logs_warning_and_evaluates_all_plugins(self):
        with patch('alerta.utils.plugin._distribution', side_effect=PackageNotFoundError('my-dist')):
            with self.assertLogs('alerta.plugins', level='WARNING') as logs:
                plugins = self._register(ROUTING_DIST='my-dist')
        self.assertIsNone(plugins.rules)
        self.assertIn("distribution 'my-dist'", logs.output[0])

    def test_distribution_without_rules_logs_warning(self):
        dist = MagicMock()
        dist.entry_points = []
        with patch('alerta.utils.plugin._distribution', return_value=dist):
            with self.assertLogs('alerta.plugins', level='WARNING'):
                plugins = self._register(ROUTING_DIST='my-dist')
        self.assertIsNone(plugins.rules)

    def test_entry_point_is_not_indexed_by_position(self):
        # importlib.metadata.EntryPoints does not support integer indexes from Python 3.12
        class NoIndex(list):
            def __getitem__(self, item):
                raise KeyError(item)

        with patch('alerta.utils.plugin._entry_points',
                   side_effect=lambda **kw: NoIndex([_ep('first:rules')]) if kw.get('name') == 'rules' else []):
            plugins = self._register()
        self.assertEqual(plugins.rules, 'first:rules')
