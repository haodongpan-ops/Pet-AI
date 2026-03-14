"""
Abstract base collector with rate limiting and retry logic.
"""
import logging
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

import requests

from src.models import CollectorConfig, PlatformDailyData, ProductSales


class BaseCollector(ABC):
    """
    Abstract base class for all platform data collectors.

    Provides:
    - Token-bucket rate limiting (requests per second from config).
    - HTTP request helper with exponential-backoff retries.
    - Helper to derive the top-N products from raw order data.
    """

    def __init__(self, config: CollectorConfig) -> None:
        self.config = config
        self.logger = logging.getLogger(
            f"{__name__}.{self.__class__.__name__}"
        )
        # Rate-limiter state: track the wall-clock time of the last outbound
        # request so we can sleep the appropriate amount before the next one.
        self._last_request_time: float = 0.0

    # ------------------------------------------------------------------
    # Rate limiting
    # ------------------------------------------------------------------

    def _rate_limit(self) -> None:
        """
        Block until enough time has elapsed to respect config.rate_limit_rps.

        Uses a simple token-bucket approximation: one token is consumed per
        request; the bucket refills at rate_limit_rps tokens per second.
        """
        if self.config.rate_limit_rps <= 0:
            return

        min_interval = 1.0 / self.config.rate_limit_rps
        elapsed = time.monotonic() - self._last_request_time
        sleep_for = min_interval - elapsed
        if sleep_for > 0:
            self.logger.debug(
                "Rate limiting: sleeping %.3f s before next request.", sleep_for
            )
            time.sleep(sleep_for)

    # ------------------------------------------------------------------
    # HTTP helper with retry / backoff
    # ------------------------------------------------------------------

    def _make_request(
        self,
        url: str,
        method: str = "GET",
        **kwargs: Any,
    ) -> requests.Response:
        """
        Send an HTTP request with exponential-backoff retries.

        Args:
            url:    The full URL to request.
            method: HTTP verb (default ``'GET'``).
            **kwargs: Forwarded verbatim to :func:`requests.request`.

        Returns:
            A :class:`requests.Response` with a 2xx status code.

        Raises:
            requests.HTTPError: If all retry attempts are exhausted.
            requests.RequestException: For non-HTTP transport errors after
                all retries.
        """
        last_exception: Optional[Exception] = None

        for attempt in range(1, self.config.max_retries + 1):
            self._rate_limit()

            try:
                self.logger.debug(
                    "Request attempt %d/%d: %s %s",
                    attempt,
                    self.config.max_retries,
                    method.upper(),
                    url,
                )
                self._last_request_time = time.monotonic()
                response = requests.request(method, url, **kwargs)
                response.raise_for_status()
                return response

            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else None
                # Do not retry client errors (4xx) except 429 (rate-limited).
                if status is not None and 400 <= status < 500 and status != 429:
                    self.logger.error(
                        "Non-retryable HTTP %s for %s %s: %s",
                        status,
                        method.upper(),
                        url,
                        exc,
                    )
                    raise
                last_exception = exc
                self.logger.warning(
                    "HTTP error on attempt %d/%d (%s %s): %s",
                    attempt,
                    self.config.max_retries,
                    method.upper(),
                    url,
                    exc,
                )

            except requests.RequestException as exc:
                last_exception = exc
                self.logger.warning(
                    "Request error on attempt %d/%d (%s %s): %s",
                    attempt,
                    self.config.max_retries,
                    method.upper(),
                    url,
                    exc,
                )

            if attempt < self.config.max_retries:
                backoff = self.config.retry_backoff_seconds * (2 ** (attempt - 1))
                self.logger.debug("Backing off %.2f s before retry.", backoff)
                time.sleep(backoff)

        raise last_exception  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Top-products helper
    # ------------------------------------------------------------------

    def _get_top_products(
        self,
        orders_with_items: List[Dict[str, Any]],
        n: int = 5,
    ) -> List[ProductSales]:
        """
        Aggregate line-item sales across *orders_with_items* and return the
        top-*n* products by revenue.

        Each dict in *orders_with_items* must contain a ``"line_items"`` list
        whose entries have at minimum:

        .. code-block:: python

            {
                "product_id":   str,   # unique identifier
                "product_name": str,   # display name
                "quantity":     int,
                "price":        float, # unit price
                "currency":     str,
            }

        Args:
            orders_with_items: List of order dicts containing line items.
            n: Number of top products to return (default 5).

        Returns:
            List of :class:`~src.models.ProductSales` sorted by revenue
            descending, capped at *n* entries.
        """
        # Accumulate across all orders.
        aggregated: Dict[str, Dict[str, Any]] = {}

        for order in orders_with_items:
            for item in order.get("line_items", []):
                pid = str(item.get("product_id", "unknown"))
                qty = int(item.get("quantity", 0))
                price = float(item.get("price", 0.0))
                currency = str(item.get("currency", "USD"))
                name = str(item.get("product_name", pid))

                if pid not in aggregated:
                    aggregated[pid] = {
                        "product_name": name,
                        "quantity_sold": 0,
                        "revenue": 0.0,
                        "currency": currency,
                    }
                aggregated[pid]["quantity_sold"] += qty
                aggregated[pid]["revenue"] += qty * price

        products = [
            ProductSales(
                product_id=pid,
                product_name=data["product_name"],
                quantity_sold=data["quantity_sold"],
                revenue=round(data["revenue"], 2),
                currency=data["currency"],
            )
            for pid, data in aggregated.items()
        ]

        products.sort(key=lambda p: p.revenue, reverse=True)
        return products[:n]

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    def collect(self, report_date: date) -> PlatformDailyData:
        """
        Collect sales data for *report_date* from the configured platform.

        Args:
            report_date: The calendar date for which to pull data.

        Returns:
            A fully-populated :class:`~src.models.PlatformDailyData` instance.
        """
