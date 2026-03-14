from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional, Dict, Any


@dataclass
class ProductSales:
    product_id: str
    product_name: str
    quantity_sold: int
    revenue: float
    currency: str


@dataclass
class PlatformDailyData:
    platform: str
    report_date: date
    total_sales: float
    currency: str
    order_count: int
    average_order_value: float
    top_products: List[ProductSales]
    raw_orders: List[Dict[str, Any]]
    collected_at: datetime
    is_mock: bool = False


@dataclass
class DailyReport:
    report_date: date
    platforms: List[PlatformDailyData]
    grand_total_sales: float
    grand_total_orders: int
    grand_average_order_value: float
    generated_at: datetime
    excel_path: Optional[str] = None
    chart_path: Optional[str] = None


@dataclass
class HistoryRecord:
    report_date: str  # ISO date "YYYY-MM-DD"
    platforms: Dict[str, float]  # platform -> total_sales in USD
    grand_total: float
    order_count: int


@dataclass
class CollectorConfig:
    platform: str
    enabled: bool
    use_mock: bool
    credentials: Dict[str, str]
    rate_limit_rps: float = 1.0
    max_retries: int = 3
    retry_backoff_seconds: float = 2.0


@dataclass
class AppConfig:
    output_dir: str
    data_dir: str
    log_level: str
    collectors: List[CollectorConfig]
    dingtalk_webhook_url: str
    history_file: str
    fx_rates: Dict[str, float]
    dingtalk_secret: Optional[str] = None
    report_date_override: Optional[date] = None
    chart_lookback_days: int = 30
    excel_enabled: bool = True
    chart_enabled: bool = True
    dingtalk_enabled: bool = True
