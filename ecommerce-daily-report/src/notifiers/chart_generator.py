import os
from datetime import date
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")  # non-interactive backend — safe for servers and CI
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from ..models import HistoryRecord


# A colour cycle that works well on white backgrounds and stays distinct
_PLATFORM_COLOURS = [
    "#1f77b4",  # blue
    "#ff7f0e",  # orange
    "#2ca02c",  # green
    "#d62728",  # red
    "#9467bd",  # purple
    "#8c564b",  # brown
    "#e377c2",  # pink
    "#7f7f7f",  # grey
]


class ChartGenerator:
    """Generates a 30-day sales-trend line chart from history records."""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_trend_chart(
        self,
        history: List[HistoryRecord],
        output_dir: str,
        report_date: date,
    ) -> str:
        """Render and save a trend PNG.

        Args:
            history:     List of HistoryRecord objects (oldest → newest).
            output_dir:  Root output directory; chart saved under charts/.
            report_date: The date associated with this run (used in filename).

        Returns:
            Absolute path to the saved PNG file.
        """
        charts_dir = os.path.join(output_dir, "charts")
        os.makedirs(charts_dir, exist_ok=True)

        filename = f"trend_{report_date.strftime('%Y-%m-%d')}.png"
        filepath = os.path.join(charts_dir, filename)

        if not history:
            # Nothing to chart — write an empty placeholder so callers get a valid path
            fig, ax = plt.subplots(figsize=(12, 6))
            ax.text(
                0.5, 0.5,
                "No historical data available",
                ha="center", va="center",
                transform=ax.transAxes,
                fontsize=14, color="grey",
            )
            ax.set_title("30-Day Sales Trend", fontsize=16, fontweight="bold", pad=15)
            fig.tight_layout()
            fig.savefig(filepath, dpi=150, bbox_inches="tight")
            plt.close(fig)
            return os.path.abspath(filepath)

        # ---- Collect data ------------------------------------------------
        date_labels: List[str] = [r.report_date for r in history]
        grand_totals: List[float] = [r.grand_total for r in history]

        # Identify every platform that appears across all records
        all_platforms: Dict[str, List[float]] = {}
        for record in history:
            for platform, sales in record.platforms.items():
                if platform not in all_platforms:
                    all_platforms[platform] = []

        # Align per-platform series with date_labels (fill 0 for missing dates)
        date_index = {r.report_date: i for i, r in enumerate(history)}
        for platform in all_platforms:
            series = [0.0] * len(history)
            for record in history:
                idx = date_index[record.report_date]
                series[idx] = record.platforms.get(platform, 0.0)
            all_platforms[platform] = series

        # ---- Plot --------------------------------------------------------
        fig, ax = plt.subplots(figsize=(12, 6))

        x = range(len(date_labels))

        # Per-platform coloured lines
        for i, (platform, values) in enumerate(sorted(all_platforms.items())):
            colour = _PLATFORM_COLOURS[i % len(_PLATFORM_COLOURS)]
            ax.plot(
                x, values,
                label=platform,
                color=colour,
                linewidth=2,
                marker="o",
                markersize=4,
            )

        # Grand total — bold black line on top
        ax.plot(
            x, grand_totals,
            label="Grand Total",
            color="black",
            linewidth=3,
            linestyle="--",
            marker="s",
            markersize=5,
            zorder=10,
        )

        # ---- Formatting --------------------------------------------------
        ax.set_xticks(list(x))
        ax.set_xticklabels(date_labels, rotation=45, ha="right", fontsize=9)

        ax.yaxis.set_major_formatter(
            mticker.FuncFormatter(lambda val, _: f"${val:,.0f}")
        )
        ax.set_ylabel("Sales (USD)", fontsize=12)
        ax.set_xlabel("Date", fontsize=12)
        ax.set_title("30-Day Sales Trend", fontsize=16, fontweight="bold", pad=15)

        ax.legend(loc="upper left", framealpha=0.9)
        ax.grid(True, linestyle="--", linewidth=0.6, alpha=0.7)
        ax.set_xlim(-0.5, len(date_labels) - 0.5)

        # Ensure y-axis starts at 0 unless all values are negative (unlikely)
        if min(grand_totals + [v for vals in all_platforms.values() for v in vals]) >= 0:
            ax.set_ylim(bottom=0)

        fig.tight_layout()
        fig.savefig(filepath, dpi=150, bbox_inches="tight")
        plt.close(fig)

        return os.path.abspath(filepath)
