"""
Amazon Selling Partner API (SP-API) collector.

Authentication flow:
  1. Exchange a refresh token for a short-lived access token via the Amazon
     OAuth token endpoint.
  2. Use the access token as a Bearer token to query the Orders API.

Falls back to MockCollector on any unrecoverable error.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from src.models import CollectorConfig, PlatformDailyData, ProductSales
from .base_collector import BaseCollector


class AmazonCollector(BaseCollector):
    """
    Collects sales data from the Amazon Selling Partner API.

    Required credentials (``config.credentials``):
    - ``refresh_token``:  LWA refresh token
    - ``client_id``:      LWA application client ID
    - ``client_secret``:  LWA application client secret
    - ``marketplace_id``: Amazon marketplace ID (e.g. ``ATVPDKIKX0DER`` for US)

    Optional credentials:
    - ``endpoint``: SP-API regional endpoint (default ``sellingpartnerapi-na.amazon.com``)
    """

    _TOKEN_URL = "https://api.amazon.com/auth/o2/token"
    _DEFAULT_ENDPOINT = "sellingpartnerapi-na.amazon.com"

    def collect(self, report_date: date) -> PlatformDailyData:
        """Fetch orders for *report_date* and return aggregated data."""
        try:
            return self._collect_live(report_date)
        except Exception as exc:
            self.logger.warning(
                "AmazonCollector failed for date=%s; falling back to mock. Error: %s",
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
        access_token = self._get_access_token()
        orders = self._fetch_orders(report_date, access_token)

        self.logger.info(
            "AmazonCollector fetched %d orders for date=%s.",
            len(orders),
            report_date.isoformat(),
        )

        return self._build_platform_data(report_date, orders)

    # ------------------------------------------------------------------
    # Step 1 – OAuth token exchange
    # ------------------------------------------------------------------

    def _get_access_token(self) -> str:
        """
        Exchange the LWA refresh token for a short-lived access token.

        Returns:
            The ``access_token`` string from Amazon's token endpoint.

        Raises:
            KeyError: If the response JSON does not contain ``access_token``.
        """
        creds = self.config.credentials
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": creds["refresh_token"],
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
        }
        self.logger.debug("Requesting Amazon LWA access token.")
        response = self._make_request(
            self._TOKEN_URL,
            method="POST",
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        token_data: Dict[str, Any] = response.json()
        return token_data["access_token"]

    # ------------------------------------------------------------------
    # Step 2 – Orders API
    # ------------------------------------------------------------------

    def _fetch_orders(
        self, report_date: date, access_token: str
    ) -> List[Dict[str, Any]]:
        """
        Page through the SP-API Orders endpoint for *report_date*.

        Returns:
            List of raw order dicts from Amazon.
        """
        endpoint = self.config.credentials.get(
            "endpoint", self._DEFAULT_ENDPOINT
        )
        url = f"https://{endpoint}/orders/v0/orders"
        marketplace_id = self.config.credentials["marketplace_id"]

        # SP-API uses ISO-8601 with timezone for date range filters.
        created_after = f"{report_date.isoformat()}T00:00:00Z"
        created_before = f"{report_date.isoformat()}T23:59:59Z"

        headers = {
            "x-amz-access-token": access_token,
            "Content-Type": "application/json",
        }
        params: Dict[str, Any] = {
            "MarketplaceIds": marketplace_id,
            "CreatedAfter": created_after,
            "CreatedBefore": created_before,
        }

        all_orders: List[Dict[str, Any]] = []
        next_token: Optional[str] = None

        while True:
            if next_token:
                params = {"NextToken": next_token}

            response = self._make_request(url, headers=headers, params=params)
            body: Dict[str, Any] = response.json()
            payload = body.get("payload", {})
            orders_page: List[Dict[str, Any]] = payload.get("Orders", [])
            all_orders.extend(orders_page)

            next_token = payload.get("NextToken")
            if not next_token:
                break

        return all_orders

    # ------------------------------------------------------------------
    # Data transformation
    # ------------------------------------------------------------------

    def _build_platform_data(
        self, report_date: date, orders: List[Dict[str, Any]]
    ) -> PlatformDailyData:
        if not orders:
            currency = "USD"
            total_sales = 0.0
            order_count = 0
            average_order_value = 0.0
            top_products: List[ProductSales] = []
            raw_orders: List[Dict[str, Any]] = []
        else:
            raw_orders = self._normalise_orders(orders)
            total_sales = sum(o["order_value"] for o in raw_orders)
            order_count = len(raw_orders)
            average_order_value = (
                round(total_sales / order_count, 2) if order_count else 0.0
            )
            # Currency from the first order that has one.
            currency = next(
                (o["currency"] for o in raw_orders if o.get("currency")), "USD"
            )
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
    def _normalise_orders(orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Map Amazon SP-API order dicts to the internal representation.

        Amazon's Orders API returns ``OrderTotal`` for the headline value but
        does not include line items in the order list endpoint; individual
        order-item calls would be needed for full details.  Here we construct
        a single synthetic line item per order using the order total so that
        ``_get_top_products`` has something to aggregate.
        """
        normalised = []
        for order in orders:
            order_total: Dict[str, Any] = order.get("OrderTotal", {})
            amount = float(order_total.get("Amount", 0.0))
            currency = order_total.get("CurrencyCode", "USD")
            order_id = order.get("AmazonOrderId", "UNKNOWN")

            # SP-API does not include line items in the orders list; construct
            # a placeholder so revenue totals are still accurate.
            normalised.append(
                {
                    "order_id": order_id,
                    "order_value": amount,
                    "currency": currency,
                    "line_items": [
                        {
                            "product_id": f"ASIN-{order_id}",
                            "product_name": "Amazon Order Item",
                            "quantity": 1,
                            "price": amount,
                            "currency": currency,
                        }
                    ],
                }
            )
        return normalised
