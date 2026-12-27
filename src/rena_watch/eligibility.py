"""Conservative eligibility state machine. Windows are inclusive on Québec civil dates."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Optional


class Status(str, Enum):
    CLEAR = "confirmed eligible"
    DEFINITIVE = "confirmed definitively ineligible"
    PROVISIONAL = "confirmed provisionally ineligible"
    EXCEPTION = "authorized exception"
    UNCERTAIN = "eligibility uncertain"
    UNKNOWN = "insufficient historical data"


@dataclass(frozen=True)
class Evidence:
    start: Optional[date] = None
    scheduled_end: Optional[date] = None
    observed: Optional[date] = None
    status: Optional[str] = None
    restored_on: Optional[date] = None
    conflicting: bool = False


@dataclass(frozen=True)
class Permission:
    contract: str
    entity: str
    applies_to: str
    start: date
    end: date
    covers_rena: bool

    def applies(self, entity, contract, kind, day):
        return bool(
            self.covers_rena
            and self.entity == entity
            and self.contract == contract
            and self.applies_to == kind
            and self.start <= day <= self.end
        )


def assess(
    day, evidence, entity="", contract="", kind="award", permission=None, eligible_dates=(), stays=()
):
    if not day:
        return Status.UNKNOWN
    if evidence.conflicting:
        return Status.UNCERTAIN
    if permission and permission.applies(entity, contract, kind, day):
        return Status.EXCEPTION
    if any(start <= day <= end for start, end in stays):
        return Status.UNCERTAIN
    if day in eligible_dates:
        return Status.CLEAR
    if not evidence.start:
        return Status.UNKNOWN
    if day < evidence.start:
        return Status.UNKNOWN
    if evidence.restored_on and day >= evidence.restored_on:
        return Status.CLEAR if day == evidence.restored_on else Status.UNCERTAIN
    if evidence.scheduled_end and day > evidence.scheduled_end:
        return Status.UNKNOWN
    if day == evidence.observed:
        if evidence.status == "provisional":
            return Status.PROVISIONAL
        if evidence.status == "definitive":
            return Status.DEFINITIVE
    return Status.UNCERTAIN


def review_day(listed, definitive=True):
    """First day strictly later than 60 days. Calendar review only, no finding."""
    return listed + timedelta(days=61) if definitive and listed else None


def month_shift(d, k):
    total = d.year * 12 + d.month - 1 + k
    y, m = divmod(total, 12)
    return date(y, m + 1, min(d.day, monthrange(y, m + 1)[1]))


def scope_of_event(day, award, listing, kind, provisional=False):
    if day is None or listing is None:
        return "undated"
    if kind in {"payment", "release", "invoice", "closeout"}:
        return "administrative evidence only"
    if kind in {"bid_deadline", "opening"}:
        return "obtain submission time"
    if day < listing:
        return "pre-entry"
    if day == listing:
        return "order unknown"
    if kind in {"bid", "new", "subcontract"}:
        return "new-act review"
    if kind in {"amendment", "extension", "option"}:
        return "classify instrument"
    if award and award < listing and kind == "performance":
        if provisional:
            return "temporary regime"
        return "continuation review" if day >= review_day(listing) else "transition"
    return "scope unresolved"


def same_entity(a, b):
    return bool(a and b and a == b)


def applies_alias(day, start, end):
    return bool(day and start and start <= day and (not end or day <= end))


def pick_latest(rows):
    chosen = {}
    for x in sorted(
        rows, key=lambda y: (y["extract_end"], y.get("issue", ""), y.get("row_no", 0), y.get("src", ""))
    ):
        chosen[(x["era"], x["ocid"], x["cid"])] = x
    renewed = {x["ocid"] for x in chosen.values() if x["era"] == "renewed"}
    return [x for x in chosen.values() if x["era"] == "renewed" or x["ocid"] not in renewed]


def matching_intervals(day, periods):
    return [p for p in periods if day and p[0] and p[1] and p[0] <= day <= p[1]]
