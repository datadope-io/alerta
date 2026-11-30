import logging
from collections import OrderedDict
from importlib.metadata import PackageNotFoundError
from importlib.metadata import distribution as _distribution
from importlib.metadata import entry_points as _entry_points
from typing import TYPE_CHECKING

from flask import Config, Flask

from alerta.plugins import app

LOG = logging.getLogger('alerta.plugins')

if TYPE_CHECKING:
    from typing import Iterable, Tuple  # noqa

    from alerta.models.alert import Alert  # noqa
    from alerta.plugins import PluginBase  # noqa


class Plugins:

    def __init__(self) -> None:
        self.plugins = OrderedDict()  # type: OrderedDict[str, PluginBase]
        self.rules = None  # entry point

        self.config = Config('/')

        app.init_app()  # fake app for plugin config (deprecated)

    def register(self, app: Flask) -> None:
        self.config = app.config

        try:
            all_eps = _entry_points(group='alerta.plugins')
        except TypeError:
            all_eps = _entry_points().get('alerta.plugins', [])
        ep_map = {}
        for ep in all_eps:
            LOG.debug(f"Server plugin '{ep.name}' found.")
            ep_map[ep.name] = ep

        for name in self.config['PLUGINS']:
            try:
                plugin = ep_map[name].load()
                if plugin:
                    self.plugins[name] = plugin()
                    LOG.info(f"Server plugin '{name}' loaded.")
            except Exception as e:
                LOG.error(f"Failed to load plugin '{name}': {str(e)}")
        LOG.info(f"All server plugins enabled: {', '.join(self.plugins.keys())}")
        routing_dist = self.config.get('ROUTING_DIST')
        try:
            self.rules = self._load_routing_rules(routing_dist)
        except (PackageNotFoundError, ImportError) as e:
            if routing_dist:
                LOG.warning(f"Failed to load routing rules from distribution '{routing_dist}': {e}. "
                            f'All plugins will be evaluated.')
            else:
                LOG.info('No plugin routing rules found. All plugins will be evaluated.')

    @staticmethod
    def _load_routing_rules(routing_dist=None):
        """
        Load the 'rules' entry point of the 'alerta.routing' group.

        If ROUTING_DIST is set, the entry point is taken from that distribution package. Otherwise, the first
        entry point found among all installed packages is used.
        """
        if routing_dist:
            routing_eps = [
                ep for ep in _distribution(routing_dist).entry_points
                if ep.group == 'alerta.routing' and ep.name == 'rules'
            ]
        else:
            try:
                routing_eps = list(_entry_points(group='alerta.routing', name='rules'))
            except TypeError:
                routing_eps = [ep for ep in _entry_points().get('alerta.routing', []) if ep.name == 'rules']
            if len(routing_eps) > 1:
                LOG.warning("Several routing rules found: %s. Using '%s'. Set ROUTING_DIST to choose one.",
                            ', '.join(ep.value for ep in routing_eps), routing_eps[0].value)
        if not routing_eps:
            raise ImportError('No routing entry point found')
        return routing_eps[0].load()

    def routing(self, alert: 'Alert') -> 'Tuple[Iterable[PluginBase], Config]':
        try:
            if self.plugins and self.rules:
                try:
                    r = self.rules(alert, self.plugins, config=self.config)
                except TypeError:
                    r = self.rules(alert, self.plugins)

                if isinstance(r, list):
                    return r, self.config
                else:
                    plugins, config = r
                    return plugins, Config('/', {**self.config, **config})

        except Exception as e:
            LOG.warning(f'Plugin routing rules failed: {e}')

        # default when no routing rules defined
        return self.plugins.values(), self.config
