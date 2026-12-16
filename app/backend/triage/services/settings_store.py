"""Settings an admin can change in the app (stored in the settings table; defaults below)."""
from __future__ import annotations
from sqlalchemy.orm import Session
from ..models import Setting

# key: (default, type, description)
DEFAULTS: dict[str, tuple] = {
    "retrain_holdout_days": (91, int, "Days of the newest triaged reports held out to check a retrained model against the active one"),
    "retrain_min_holdout": (50, int, "Fewest held-out triaged reports needed for the check"),
    "retrain_min_decisions": (200, int, "Fewest triaged reports needed to retrain without the base data"),
    "retrain_use_base_data": (True, bool, "Train on the base (historic) data plus triaged reports, not triaged reports alone"),
    "retrain_promote_margin": (0.0, float, "A retrained model passes the check if its Macro-F1 is at least the active model's minus this"),
    "retrain_repredict_on_activate": (True, bool, "Predict untriaged reports again when a model is activated"),
    "drift_period": ("month", str, "Period of drift snapshots: month or quarter"),
    "drift_min_reports": (30, int, "Fewest triaged reports in a period for it to count in drift checks"),
    "drift_alert_drop": (0.05, float, "Alert when a period's Macro-F1 falls this far below the model's baseline"),
    "drift_alert_oov_rise": (0.05, float, "Alert when the share of unknown words rises this far above the baseline"),
    "drift_alert_mix_shift": (0.10, float, "Alert when the mix of decided severities moves this far (total variation) from the baseline"),
    "queue_page_size": (100, int, "Reports loaded at a time in the triage queue"),
}


def get(db: Session, key: str):
    default, typ, _ = DEFAULTS[key]
    row = db.get(Setting, key)
    return typ(row.value["v"]) if row is not None else default


def all_settings(db: Session) -> list[dict]:
    return [{"key": k, "value": get(db, k), "default": d, "type": t.__name__, "description": desc}
            for k, (d, t, desc) in DEFAULTS.items()]


def put(db: Session, key: str, value):
    if key not in DEFAULTS:
        raise KeyError(key)
    _, typ, _ = DEFAULTS[key]
    if typ is bool and isinstance(value, str):
        value = value.lower() in ("1", "true", "yes", "on")
    v = typ(value)
    if typ in (int, float) and v < 0:
        raise ValueError("must not be negative")
    if key == "drift_period" and v not in ("month", "quarter"):
        raise ValueError("month or quarter")
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value={"v": v}))
    else:
        row.value = {"v": v}
    return v
