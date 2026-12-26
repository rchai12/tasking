"""The write side of the outbox: claiming, acknowledging and failing a queued send."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from docket import clock, domain, reads, reminder_plan, store

UNKNOWN_SEND = "unknown_send"
WRONG_KEY = "wrong_key"


class SendRefused(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ClaimedSend:
    send: reads.QueuedSend
    key: str


@dataclass(frozen=True)
class SendState:
    kind: str
    id: str
    queued_at: datetime
    claimed_at: datetime | None
    sent_at: datetime | None
    changed: bool


def claim_sends(opened: store.Store, *, zone: str) -> tuple[ClaimedSend, ...]:
    now = clock.now()
    stale_before = now - timedelta(minutes=domain.CLAIM_MINUTES)
    found: list[ClaimedSend] = []
    with opened.transaction():
        for post in opened.claim_posts(at=now, stale_before=stale_before):
            found.append(
                ClaimedSend(send=reads.send_of_post(opened, post, zone=zone, now=now), key=post.key)
            )
        for digest in opened.queued_digests():
            claimed = opened.claim_digest(
                digest.day,
                at=now,
                stale_before=stale_before,
                overdue_before=now - timedelta(minutes=reminder_plan.LATE_MINUTES[-1]),
            )
            if claimed is not None:
                found.append(
                    ClaimedSend(
                        send=reads.send_of_digest(opened, claimed, zone=zone, now=now),
                        key=claimed.key,
                    )
                )
    found.sort(key=lambda found_send: reads.send_order(found_send.send))
    return tuple(found)


def _find(opened: store.Store, send_id: object) -> store.Post | store.DailyDigest:
    if isinstance(send_id, str) and send_id.startswith("p"):
        found = opened.post(send_id)
    elif isinstance(send_id, str) and send_id.startswith("d"):
        found = opened.digest_by_id(send_id)
    else:
        found = None
    if found is None:
        raise SendRefused(UNKNOWN_SEND)
    return found


def _check_key(found: store.Post | store.DailyDigest, key: object) -> None:
    if not isinstance(key, str) or key != found.key:
        raise SendRefused(WRONG_KEY)


def _kind_and_id(found: store.Post | store.DailyDigest) -> tuple[str, str]:
    return (reads.POST, found.id) if found.id.startswith("p") else (reads.DIGEST, found.id)


def acknowledge(opened: store.Store, send_id: object, key: object) -> SendState:
    now = clock.now()
    with opened.transaction():
        found = _find(opened, send_id)
        _check_key(found, key)
        kind, identifier = _kind_and_id(found)
        if found.sent_at is None:
            if kind == reads.POST:
                opened.mark_post_sent(identifier, at=now)
            else:
                opened.mark_digest_sent(identifier, at=now)
            return SendState(
                kind=kind,
                id=identifier,
                queued_at=found.queued_at,
                claimed_at=found.claimed_at,
                sent_at=now,
                changed=True,
            )
        return SendState(
            kind=kind,
            id=identifier,
            queued_at=found.queued_at,
            claimed_at=found.claimed_at,
            sent_at=found.sent_at,
            changed=False,
        )


def report_failed(opened: store.Store, send_id: object, key: object) -> SendState:
    clock.now()
    with opened.transaction():
        found = _find(opened, send_id)
        _check_key(found, key)
        kind, identifier = _kind_and_id(found)
        if found.sent_at is None and found.claimed_at is not None:
            if kind == reads.POST:
                opened.release_post(identifier, claimed_at=found.claimed_at)
            else:
                opened.release_digest(identifier, claimed_at=found.claimed_at)
            return SendState(
                kind=kind,
                id=identifier,
                queued_at=found.queued_at,
                claimed_at=None,
                sent_at=None,
                changed=True,
            )
        return SendState(
            kind=kind,
            id=identifier,
            queued_at=found.queued_at,
            claimed_at=found.claimed_at,
            sent_at=found.sent_at,
            changed=False,
        )
