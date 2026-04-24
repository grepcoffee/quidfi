from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal


def compute_import_hash(
    account_id: str,
    tx_date: date,
    amount: Decimal,
    payee: str,
    memo: str = "",
) -> str:
    """Deterministic SHA-256 hash for deduplication on import.

    Same transaction imported twice produces the same hash, allowing the
    repository to skip duplicates rather than creating double entries.
    """
    raw = "|".join([
        str(account_id),
        tx_date.isoformat(),
        str(amount.normalize()),
        payee.strip().lower(),
        memo.strip().lower(),
    ])
    return hashlib.sha256(raw.encode()).hexdigest()
