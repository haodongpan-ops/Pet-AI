import hashlib
import hmac
import json
import time
import urllib.parse
from base64 import b64encode
from typing import Optional

import requests

from ..models import DailyReport


class DingTalkNotifier:
    """Sends a formatted Markdown report card to a DingTalk custom robot webhook."""

    _MAX_RETRIES = 3
    _RETRY_BACKOFF = 2  # seconds between retries

    def __init__(self, webhook_url: str, secret: Optional[str] = None) -> None:
        """
        Args:
            webhook_url: Full DingTalk webhook URL (including access_token).
            secret:      Optional signing secret for the robot (adds HMAC-SHA256 sig).
        """
        self.webhook_url = webhook_url
        self.secret = secret

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def send_report(
        self,
        report: DailyReport,
        chart_path: Optional[str] = None,
    ) -> bool:
        """Build and POST the daily report message.

        Retries up to 3 times on HTTP/network failure with a 2-second backoff.

        Args:
            report:     The DailyReport to serialise into Markdown.
            chart_path: Local path to the chart PNG (mentioned in the message
                        but DingTalk Markdown cannot embed local files directly).

        Returns:
            True if the message was accepted (HTTP 200 + errcode 0), else False.
        """
        markdown_text = self._build_markdown(report, chart_path)
        target_url = self._sign_url() if self.secret else self.webhook_url

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": f"Daily Sales Report {report.report_date}",
                "text": markdown_text,
            },
        }

        for attempt in range(1, self._MAX_RETRIES + 1):
            try:
                response = requests.post(
                    target_url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    timeout=15,
                )
                response.raise_for_status()
                result = response.json()
                if result.get("errcode", -1) == 0:
                    return True
                print(
                    f"[DingTalkNotifier] DingTalk API error "
                    f"(attempt {attempt}/{self._MAX_RETRIES}): {result}"
                )
            except requests.RequestException as exc:
                print(
                    f"[DingTalkNotifier] Request failed "
                    f"(attempt {attempt}/{self._MAX_RETRIES}): {exc}"
                )

            if attempt < self._MAX_RETRIES:
                time.sleep(self._RETRY_BACKOFF)

        print("[DingTalkNotifier] All retries exhausted. Message not delivered.")
        return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_markdown(
        self,
        report: DailyReport,
        chart_path: Optional[str] = None,
    ) -> str:
        """Compose the Markdown body for the DingTalk card."""
        date_str = report.report_date.strftime("%Y-%m-%d")
        lines: list[str] = []

        # ---- Header ----
        lines.append(f"## Daily Sales Report — {date_str}\n")

        # ---- MOCK warning (shown prominently if any platform uses mock data) ----
        mock_platforms = [p.platform for p in report.platforms if p.is_mock]
        if mock_platforms:
            lines.append(
                f"> ⚠️ **[MOCK DATA]** The following platforms are using simulated data: "
                f"{', '.join(mock_platforms)}\n"
            )

        # ---- Summary table ----
        lines.append("### Summary\n")
        lines.append("| Platform | Sales (USD) | Orders | Avg Order Value |")
        lines.append("|---|---|---|---|")
        for platform in report.platforms:
            mock_tag = " *(mock)*" if platform.is_mock else ""
            avg = (
                platform.total_sales / platform.order_count
                if platform.order_count > 0
                else 0.0
            )
            lines.append(
                f"| {platform.platform}{mock_tag} "
                f"| ${platform.total_sales:,.2f} "
                f"| {platform.order_count:,} "
                f"| ${avg:,.2f} |"
            )
        lines.append(
            f"| **TOTAL** "
            f"| **${report.grand_total_sales:,.2f}** "
            f"| **{report.grand_total_orders:,}** "
            f"| **${report.grand_average_order_value:,.2f}** |"
        )
        lines.append("")

        # ---- Top products ----
        lines.append("### Top Products\n")
        # Collect up to top-5 per platform, then sort by revenue and take top 10
        all_products = []
        for platform in report.platforms:
            for product in platform.top_products[:5]:
                all_products.append((platform.platform, product))
        all_products.sort(key=lambda x: x[1].revenue, reverse=True)
        top_products = all_products[:10]

        if top_products:
            for rank, (platform_name, product) in enumerate(top_products, start=1):
                lines.append(
                    f"{rank}. **{product.product_name}** ({platform_name}) — "
                    f"{product.quantity_sold} units @ "
                    f"{product.revenue:,.2f} {product.currency}"
                )
        else:
            lines.append("*No product data available.*")
        lines.append("")

        # ---- Chart note ----
        if chart_path:
            lines.append(f"*Trend chart saved to:* `{chart_path}`\n")

        # ---- Footer ----
        generated = report.generated_at.strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"\n---\n*Generated at {generated}*")

        return "\n".join(lines)

    def _sign_url(self) -> str:
        """Return the webhook URL with an HMAC-SHA256 timestamp signature appended.

        DingTalk signing formula:
            string_to_sign = f"{timestamp}\\n{secret}"
            sign = base64( hmac-sha256( secret, string_to_sign ) )
        """
        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(b64encode(hmac_code))
        return f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"
