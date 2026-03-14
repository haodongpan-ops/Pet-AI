#!/usr/bin/env python3
"""
E-Commerce Daily Sales Report Generator

Usage:
  python src/daily_report.py                          # run for yesterday
  python src/daily_report.py --date 2026-03-13        # specific date
  python src/daily_report.py --date 2026-03-13 --dry-run  # skip DingTalk push
  python src/daily_report.py --schedule               # run in scheduled mode (daily 09:00)
"""

import argparse
import sys
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path

# ensure project root is in path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.logger import get_logger
from src.models import AppConfig, PlatformDailyData
from src.collectors import get_collector
from src.processors.aggregator import DataAggregator
from src.processors.excel_reporter import ExcelReporter
from src.storage.history_store import HistoryStore
from src.notifiers.chart_generator import ChartGenerator
from src.notifiers.dingtalk_notifier import DingTalkNotifier


def _collect_platform(collector_cfg, report_date, logger):
    """
    Worker function executed in a thread pool.

    Returns a PlatformDailyData on success, or None on failure (exception is
    logged but not re-raised so other platforms can still complete).
    """
    platform = collector_cfg.platform
    try:
        collector = get_collector(collector_cfg)
        data = collector.collect(report_date)
        mock_tag = " [MOCK]" if data.is_mock else ""
        logger.info(
            "Collected %s%s: sales=%.2f %s, orders=%d",
            platform,
            mock_tag,
            data.total_sales,
            data.currency,
            data.order_count,
        )
        return data
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to collect data for platform '%s': %s", platform, exc)
        return None


def run(
    config_path: str | None = None,
    report_date: date | None = None,
    dry_run: bool = False,
) -> bool:
    """
    Execute a full end-to-end daily report run.

    Parameters
    ----------
    config_path:
        Path to the YAML config file.  Defaults to ``config/config.yaml``
        relative to the current working directory.
    report_date:
        The calendar date to report on.  When *None* and no override is set
        in the config, defaults to yesterday.
    dry_run:
        When *True* the DingTalk push step is skipped even if it is enabled
        in the config.

    Returns
    -------
    bool
        *True* if the run completed without fatal errors, *False* otherwise.
    """
    # ------------------------------------------------------------------
    # 1. Load configuration
    # ------------------------------------------------------------------
    try:
        config: AppConfig = load_config(config_path)
    except Exception as exc:
        # Logger isn't set up yet — fall back to stderr
        print(f"[FATAL] Failed to load configuration: {exc}", file=sys.stderr)
        return False

    # ------------------------------------------------------------------
    # 2. Set up logger
    # ------------------------------------------------------------------
    log_dir = os.path.join(str(PROJECT_ROOT), config.output_dir, "..", "logs")
    # Prefer a logs/ dir at project root level
    log_dir = os.path.normpath(os.path.join(str(PROJECT_ROOT), "logs"))
    logger = get_logger(
        name="ecommerce_daily_report",
        log_level=config.log_level,
        log_dir=log_dir,
    )
    logger.info("=== E-Commerce Daily Report starting ===")
    if dry_run:
        logger.info("DRY-RUN mode: DingTalk notification will be skipped.")

    # ------------------------------------------------------------------
    # 3. Ensure output directories exist
    # ------------------------------------------------------------------
    output_dir = os.path.normpath(os.path.join(str(PROJECT_ROOT), config.output_dir))
    data_dir = os.path.normpath(os.path.join(str(PROJECT_ROOT), config.data_dir))
    history_file = os.path.normpath(os.path.join(str(PROJECT_ROOT), config.history_file))
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(os.path.join(output_dir, "daily_reports"), exist_ok=True)
    os.makedirs(os.path.join(output_dir, "charts"), exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)
    logger.debug("Output dir: %s", output_dir)

    # ------------------------------------------------------------------
    # 4. Determine report date (CLI arg > config override > yesterday)
    # ------------------------------------------------------------------
    if report_date is None:
        if config.report_date_override is not None:
            report_date = config.report_date_override
            logger.info("Using config report_date_override: %s", report_date)
        else:
            report_date = date.today() - timedelta(days=1)
            logger.info("No date specified — defaulting to yesterday: %s", report_date)
    else:
        logger.info("Report date: %s (from CLI)", report_date)

    # ------------------------------------------------------------------
    # 5. Collect platform data in parallel (one thread per enabled collector)
    # ------------------------------------------------------------------
    enabled_collectors = [c for c in config.collectors if c.enabled]
    if not enabled_collectors:
        logger.warning("No collectors are enabled — nothing to collect.")

    platform_results: list[PlatformDailyData] = []

    logger.info(
        "Collecting from %d platform(s) using up to 4 threads: %s",
        len(enabled_collectors),
        [c.platform for c in enabled_collectors],
    )

    with ThreadPoolExecutor(max_workers=4) as executor:
        future_to_platform = {
            executor.submit(_collect_platform, cfg, report_date, logger): cfg.platform
            for cfg in enabled_collectors
        }

        for future in as_completed(future_to_platform):
            platform_name = future_to_platform[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    "Unexpected error from collector thread for '%s': %s",
                    platform_name,
                    exc,
                )
                result = None

            if result is not None:
                platform_results.append(result)
            else:
                logger.warning(
                    "Platform '%s' returned no data — it will be excluded from the report.",
                    platform_name,
                )

    if not platform_results:
        logger.error("All collectors failed — cannot generate a report.")
        return False

    logger.info(
        "Collection complete: %d of %d platform(s) succeeded.",
        len(platform_results),
        len(enabled_collectors),
    )

    # ------------------------------------------------------------------
    # 6. Log per-platform summary
    # ------------------------------------------------------------------
    for pdata in platform_results:
        mock_label = " (mock)" if pdata.is_mock else " (real)"
        logger.info(
            "  %-12s%s  sales=%.2f %s  orders=%d",
            pdata.platform,
            mock_label,
            pdata.total_sales,
            pdata.currency,
            pdata.order_count,
        )

    # ------------------------------------------------------------------
    # 7. Aggregate across all platforms (convert to USD)
    # ------------------------------------------------------------------
    try:
        aggregator = DataAggregator(config.fx_rates)
        report = aggregator.aggregate(platform_results, report_date)
        logger.info(
            "Aggregated report: grand_total=%.2f USD, orders=%d",
            report.grand_total_sales,
            report.grand_total_orders,
        )
    except Exception as exc:
        logger.error("Aggregation failed: %s", exc)
        return False

    # ------------------------------------------------------------------
    # 8. Persist to history store
    # ------------------------------------------------------------------
    try:
        history_store = HistoryStore(history_file)
        history_store.append(report)
        logger.info("Report appended to history store: %s", history_file)
    except Exception as exc:
        logger.error("Failed to update history store: %s", exc)
        # Not fatal — continue to other outputs

    # ------------------------------------------------------------------
    # 9. Excel report
    # ------------------------------------------------------------------
    if config.excel_enabled:
        try:
            reporter = ExcelReporter()
            excel_path = reporter.generate(report, output_dir)
            report.excel_path = excel_path
            logger.info("Excel report written: %s", excel_path)
        except Exception as exc:
            logger.error("Excel report generation failed: %s", exc)
    else:
        logger.info("Excel reporting is disabled in config.")

    # ------------------------------------------------------------------
    # 10. Trend chart
    # ------------------------------------------------------------------
    if config.chart_enabled:
        try:
            history_store = HistoryStore(history_file)
            history_records = history_store.get_last_n_days(config.chart_lookback_days)
            chart_gen = ChartGenerator()
            chart_path = chart_gen.generate_trend_chart(
                history=history_records,
                output_dir=output_dir,
                report_date=report_date,
            )
            report.chart_path = chart_path
            logger.info(
                "Trend chart written (%d days of history): %s",
                len(history_records),
                chart_path,
            )
        except Exception as exc:
            logger.error("Chart generation failed: %s", exc)
    else:
        logger.info("Chart generation is disabled in config.")

    # ------------------------------------------------------------------
    # 11. DingTalk notification
    # ------------------------------------------------------------------
    if config.dingtalk_enabled and not dry_run:
        if not config.dingtalk_webhook_url:
            logger.warning(
                "DingTalk is enabled but webhook_url is empty — skipping notification."
            )
        else:
            try:
                notifier = DingTalkNotifier(
                    webhook_url=config.dingtalk_webhook_url,
                    secret=config.dingtalk_secret,
                )
                success = notifier.send_report(
                    report=report,
                    chart_path=report.chart_path,
                )
                if success:
                    logger.info("DingTalk notification sent successfully.")
                else:
                    logger.warning("DingTalk notification was not delivered (all retries exhausted).")
            except Exception as exc:
                logger.error("DingTalk notification failed: %s", exc)
    elif dry_run and config.dingtalk_enabled:
        logger.info("DRY-RUN: skipping DingTalk notification.")
    else:
        logger.info("DingTalk notifications are disabled in config.")

    # ------------------------------------------------------------------
    # 12. Print summary to stdout
    # ------------------------------------------------------------------
    _print_summary(report, dry_run)

    logger.info("=== E-Commerce Daily Report complete ===")
    return True


def _print_summary(report, dry_run: bool) -> None:
    """Print a human-readable summary table to stdout."""
    sep = "-" * 60
    date_str = report.report_date.strftime("%Y-%m-%d")
    print()
    print(sep)
    print(f"  Daily Sales Report — {date_str}")
    print(sep)
    print(f"  {'Platform':<14} {'Sales (USD)':>14} {'Orders':>8} {'Avg Order':>12}")
    print(f"  {'-'*14} {'-'*14} {'-'*8} {'-'*12}")
    for pdata in report.platforms:
        mock_tag = "*" if pdata.is_mock else " "
        avg = pdata.total_sales / pdata.order_count if pdata.order_count > 0 else 0.0
        print(
            f"  {pdata.platform:<13}{mock_tag} "
            f"{pdata.total_sales:>14,.2f} "
            f"{pdata.order_count:>8,} "
            f"{avg:>12,.2f}"
        )
    print(f"  {'-'*14} {'-'*14} {'-'*8} {'-'*12}")
    avg_total = (
        report.grand_total_sales / report.grand_total_orders
        if report.grand_total_orders > 0
        else 0.0
    )
    print(
        f"  {'GRAND TOTAL':<14} "
        f"{report.grand_total_sales:>14,.2f} "
        f"{report.grand_total_orders:>8,} "
        f"{avg_total:>12,.2f}"
    )
    print(sep)
    if any(p.is_mock for p in report.platforms):
        mock_names = [p.platform for p in report.platforms if p.is_mock]
        print(f"  * MOCK DATA: {', '.join(mock_names)}")
    if report.excel_path:
        print(f"  Excel  : {report.excel_path}")
    if report.chart_path:
        print(f"  Chart  : {report.chart_path}")
    if dry_run:
        print("  DingTalk: skipped (dry-run)")
    print(f"  Generated at: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    print(sep)
    print()


def _parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="E-Commerce Daily Sales Report Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/daily_report.py
  python src/daily_report.py --date 2026-03-13
  python src/daily_report.py --date 2026-03-13 --dry-run
  python src/daily_report.py --schedule
  python src/daily_report.py --config /etc/myapp/config.yaml --dry-run
        """,
    )
    parser.add_argument(
        "--date",
        metavar="YYYY-MM-DD",
        help="Report date (defaults to yesterday).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Collect, aggregate and write outputs but skip DingTalk push.",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        default=False,
        help="Run in scheduler mode: execute daily at 09:00 and keep running.",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        help="Path to config.yaml (defaults to config/config.yaml).",
    )
    return parser.parse_args(argv)


def _scheduled_job(config_path: str | None, dry_run: bool) -> None:
    """Wrapper called by the schedule library each day at 09:00."""
    logger = get_logger("ecommerce_daily_report")
    logger.info("Scheduled job triggered at %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    try:
        success = run(config_path=config_path, dry_run=dry_run)
        if not success:
            logger.error("Scheduled run completed with errors.")
    except Exception as exc:  # noqa: BLE001
        logger.error("Unhandled exception in scheduled job: %s", exc)


def main(argv=None) -> int:
    """
    Entry point.

    Returns an exit code (0 = success, 1 = failure).
    """
    args = _parse_args(argv)

    # Parse --date
    report_date: date | None = None
    if args.date:
        try:
            report_date = date.fromisoformat(args.date)
        except ValueError:
            print(
                f"[ERROR] Invalid date format '{args.date}'. Expected YYYY-MM-DD.",
                file=sys.stderr,
            )
            return 1

    # ------------------------------------------------------------------
    # Scheduled mode — run once immediately, then repeat daily at 09:00
    # ------------------------------------------------------------------
    if args.schedule:
        try:
            import schedule  # type: ignore
            import time as _time
        except ImportError:
            print(
                "[ERROR] The 'schedule' package is required for --schedule mode.\n"
                "Install it with:  pip install schedule",
                file=sys.stderr,
            )
            return 1

        logger = get_logger("ecommerce_daily_report")
        logger.info(
            "Scheduler mode active — running daily at 09:00. Press Ctrl+C to stop."
        )

        # Run once immediately so the operator can verify everything works
        _scheduled_job(config_path=args.config, dry_run=args.dry_run)

        schedule.every().day.at("09:00").do(
            _scheduled_job,
            config_path=args.config,
            dry_run=args.dry_run,
        )

        try:
            while True:
                schedule.run_pending()
                _time.sleep(30)  # check every 30 seconds
        except KeyboardInterrupt:
            logger.info("Scheduler stopped by user (KeyboardInterrupt).")
        return 0

    # ------------------------------------------------------------------
    # Single-shot mode
    # ------------------------------------------------------------------
    success = run(
        config_path=args.config,
        report_date=report_date,
        dry_run=args.dry_run,
    )
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
