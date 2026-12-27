"""Offline recovery semantics, deliberately NOT a traffic enforcement feature."""

import datetime as dt
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .errors import RecoveryError
from .models import StrictModel, aware_time


class QuotaSnapshot(StrictModel):
    schema_version: Literal[1] = 1
    cycle_id: str = Field(min_length=1, max_length=64)
    cycle_start_utc: str
    cycle_end_utc: str
    sampled_utc: str
    timezone: str = "UTC"
    limit_bytes: int = Field(ge=0)
    used_bytes: int = Field(ge=0)
    clean_checkpoint: bool

    _times = field_validator("cycle_start_utc", "cycle_end_utc", "sampled_utc")(aware_time)

    @model_validator(mode="after")
    def cycle(self):
        from zoneinfo import ZoneInfo

        if self.timezone != "UTC":
            try:
                ZoneInfo(self.timezone)
            except KeyError as exc:
                raise ValueError("timezone database unavailable or zone unknown") from exc
        start, end, sample = map(
            dt.datetime.fromisoformat, (self.cycle_start_utc, self.cycle_end_utc, self.sampled_utc)
        )
        if not start <= sample < end:
            raise ValueError("sample must belong to a positive cycle")
        return self


def recovery_decision(snapshot: QuotaSnapshot, policy: str, *, now=None, reset_limit=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    sample, end = map(dt.datetime.fromisoformat, (snapshot.sampled_utc, snapshot.cycle_end_utc))
    if sample > now:
        raise RecoveryError("CONFIG_INVALID")
    result = {
        "enforcement_implemented": False,
        "applied": False,
        "policy": policy,
        "snapshot_age_seconds": int((now - sample).total_seconds()),
        "cycle_id": snapshot.cycle_id,
        "requires_explicit_apply": True,
    }
    if policy == "conservative":
        # A backup cannot bound traffic consumed after its sample, even if it
        # was clean. Fail closed instead of silently restoring stale credit.
        return {**result, "remaining_bytes": 0, "reason": "POST_SNAPSHOT_USAGE_UNKNOWN"}
    if policy == "accept_snapshot":
        if end <= now or not snapshot.clean_checkpoint:
            raise RecoveryError("QUOTA_REVIEW_REQUIRED")
        return {
            **result,
            "remaining_bytes": max(0, snapshot.limit_bytes - snapshot.used_bytes),
            "reason": "STALE_USAGE_EXPLICITLY_ACCEPTED",
            "may_overgrant": True,
        }
    if policy == "reset":
        if type(reset_limit) is not int or reset_limit < 0:
            raise RecoveryError("CONFIG_INVALID")
        return {
            **result,
            "remaining_bytes": reset_limit,
            "new_cycle_required": True,
            "reason": "EXPLICIT_RESET_PLAN",
        }
    raise RecoveryError("CONFIG_INVALID")
