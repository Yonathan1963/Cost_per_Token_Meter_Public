"""Configuration from environment variables (12-factor)."""
from __future__ import annotations

import os
import socket
from dataclasses import dataclass, field


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv(
        "CTM_DATABASE_URL", "postgresql://ctm:ctm@localhost:5432/ctm"))
    pool_min: int = field(default_factory=lambda: int(os.getenv("CTM_POOL_MIN", "1")))
    pool_max: int = field(default_factory=lambda: int(os.getenv("CTM_POOL_MAX", "10")))
    # Set when the API connects through PgBouncer in transaction mode (no server-side prepared statements)
    disable_prepare: bool = field(default_factory=lambda: _bool("CTM_DB_DISABLE_PREPARE", False))
    # Accounts of the services: <prefix>api, <prefix>worker, <prefix>collector (accounts.py). `ctm migrate` sets their
    # rights. Required: it fails if one of them does not exist.
    db_account_prefix: str = field(default_factory=lambda: os.getenv("CTM_DB_ACCOUNT_PREFIX", "ctm_"))
    db_accounts_required: bool = field(default_factory=lambda: _bool("CTM_DB_ACCOUNTS_REQUIRED", False))
    # Token for the first operator principal, created on start-up if no operator exists.
    bootstrap_token: str | None = field(default_factory=lambda: os.getenv("CTM_BOOTSTRAP_TOKEN"))
    # Load the sample rack of the article (workbook v1.5) and demo principals on first start.
    demo: bool = field(default_factory=lambda: _bool("CTM_DEMO", False))
    # How long a statement waits for a lock before the transaction is rolled back (0 = no limit)
    lock_timeout_s: float = field(default_factory=lambda: float(os.getenv("CTM_LOCK_TIMEOUT_S", "30")))
    # Worker: how many past hours are recomputed on each run (late meter data)
    recompute_hours: int = field(default_factory=lambda: int(os.getenv("CTM_RECOMPUTE_HOURS", "3")))
    worker_interval_s: int = field(default_factory=lambda: int(os.getenv("CTM_WORKER_INTERVAL_S", "60")))
    collector_tick_s: float = field(default_factory=lambda: float(os.getenv("CTM_COLLECTOR_TICK_S", "1")))
    # Separates the advisory-lock leases of several installations that share one PostgreSQL database
    lease_namespace: str = field(default_factory=lambda: os.getenv("CTM_LEASE_NAMESPACE", ""))
    instance: str = field(default_factory=lambda: os.getenv("HOSTNAME", socket.gethostname()))
    # collector and worker: Prometheus metrics on this port (0 = off)
    metrics_port: int = field(default_factory=lambda: int(os.getenv("CTM_METRICS_PORT", "9100")))
    log_level: str = field(default_factory=lambda: os.getenv("CTM_LOG_LEVEL", "INFO"))


settings = Settings()
