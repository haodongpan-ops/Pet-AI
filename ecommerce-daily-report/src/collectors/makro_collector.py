"""
Makro Seller API collector.

The Makro Seller API is not publicly documented.  This collector provides a
best-effort implementation against the assumed endpoint structure.  Because the
API is undocumented and access is restricted, errors (including 404 / 401) are
expected in most environments and the collector will fall back to
MockCollector automatically.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List

from src.models import CollectorConfig, PlatformDailyData, ProductSales
from .base_collector import BaseCollector


class MakroCollector(BaseCollector):
    """
    Attempts to collect sales data from the Makro Seller API.

    Required credentials (``config.credentials``):
    - ``api_key``: Makro seller API key

    Optional credentials:
    - ``seller_id``: Makro seller identifier
    - ``base_url``: Override the default API base URL

    Because the Makro Seller API is not publicly documented this collector
    will almost certainly raise an exception in production and fall back to
    MockCollector.  The implementation is provided as a scaffold for when
    official API access becomes available.
    """

    _DEFAULT_BASE_URL = "https://api.makro.co.za/seller/v1"
    _CURRENCY = "ZAR"

    def collect(self, report_date: date) -> PlatformDailyData:
        """Attempt to fetch live data; fall back to mock on any failure."""
        try:
            return self._collect_live(report_date)
        except Exception as exc:
            self.logger.warning(
                "MakroCollector failed for date=%s (this is expected — the "
                "Makro Seller API is not publicly documented); falling back "
                "to mock. Error: %s",
                report_date.isoformat(),
                exc,
                exc_info=True,
            )
            from .mock_collector import MockCollector
            return MockCollector(self.config).collect(report_date)

    # ------------------------------------------------------------------
    # Live data collection (placeholder)
    # ------------------------------------------------------------------

    def _collect_live(self, report_date: date) -> PlatformDailyData:
        api_key = self.config.credentials["api_key"]
        base_url = self.config.credentials.get("base_url", self._DEFAULT_BASE_URL)
        url = f"{base_url}/orders"

        headers = {"Authorization": f"Key {api_key}"}
        params: Dict[str, Any] = {
            "date_from": f"{report_date.isoformat()}T00:00:00",
            "date_to": f"{report_date.isoformat()}T23:59:59",
            "page_size": 100,
            "page": 1,
        }
        if "seller_id" in self.config.credentials:
            params["seller_id"] = self.config.credentials["seller_id"]

        all_orders = self._fetch_all_pages(url, headers, params)
        self.logger.info(
            "MakroCollector fetched %d orders for date=%s.",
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
        """Page through all result pages from the Makro API."""
        all_orders: List[Dict[str, Any]] = []
        page = 1

        while True:
            params["page"] = page
            response = self._make_request(url, method="GET", headers=headers, params=params)
            body: Dict[str, Any] = response.json()

            orders_page: List[Dict[str, Any]] = (
                body.get("orders")
                or body.get("results")
                or body.get("data")
                or []
            )
            if not orders_page:
                break

            all_orders.extend(orders_page)

            page_size = int(params.get("page_size", 100))
            if len(orders_page) < page_size:
                break
            page += 1

        return all_orders

    # ------------------------------------------------------------------
    # Data transformation
    # ------------------------------------------------------------------

    def _build_platform_data(
        self, report_date: date, orders: List[Dict[str, Any]]
    ) -> PlatformDailyData:
        if not orders:
            return PlatformDailyData(
                platform=self.config.platform,
                report_date=report_date,
                total_sales=0.0,
                currency=self._CURRENCY,
                order_count=0,
                average_order_value=0.0,
                top_products=[],
                raw_orders=[],
                collected_at=datetime.utcnow(),
                is_mock=False,
            )

        raw_orders = self._normalise_orders(orders)
        total_sales = sum(o["order_value"] for o in raw_orders)
        order_count = len(raw_orders)
        average_order_value = (
            round(total_sales / order_count, 2) if order_count else 0.0
        )
        top_products = self._get_top_products(raw_orders, n=5)

        return PlatformDailyData(
            platform=self.config.platform,
            report_date=report_date,
            total_sales=round(total_sales, 2),
            currency=self._CURRENCY,
            order_count=order_count,
            average_order_value=average_order_value,
            top_products=top_products,
            raw_orders=raw_orders,
            collected_at=datetime.utcnow(),
            is_mock=False,
        )

    def _normalise_orders(
        self, orders: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Map assumed Makro order dicts to the internal representation.

        Field names are guesses based on common seller API conventions; update
        once official documentation is available.
        """
        normalised = []
        for order in orders:
            order_id = order.get("order_id") or order.get("id", "UNKNOWN")
            order_value = float(
                order.get("order_value") or order.get("total_amount", 0.0)
            )

            raw_items = (
                order.get("order_items")
                or order.get("line_items")
                or order.get("items")
                or []
            )
            line_items = [
                {
                    "product_id": str(
                        item.get("product_id") or item.get("sku") or item.get("id", "unknown")
                    ),
                    "product_name": (
                        item.get("product_name")
                        or item.get("title")
                        or item.get("description", "Unknown")
                    ),
                    "quantity": int(item.get("quantity", 1)),
                    "price": float(item.get("price") or item.get("unit_price", 0.0)),
                    "currency": self._CURRENCY,
                }
                for item in raw_items
            ]

            if not line_items:
                line_items = [
                    {
                        "product_id": f"MAKRO-{order_id}",
                        "product_name": "Makro Order Item",
                        "quantity": 1,
                        "price": order_value,
                        "currency": self._CURRENCY,
                    }
                ]

            normalised.append(
                {
                    "order_id": order_id,
                    "order_value": order_value,
                    "currency": self._CURRENCY,
                    "line_items": line_items,
                }
            )
        return normalised
