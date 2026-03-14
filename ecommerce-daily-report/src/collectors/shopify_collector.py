"""
Shopify collector — pulls order data via the Shopify Admin REST API.

Pagination is handled automatically through Link header traversal.
Falls back to MockCollector on any unrecoverable error.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import requests

from src.models import CollectorConfig, PlatformDailyData, ProductSales
from .base_collector import BaseCollector


class ShopifyCollector(BaseCollector):
    """
    Collects sales data from a Shopify store via the Admin REST API (2023-10).

    Required credentials (``config.credentials``):
    - ``shop_domain``: e.g. ``mystore.myshopify.com``
    - ``access_token``: private-app or custom-app access token
    """

    _API_VERSION = "2023-10"

    def collect(self, report_date: date) -> PlatformDailyData:
        """Fetch all orders for *report_date* and return aggregated data."""
        try:
            return self._collect_live(report_date)
        except Exception as exc:
            self.logger.warning(
                "ShopifyCollector failed for date=%s; falling back to mock. Error: %s",
                report_date.isoformat(),
                exc,
                exc_info=True,
            )
            from .mock_collector import MockCollector
            return MockCollector(self.config).collect(report_date)

    # ------------------------------------------------------------------
    # Live data collection
    # ------------------------------------------------------------------

    def _collect_live(self, report_date: date) -> PlatformDailyData:
        shop_domain = self.config.credentials["shop_domain"]
        access_token = self.config.credentials["access_token"]

        base_url = (
            f"https://{shop_domain}/admin/api/{self._API_VERSION}/orders.json"
        )
        headers = {"X-Shopify-Access-Token": access_token}
        params: Dict[str, Any] = {
            "status": "any",
            "created_at_min": f"{report_date.isoformat()}T00:00:00+00:00",
            "created_at_max": f"{report_date.isoformat()}T23:59:59+00:00",
            "limit": 250,
        }

        all_orders = self._fetch_all_pages(base_url, headers, params)
        self.logger.info(
            "ShopifyCollector fetched %d orders for date=%s.",
            len(all_orders),
            report_date.isoformat(),
        )

        return self._build_platform_data(report_date, all_orders)

    def _fetch_all_pages(
        self,
        url: str,
        headers: Dict[str, str],
        params: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Follow Shopify cursor-based pagination via the Link header."""
        all_orders: List[Dict[str, Any]] = []
        next_url: Optional[str] = url
        first_page = True

        while next_url:
            response = self._make_request(
                next_url,
                method="GET",
                headers=headers,
                params=params if first_page else None,
            )
            first_page = False
            page_orders: List[Dict[str, Any]] = response.json().get("orders", [])
            all_orders.extend(page_orders)

            next_url = self._extract_next_link(response.headers.get("Link", ""))

        return all_orders

    @staticmethod
    def _extract_next_link(link_header: str) -> Optional[str]:
        """
        Parse the Shopify ``Link`` response header and return the ``rel="next"``
        URL, or *None* if there are no further pages.

        Example header::

            <https://mystore.myshopify.com/admin/api/2023-10/orders.json?page_info=abc>; rel="next"
        """
        if not link_header:
            return None
        for part in link_header.split(","):
            part = part.strip()
            if 'rel="next"' in part:
                match = re.search(r"<([^>]+)>", part)
                if match:
                    return match.group(1)
        return None

    # ------------------------------------------------------------------
    # Data transformation
    # ------------------------------------------------------------------

    def _build_platform_data(
        self, report_date: date, orders: List[Dict[str, Any]]
    ) -> PlatformDailyData:
        if not orders:
            currency = "GBP"
            total_sales = 0.0
            order_count = 0
            average_order_value = 0.0
            top_products: List[ProductSales] = []
            raw_orders: List[Dict[str, Any]] = []
        else:
            currency = orders[0].get("currency", "GBP")
            total_sales = sum(
                float(o.get("total_price", 0.0)) for o in orders
            )
            order_count = len(orders)
            average_order_value = (
                round(total_sales / order_count, 2) if order_count else 0.0
            )

            # Build normalised order dicts for _get_top_products.
            raw_orders = self._normalise_orders(orders, currency)
            top_products = self._get_top_products(raw_orders, n=5)

        return PlatformDailyData(
            platform=self.config.platform,
            report_date=report_date,
            total_sales=round(total_sales, 2),
            currency=currency,
            order_count=order_count,
            average_order_value=average_order_value,
            top_products=top_products,
            raw_orders=raw_orders,
            collected_at=datetime.utcnow(),
            is_mock=False,
        )

    @staticmethod
    def _normalise_orders(
        orders: List[Dict[str, Any]], currency: str
    ) -> List[Dict[str, Any]]:
        """Convert raw Shopify order dicts into the internal line-item format."""
        normalised = []
        for order in orders:
            order_currency = order.get("currency", currency)
            line_items = [
                {
                    "product_id": str(item.get("product_id") or item.get("id", "unknown")),
                    "product_name": item.get("title", "Unknown Product"),
                    "quantity": int(item.get("quantity", 0)),
                    "price": float(item.get("price", 0.0)),
                    "currency": order_currency,
                }
                for item in order.get("line_items", [])
            ]
            normalised.append(
                {
                    "order_id": order.get("id"),
                    "order_value": float(order.get("total_price", 0.0)),
                    "currency": order_currency,
                    "line_items": line_items,
                }
            )
        return normalised
