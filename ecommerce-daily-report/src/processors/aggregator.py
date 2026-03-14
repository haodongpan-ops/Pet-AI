from datetime import date, datetime
from typing import Dict, List

from ..models import DailyReport, PlatformDailyData


class DataAggregator:
    """Aggregates platform sales data into a unified daily report, converting all amounts to USD."""

    def __init__(self, fx_rates: Dict[str, float]) -> None:
        """
        Args:
            fx_rates: Mapping of currency code to USD conversion rate.
                      E.g. {"USD": 1.0, "ZAR": 0.054, "GBP": 1.27}
        """
        self.fx_rates = fx_rates

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def aggregate(
        self,
        platform_data: List[PlatformDailyData],
        report_date: date,
    ) -> DailyReport:
        """Convert each platform's sales to USD and build a DailyReport.

        Args:
            platform_data: List of per-platform daily data objects.
            report_date:   The date this report covers.

        Returns:
            A fully populated DailyReport instance.
        """
        grand_total_sales: float = 0.0
        grand_total_orders: int = 0

        for platform in platform_data:
            usd_sales = self.to_usd(platform.total_sales, platform.currency)
            grand_total_sales += usd_sales
            grand_total_orders += platform.order_count

        grand_average_order_value: float = (
            grand_total_sales / grand_total_orders if grand_total_orders > 0 else 0.0
        )

        return DailyReport(
            report_date=report_date,
            platforms=list(platform_data),
            grand_total_sales=grand_total_sales,
            grand_total_orders=grand_total_orders,
            grand_average_order_value=grand_average_order_value,
            generated_at=datetime.now(),
        )

    def to_usd(self, amount: float, currency: str) -> float:
        """Convert *amount* in *currency* to USD using the stored FX rates.

        If the currency is not found in fx_rates a warning is printed and the
        original amount is returned unchanged (i.e. treated as USD).
        """
        rate = self.fx_rates.get(currency.upper())
        if rate is None:
            print(
                f"[DataAggregator] WARNING: No FX rate for '{currency}'. "
                "Treating as 1:1 with USD."
            )
            return amount
        return amount * rate
