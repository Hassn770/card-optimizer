"""User corrections of a merchant's category.

A user tells us the category their bank statement showed for a merchant. Votes
are stored, but they never change the merchant by themselves: the "device id"
is made by the browser, so one person with curl can pose as any number of
devices. When the votes agree (see confirmed_category), a human reviews them
with python -m backend.review_corrections and approves or ignores them.

The agreement threshold, and why:
    MIN_AGREEING_VOTES = 3
        1 vote is one person's typo or a prank. 2 votes can be one person with
        a phone and a laptop. 3 is the smallest number that needs some real
        agreement, and is still reachable for an app with few users. A higher
        number would mean no merchant ever gets confirmed.
    MIN_AGREEMENT_SHARE = 2/3
        3 votes for "dining" mean little if 5 others said "groceries". The
        winning category must also hold at least two thirds of all votes for
        that merchant.

The decision is a pure function of the vote counts, so it is tested without a
database. Everything that touches the database is in record_correction.
"""

import hashlib
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Mapping, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import MccCode, Merchant, MerchantCorrection

MIN_AGREEING_VOTES = 3
MIN_AGREEMENT_SHARE = Fraction(2, 3)


def confirmed_category(votes: Mapping[int, int]) -> Optional[int]:
    """Return the category id the votes confirm, or None if they confirm nothing.

    votes: category id -> number of devices that reported it.
    """
    total = sum(votes.values())
    if total == 0:
        return None
    # Highest count wins. Two categories with the same top count is a tie,
    # which can never reach a two-thirds share, so it confirms nothing.
    category_id, count = max(votes.items(), key=lambda item: (item[1], -item[0]))
    if count < MIN_AGREEING_VOTES:
        return None
    if Fraction(count, total) < MIN_AGREEMENT_SHARE:
        return None
    return category_id


def hash_device_id(device_id: str) -> str:
    """Store a fingerprint of the device id, never the id itself.

    SHA-256 is one-way: the same id always gives the same 64 characters, which
    is all we need to spot a repeat vote, and the original cannot be recovered
    from our database.
    """
    return hashlib.sha256(device_id.strip().encode("utf-8")).hexdigest()


@dataclass
class CorrectionResult:
    merchant: Merchant
    is_new_vote: bool  # False when this device changed its earlier vote
    votes_for_category: int  # devices that agree with this vote, including it
    votes_needed: int  # more agreeing votes before a reviewer is asked; 0 if enough
    became_confirmed: bool  # always False: votes alone never confirm a merchant


def record_correction(
    session: Session, merchant: Merchant, category_id: int, device_id: str
) -> CorrectionResult:
    """Save one device's vote. The merchant itself is never changed here.

    The device id comes from the browser, so one person can invent as many
    "devices" as they like. Votes are therefore only a signal for a human
    reviewer (python -m backend.review_corrections), never a decision.
    """
    device_hash = hash_device_id(device_id)

    vote = session.scalar(
        select(MerchantCorrection).where(
            MerchantCorrection.merchant_id == merchant.id,
            MerchantCorrection.device_hash == device_hash,
        )
    )
    is_new_vote = vote is None
    if vote is None:
        vote = MerchantCorrection(merchant_id=merchant.id, device_hash=device_hash)
        session.add(vote)
    vote.reported_category_id = category_id
    session.commit()

    votes = vote_counts(session, merchant.id)
    agreeing = votes[category_id]
    return CorrectionResult(
        merchant=merchant,
        is_new_vote=is_new_vote,
        votes_for_category=agreeing,
        votes_needed=max(0, MIN_AGREEING_VOTES - agreeing),
        became_confirmed=False,
    )


def vote_counts(session: Session, merchant_id: int) -> Counter:
    """category id -> number of devices that reported it for this merchant."""
    return Counter(
        session.scalars(
            select(MerchantCorrection.reported_category_id).where(
                MerchantCorrection.merchant_id == merchant_id
            )
        )
    )


def approve_category(session: Session, merchant: Merchant, category_id: int) -> None:
    """A reviewer's decision: set the category and mark the merchant confirmed.

    The merchant's MCC is dropped if it belongs to another category, so the
    two never contradict each other.
    """
    if merchant.category_id != category_id:
        merchant.category_id = category_id
        if merchant.mcc is not None:
            mcc = session.get(MccCode, merchant.mcc)
            if mcc is None or mcc.category_id != category_id:
                merchant.mcc = None
    merchant.classification_source = "confirmed"
    session.commit()
