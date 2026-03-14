"""
Collector package for the ecommerce-daily-report project.

Public API
----------
``get_collector(config)``
    Factory function that returns the appropriate :class:`BaseCollector`
    subclass for the platform described in *config*.

Available collectors
--------------------
- :class:`MockCollector`    — deterministic seeded data, always safe to use
- :class:`ShopifyCollector` — Shopify Admin REST API (2023-10)
- :class:`AmazonCollector`  — Amazon SP-API (NA endpoint by default)
- :class:`TakealotCollector` — Takealot Seller API v2
- :class:`MakroCollector`   — Makro Seller API (placeholder; falls back to mock)
"""

from .base_collector import BaseCollector
from .mock_collector import MockCollector
from .shopify_collector import ShopifyCollector
from .amazon_collector import AmazonCollector
from .takealot_collector import TakealotCollector
from .makro_collector import MakroCollector
from src.models import CollectorConfig

__all__ = [
    "BaseCollector",
    "MockCollector",
    "ShopifyCollector",
    "AmazonCollector",
    "TakealotCollector",
    "MakroCollector",
    "get_collector",
]


def get_collector(config: CollectorConfig) -> BaseCollector:
    """
    Factory function: return the correct :class:`BaseCollector` for *config*.

    If ``config.use_mock`` is *True*, a :class:`MockCollector` is returned
    regardless of the platform name.

    Args:
        config: Fully-populated :class:`~src.models.CollectorConfig`.

    Returns:
        An instantiated collector ready to call ``.collect(report_date)``.

    Raises:
        ValueError: If ``config.platform`` is not in the registry and
            ``config.use_mock`` is *False*.
    """
    if config.use_mock:
        return MockCollector(config)

    registry = {
        "shopify": ShopifyCollector,
        "amazon": AmazonCollector,
        "takealot": TakealotCollector,
        "makro": MakroCollector,
    }

    cls = registry.get(config.platform)
    if cls is None:
        raise ValueError(
            f"Unknown platform: '{config.platform}'. "
            f"Valid platforms: {sorted(registry.keys())}"
        )
    return cls(config)
