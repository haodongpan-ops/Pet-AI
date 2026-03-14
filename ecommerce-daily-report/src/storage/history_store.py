"""
Persistent sales-history store.

Reads and writes a JSON file that contains a list of daily aggregates.
All writes are atomic: data is first written to a ``.tmp`` sibling file
and then renamed into place via ``os.replace()``, so a crash during a
write never leaves the history file in a corrupt state.
"""

import json
import logging
import os
from datetime import date
from typing import List

from src.models import DailyReport, HistoryRecord

logger = logging.getLogger("ecommerce_daily_report.history_store")


class HistoryStore:
    """
    Append-only, file-backed store for :class:`~src.models.HistoryRecord` objects.

    Parameters
    ----------
    file_path:
        Absolute (or relative to cwd) path to the JSON history file.
        The file is created with an empty list ``[]`` if it does not exist.
    """

    def __init__(self, file_path: str) -> None:
        self.file_path = os.path.abspath(file_path)
        self._ensure_file()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def load(self) -> List[HistoryRecord]:
        """
        Read the history file and return all records.

        Returns
        -------
        List[HistoryRecord]
            Records in the order they are stored in the file (typically
            ascending by date, but not guaranteed unless you call
            :meth:`get_last_n_days`).
        """
        try:
            with open(self.file_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except json.JSONDecodeError as exc:
            logger.error("History file is corrupt (%s): %s", self.file_path, exc)
            raise

        if not isinstance(raw, list):
            raise ValueError(
                f"History file must contain a JSON array, got: {type(raw).__name__}"
            )

        records: List[HistoryRecord] = []
        for item in raw:
            try:
                records.append(
                    HistoryRecord(
                        report_date=str(item["report_date"]),
                        platforms={k: float(v) for k, v in item.get("platforms", {}).items()},
                        grand_total=float(item["grand_total"]),
                        order_count=int(item["order_count"]),
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("Skipping malformed history record %r: %s", item, exc)

        return records

    def append(self, report: DailyReport) -> None:
        """
        Append (or update) the record for *report*'s date and persist atomically.

        If a record for the same date already exists it is replaced (idempotent
        re-run behaviour).

        Parameters
        ----------
        report:
            The :class:`~src.models.DailyReport` to persist.
        """
        date_key: str = report.report_date.isoformat()

        # Build platform breakdown in USD
        platforms_usd: dict[str, float] = {}
        for pdata in report.platforms:
            platforms_usd[pdata.platform] = round(pdata.total_sales, 4)

        new_record = HistoryRecord(
            report_date=date_key,
            platforms=platforms_usd,
            grand_total=round(report.grand_total_sales, 4),
            order_count=report.grand_total_orders,
        )

        # Load existing records, drop any with the same date (deduplicate), append new
        existing = self.load()
        deduped = [r for r in existing if r.report_date != date_key]
        deduped.append(new_record)

        # Sort ascending by date string (ISO dates sort lexicographically)
        deduped.sort(key=lambda r: r.report_date)

        self._atomic_write(deduped)
        logger.info("History updated: %s (%d total records)", date_key, len(deduped))

    def get_last_n_days(self, n: int = 30) -> List[HistoryRecord]:
        """
        Return the last *n* records sorted in ascending date order.

        Parameters
        ----------
        n:
            Number of most-recent records to return. Defaults to 30.

        Returns
        -------
        List[HistoryRecord]
            At most *n* records, oldest-first.
        """
        all_records = self.load()
        # Records are already sorted ascending after every write; sort again
        # defensively in case the file was edited externally.
        sorted_records = sorted(all_records, key=lambda r: r.report_date)
        return sorted_records[-n:]

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _ensure_file(self) -> None:
        """Create the history file with ``[]`` if it does not exist."""
        directory = os.path.dirname(self.file_path)
        if directory:
            os.makedirs(directory, exist_ok=True)

        if not os.path.exists(self.file_path):
            logger.info("Creating new history file: %s", self.file_path)
            self._write_json(self.file_path, [])

    def _atomic_write(self, records: List[HistoryRecord]) -> None:
        """Write *records* atomically using a temp file + os.replace()."""
        tmp_path = self.file_path + ".tmp"
        payload = [self._record_to_dict(r) for r in records]
        self._write_json(tmp_path, payload)
        os.replace(tmp_path, self.file_path)

    @staticmethod
    def _write_json(path: str, data: object) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")  # trailing newline for POSIX hygiene

    @staticmethod
    def _record_to_dict(record: HistoryRecord) -> dict:
        return {
            "report_date": record.report_date,
            "platforms": record.platforms,
            "grand_total": record.grand_total,
            "order_count": record.order_count,
        }
