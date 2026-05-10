"""Exchange collectors with a tiny plugin-style registry.

To add a new exchange, subclass :class:`BaseCollector` and decorate the
class with ``@register_collector("exchange_name")``. The registry is
imported on package init so the GUI / CLI just iterates over enabled
collectors from settings.
"""

from . import kalshi as _kalshi  # noqa: F401
from . import manifold as _manifold  # noqa: F401
from . import polymarket as _polymarket  # noqa: F401  (registers via decorator)
from .base import BaseCollector, CollectorRegistry, register_collector

__all__ = ["BaseCollector", "CollectorRegistry", "register_collector"]
