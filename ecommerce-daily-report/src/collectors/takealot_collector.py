"""
Takealot Seller Portal API collector.

Fetches orders placed within the requested date from the Takealot Seller API
v2 and converts them to the internal data model.  Falls back to MockCollector
on any error.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List

from src.models import CollectorConfig, PlatformDailyData, ProductSales
from .base_collector import BaseCollector


class TakealotCollector(BaseCollector):
    """
    Collects sales data from the Takealot Seller API.

    Required credentials (``config.credentials``):
    - ``api_key``: Takealot Seller API key

    Optional credentials:
    - ``seller_id``: Takealot seller identifier (included in params if present)
    """

    _BASE_URL = "https://seller-api.takealot.com/v2/orders"
    _CURRENCY = "ZAR"
    # Takealot uses ISO-8601 date strings for filtering.
    _DATE_FMT = "%Y-%m-%dT%H:%M:%S"

    def collect(self, report_date: date) -> PlatformDailyData:
        """Fetch orders for *report_date* and return aggregated data."""
        try:
            return self._collect_live(report_date)
        except Exception as exc:
            self.logger.warning(
                "TakealotCollector failed for date=%s; falling back to mock. Error: %s",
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
        api_key = self.config.credentials["api_key"]
        headers = {"Authorization": f"Key {api_key}"}

        date_min = datetime(report_date.year, report_date.month, report_date.day, 0, 0, 0)
        date_max = datetime(report_date.year, report_date.month, report_date.day, 23, 59, 59)

        params: Dict[str, Any] = {
            "date_placed_after": date_min.strftime(self._DATE_FMT),
            "date_placed_before": date_max.strftime(self._DATE_FMT),
            "page_size": 100,
            "page": 1,
        }
        if "seller_id" in self.config.credentials:
            params["seller_id"] = self.config.credentials["seller_id"]

        all_orders = self._fetch_all_pages(headers, params)
        self.logger.info(
            "TakealotCollector fetched %d orders for date=%s.",
            len(all_orders),
            report_date.isoformat(),
        )

        return self._build_platform_data(report_date, all_orders)

    def _fetch_all_pages(
        self,
        headers: Dict[str, str],
        params: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Page through all Takealot result pages."""
        all_orders: List[Dict[str, Any]] = []
        page = 1

        while True:
            params["page"] = page
            response = self._make_request(
                self._BASE_URL, method="GET", headers=headers, params=params
            )
            body: Dict[str, Any] = response.json()

            # Takealot API may return results under different keys; try common ones.
            orders_page: List[Dict[str, Any]] = (
                body.get("orders")
                or body.get("results")
                or body.get("data")
                or []
            )
            if not orders_page:
                break

            all_orders.extend(orders_page)

            # Stop if we received fewer results than page_size (last page).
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
        Map Takealot order dicts to the internal representation.

        Takealot order objects typically include:
        - ``order_id`` / ``id``
        - ``order_value`` / ``total_price``
        - ``order_lines`` / ``line_items`` — list of product dicts with
          ``product_id``, ``title``, ``quantity``, ``price``
        """
        normalised = []
        for order in orders:
            order_id = order.get("order_id") or order.get("id", "UNKNOWN")
            order_value = float(
                order.get("order_value") or order.get("total_price", 0.0)
            )

            raw_items = order.get("order_lines") or order.get("line_items") or []
            line_items = [
                {
                    "product_id": str(
                        item.get("product_id") or item.get("id", "unknown")
                    ),
                    "product_name": item.get("title") or item.get("product_name", "Unknown"),
                    "quantity": int(item.get("quantity", 1)),
                    "price": float(item.get("price", 0.0)),
                    "currency": self._CURRENCY,
                }
                for item in raw_items
            ]

            # If the API gives no line items, synthesise one from the order total.
            if not line_items:
                line_items = [
                    {
                        "product_id": f"TAKEALOT-{order_id}",
                        "product_name": "Takealot Order Item",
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
