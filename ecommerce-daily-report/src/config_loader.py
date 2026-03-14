"""
Configuration loader for ecommerce-daily-report.

Reads ``config/config.yaml``, resolves ``enc:``-prefixed Fernet-encrypted
values using the ``ECOMMERCE_ENCRYPTION_KEY`` environment variable, and
returns a fully-typed :class:`AppConfig` dataclass.

Encryption key management
--------------------------
Generate a key once and store it in your environment::

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Then encrypt a secret::

    python -c "
    from cryptography.fernet import Fernet
    import os, base64
    key = os.environ['ECOMMERCE_ENCRYPTION_KEY'].encode()
    f = Fernet(key)
    print('enc:' + f.encrypt(b'my-secret').decode())
    "

Place the ``enc:…`` string in config.yaml.  At runtime the loader decrypts it
transparently.  If the env-var is absent the raw ``enc:…`` string is used as-is
(with a warning) so the app can still start in development without a key.
"""

import logging
import os
import warnings
from datetime import date
from typing import Any, Dict, List, Optional

import yaml

from src.models import AppConfig, CollectorConfig

logger = logging.getLogger("ecommerce_daily_report.config_loader")

# ---------------------------------------------------------------------------
# Optional Fernet import — gracefully degrade if cryptography is not installed
# ---------------------------------------------------------------------------
try:
    from cryptography.fernet import Fernet, InvalidToken  # type: ignore

    _FERNET_AVAILABLE = True
except ImportError:  # pragma: no cover
    _FERNET_AVAILABLE = False
    InvalidToken = Exception  # type: ignore


_ENC_PREFIX = "enc:"


def _get_fernet() -> Optional[Any]:
    """Return a Fernet instance if the encryption key env-var is set."""
    if not _FERNET_AVAILABLE:
        return None
    key = os.environ.get("ECOMMERCE_ENCRYPTION_KEY", "").strip()
    if not key:
        return None
    try:
        return Fernet(key.encode())
    except Exception as exc:  # noqa: BLE001
        warnings.warn(
            f"ECOMMERCE_ENCRYPTION_KEY is set but invalid: {exc}. "
            "Encrypted config values will not be decrypted.",
            stacklevel=2,
        )
        return None


def _resolve_value(raw: Any, fernet: Optional[Any]) -> Any:
    """
    If *raw* is a string starting with ``enc:`` decrypt it; otherwise return as-is.

    Non-string values (int, float, bool, list, dict, None) are returned unchanged.
    """
    if not isinstance(raw, str):
        return raw
    if not raw.startswith(_ENC_PREFIX):
        return raw

    token = raw[len(_ENC_PREFIX):]

    if fernet is None:
        warnings.warn(
            "Config contains an enc:-prefixed value but ECOMMERCE_ENCRYPTION_KEY "
            "is not set (or cryptography is not installed). "
            "Using the raw enc: string — do NOT use this in production.",
            stacklevel=3,
        )
        return raw  # return as-is so the app can still boot in dev

    try:
        return fernet.decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError(
            f"Failed to decrypt config value starting with enc:. "
            "Check that ECOMMERCE_ENCRYPTION_KEY matches the key used for encryption."
        )


def _resolve_dict(mapping: Dict[str, Any], fernet: Optional[Any]) -> Dict[str, Any]:
    """Recursively decrypt all string values in a dict."""
    return {k: _resolve_value(v, fernet) for k, v in mapping.items()}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_config(config_path: Optional[str] = None) -> AppConfig:
    """
    Load and validate the application configuration.

    Parameters
    ----------
    config_path:
        Absolute or relative path to the YAML config file.
        Defaults to ``config/config.yaml`` relative to the current working
        directory.

    Returns
    -------
    AppConfig
        A fully populated and validated :class:`AppConfig` instance.

    Raises
    ------
    FileNotFoundError
        If *config_path* does not exist.
    KeyError / ValueError
        If required fields are missing or contain invalid values.
    """
    if config_path is None:
        config_path = os.path.join(os.getcwd(), "config", "config.yaml")

    config_path = os.path.abspath(config_path)

    if not os.path.isfile(config_path):
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as fh:
        raw: Dict[str, Any] = yaml.safe_load(fh) or {}

    fernet = _get_fernet()

    # ------------------------------------------------------------------
    # app section
    # ------------------------------------------------------------------
    app_section: Dict[str, Any] = raw.get("app", {})
    _require_section(app_section, "app")

    log_level: str = str(app_section.get("log_level", "INFO")).upper()
    output_dir: str = str(app_section.get("output_dir", "output"))
    data_dir: str = str(app_section.get("data_dir", "data"))
    history_file: str = str(app_section.get("history_file", "data/sales_history.json"))
    chart_lookback_days: int = int(app_section.get("chart_lookback_days", 30))
    excel_enabled: bool = bool(app_section.get("excel_enabled", True))
    chart_enabled: bool = bool(app_section.get("chart_enabled", True))
    dingtalk_enabled: bool = bool(app_section.get("dingtalk_enabled", False))

    # Optional date override (YYYY-MM-DD string in config)
    report_date_override: Optional[date] = None
    raw_date_override = app_section.get("report_date_override")
    if raw_date_override:
        try:
            report_date_override = date.fromisoformat(str(raw_date_override))
        except ValueError as exc:
            raise ValueError(
                f"app.report_date_override must be YYYY-MM-DD, got: {raw_date_override!r}"
            ) from exc

    # ------------------------------------------------------------------
    # fx_rates section
    # ------------------------------------------------------------------
    fx_rates_raw: Dict[str, Any] = raw.get("fx_rates", {})
    fx_rates: Dict[str, float] = {k: float(v) for k, v in fx_rates_raw.items()}
    if not fx_rates:
        warnings.warn("No fx_rates defined in config — all currencies will be treated as USD.", stacklevel=2)

    # ------------------------------------------------------------------
    # dingtalk section
    # ------------------------------------------------------------------
    dingtalk_section: Dict[str, Any] = raw.get("dingtalk", {})
    webhook_url: str = _resolve_value(
        str(dingtalk_section.get("webhook_url", "")), fernet
    )
    dingtalk_secret: Optional[str] = _resolve_value(
        dingtalk_section.get("secret"), fernet
    ) or None

    if dingtalk_enabled and not webhook_url:
        warnings.warn(
            "dingtalk_enabled is true but dingtalk.webhook_url is empty. "
            "DingTalk notifications will be skipped.",
            stacklevel=2,
        )

    # ------------------------------------------------------------------
    # collectors section
    # ------------------------------------------------------------------
    collectors_raw: List[Dict[str, Any]] = raw.get("collectors", [])
    if not isinstance(collectors_raw, list):
        raise ValueError("'collectors' must be a list in config.yaml")

    collectors: List[CollectorConfig] = []
    for idx, col in enumerate(collectors_raw):
        platform = col.get("platform")
        if not platform:
            raise ValueError(f"collectors[{idx}] is missing 'platform' field")

        credentials_raw: Dict[str, Any] = col.get("credentials", {})
        credentials: Dict[str, str] = {
            k: _resolve_value(str(v), fernet)
            for k, v in credentials_raw.items()
        }

        collectors.append(
            CollectorConfig(
                platform=str(platform),
                enabled=bool(col.get("enabled", True)),
                use_mock=bool(col.get("use_mock", False)),
                credentials=credentials,
                rate_limit_rps=float(col.get("rate_limit_rps", 1.0)),
                max_retries=int(col.get("max_retries", 3)),
                retry_backoff_seconds=float(col.get("retry_backoff_seconds", 2.0)),
            )
        )

    logger.debug(
        "Config loaded from %s — %d collector(s) defined.", config_path, len(collectors)
    )

    return AppConfig(
        output_dir=output_dir,
        data_dir=data_dir,
        log_level=log_level,
        collectors=collectors,
        dingtalk_webhook_url=webhook_url,
        history_file=history_file,
        fx_rates=fx_rates,
        dingtalk_secret=dingtalk_secret,
        report_date_override=report_date_override,
        chart_lookback_days=chart_lookback_days,
        excel_enabled=excel_enabled,
        chart_enabled=chart_enabled,
        dingtalk_enabled=dingtalk_enabled,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _require_section(section: Any, name: str) -> None:
    """Raise ValueError if *section* is not a non-empty dict."""
    if not isinstance(section, dict):
        raise ValueError(
            f"Config section '{name}' is missing or invalid. "
            "Check your config.yaml."
        )
