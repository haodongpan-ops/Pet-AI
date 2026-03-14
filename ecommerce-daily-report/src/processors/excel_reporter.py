import os
from datetime import date
from typing import List, Tuple

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..models import DailyReport, ProductSales


# ---------------------------------------------------------------------------
# Colour palette (openpyxl uses ARGB hex strings without the leading '#')
# ---------------------------------------------------------------------------
_HEADER_FILL = PatternFill("solid", fgColor="2F5496")   # dark blue
_ALT_ROW_FILL = PatternFill("solid", fgColor="DCE6F1")  # light blue
_TOTAL_FILL = PatternFill("solid", fgColor="F4B942")    # amber / gold
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFF")

_HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
_TITLE_FONT = Font(name="Calibri", bold=True, size=14)
_TOTAL_FONT = Font(name="Calibri", bold=True, size=11)
_BODY_FONT = Font(name="Calibri", size=11)

_CENTER = Alignment(horizontal="center", vertical="center")
_LEFT = Alignment(horizontal="left", vertical="center")


class ExcelReporter:
    """Generates a styled .xlsx report from a DailyReport."""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, report: DailyReport, output_dir: str) -> str:
        """Write the Excel report to *output_dir*/daily_reports/.

        Args:
            report:     The daily report to serialise.
            output_dir: Root output directory (created if absent).

        Returns:
            Absolute path to the written .xlsx file.
        """
        reports_dir = os.path.join(output_dir, "daily_reports")
        os.makedirs(reports_dir, exist_ok=True)

        filename = f"sales_report_{report.report_date.strftime('%Y-%m-%d')}.xlsx"
        filepath = os.path.join(reports_dir, filename)

        wb = openpyxl.Workbook()

        self._build_summary_sheet(wb, report)
        self._build_top_products_sheet(wb, report)

        # Remove the default empty sheet that openpyxl adds when using Workbook()
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]

        wb.save(filepath)
        return os.path.abspath(filepath)

    # ------------------------------------------------------------------
    # Sheet builders
    # ------------------------------------------------------------------

    def _build_summary_sheet(self, wb: openpyxl.Workbook, report: DailyReport) -> None:
        ws = wb.create_sheet("Summary")

        date_str = report.report_date.strftime("%Y-%m-%d")

        # -- Title row --
        ws.merge_cells("A1:E1")
        title_cell = ws["A1"]
        title_cell.value = f"E-Commerce Daily Sales Report - {date_str}"
        title_cell.font = _TITLE_FONT
        title_cell.alignment = _CENTER
        ws.row_dimensions[1].height = 28

        # -- Header row --
        headers = [
            "Platform",
            "Total Sales (USD)",
            "Orders",
            "Avg Order Value",
            "Mock Data?",
        ]
        header_row = 2
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=header_row, column=col_idx, value=header)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.alignment = _CENTER
        ws.row_dimensions[header_row].height = 20

        # -- Data rows --
        for row_idx, platform in enumerate(report.platforms, start=1):
            row_num = header_row + row_idx
            fill = _ALT_ROW_FILL if row_idx % 2 == 0 else _WHITE_FILL

            # Convert platform total to USD for display
            usd_sales = platform.total_sales  # already stored as-is; aggregator handles USD
            avg_order = (
                usd_sales / platform.order_count if platform.order_count > 0 else 0.0
            )

            values = [
                platform.platform,
                round(usd_sales, 2),
                platform.order_count,
                round(avg_order, 2),
                "Yes" if platform.is_mock else "No",
            ]
            for col_idx, value in enumerate(values, start=1):
                cell = ws.cell(row=row_num, column=col_idx, value=value)
                cell.font = _BODY_FONT
                cell.fill = fill
                cell.alignment = _LEFT if col_idx == 1 else _CENTER

        # -- Grand total row --
        total_row = header_row + len(report.platforms) + 1
        avg_total = (
            report.grand_total_sales / report.grand_total_orders
            if report.grand_total_orders > 0
            else 0.0
        )
        total_values = [
            "GRAND TOTAL",
            round(report.grand_total_sales, 2),
            report.grand_total_orders,
            round(avg_total, 2),
            "",
        ]
        for col_idx, value in enumerate(total_values, start=1):
            cell = ws.cell(row=total_row, column=col_idx, value=value)
            cell.font = _TOTAL_FONT
            cell.fill = _TOTAL_FILL
            cell.alignment = _LEFT if col_idx == 1 else _CENTER

        # -- Column widths --
        col_widths = [20, 20, 12, 20, 12]
        for col_idx, width in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = width

    def _build_top_products_sheet(
        self, wb: openpyxl.Workbook, report: DailyReport
    ) -> None:
        ws = wb.create_sheet("Top Products")

        headers = ["Rank", "Platform", "Product Name", "Qty Sold", "Revenue", "Currency"]
        header_row = 1
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=header_row, column=col_idx, value=header)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.alignment = _CENTER
        ws.row_dimensions[header_row].height = 20

        # Gather all top products from every platform and sort by revenue desc
        all_products: List[Tuple[str, ProductSales]] = []
        for platform in report.platforms:
            for product in platform.top_products[:5]:
                all_products.append((platform.platform, product))

        all_products.sort(key=lambda x: x[1].revenue, reverse=True)

        for rank, (platform_name, product) in enumerate(all_products, start=1):
            row_num = header_row + rank
            fill = _ALT_ROW_FILL if rank % 2 == 0 else _WHITE_FILL
            values = [
                rank,
                platform_name,
                product.product_name,
                product.quantity_sold,
                round(product.revenue, 2),
                product.currency,
            ]
            for col_idx, value in enumerate(values, start=1):
                cell = ws.cell(row=row_num, column=col_idx, value=value)
                cell.font = _BODY_FONT
                cell.fill = fill
                cell.alignment = _LEFT if col_idx == 3 else _CENTER

        # -- Column widths --
        col_widths = [8, 18, 30, 12, 14, 12]
        for col_idx, width in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = width
