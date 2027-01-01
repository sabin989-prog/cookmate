"""
Settling a payment: decide what really happened and, if the customer paid, give premium exactly once.

The rules (the order matters):

1. What the browser brings back from eSewa is only a HINT. We never grant premium because of it.
2. We ask eSewa directly (status check) using the uuid and amount stored in OUR database,
   never the values in the redirect. eSewa saying COMPLETE is the only thing that grants premium.
3. Premium is granted once. The switch from "not paid" to "paid" is a single database
   statement that can only succeed for one request, so refreshing the page, double clicks or two
   requests at the same moment cannot grant it twice.
4. If eSewa cannot be reached we change nothing. A customer who paid must never be marked as failed
   just because of a network problem.
"""
import logging
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import esewa
from .models import Payment, Subscription

logger = logging.getLogger(__name__)

# What a settlement can end as (shown to the customer by the return page).
SUCCESS = "success"          # paid: premium is active
PENDING = "pending"          # eSewa is still processing it
FAILED = "failed"            # not paid (cancelled, expired, refunded)
UNAVAILABLE = "unavailable"  # we could not ask eSewa; nothing was changed
INVALID = "invalid"          # the browser sent something that does not match this payment

# eSewa status check values (from their documentation).
PENDING_STATUSES = {"PENDING", "AMBIGUOUS"}
FAILED_STATUSES = {"CANCELED", "NOT_FOUND", "FULL_REFUND", "PARTIAL_REFUND"}


@dataclass
class Settlement:
    outcome: str
    payment: Payment


def settle_payment(payment, callback_payload=None):
    """
    Find out what happened to `payment` and update it. Safe to call again and again.

    `callback_payload` is the decoded ?data=... from eSewa's success redirect, if there is one.
    Returns a Settlement whose `outcome` is one of the constants above.
    """
    payment.refresh_from_db()
    if payment.status == Payment.Status.SUCCESS:
        return Settlement(SUCCESS, payment)  # already done: do not ask eSewa again, do not grant again

    signature_valid = None
    if callback_payload is not None:
        if _amount_in_callback_differs(payment, callback_payload):
            logger.warning("eSewa response for payment %s names a different amount than we asked for", payment.pk)
            return Settlement(INVALID, payment)
        signature_valid = esewa.verify_callback(callback_payload)
        if not signature_valid:
            logger.warning("eSewa response signature did not verify for payment %s", payment.pk)
            if getattr(settings, "ESEWA_REQUIRE_SIGNED_RESPONSE", False):
                return Settlement(INVALID, payment)

    try:
        status = esewa.check_status(payment.transaction_uuid, payment.amount)  # OUR uuid and OUR amount
    except esewa.EsewaError:
        logger.warning("Could not check payment %s with eSewa", payment.pk, exc_info=True)
        return Settlement(UNAVAILABLE, payment)

    code = str(status.get("status", "")).upper()
    record = {"status_check": status, "callback": callback_payload, "signature_valid": signature_valid}

    if code == esewa.COMPLETE:
        ref_id = status.get("ref_id") or (callback_payload or {}).get("transaction_code") or ""
        return _mark_success(payment, ref_id, record)
    if code in FAILED_STATUSES:
        return _mark_failed(payment, record)
    # PENDING, AMBIGUOUS, or a status we do not know: leave it open and look again later.
    Payment.objects.filter(pk=payment.pk, status=Payment.Status.PENDING).update(raw_response=record)
    payment.refresh_from_db()
    return Settlement(PENDING, payment)


def _amount_in_callback_differs(payment, payload):
    if "total_amount" not in payload:
        return False
    try:
        return esewa.parse_amount(payload["total_amount"]) != payment.amount
    except esewa.EsewaResponseError:
        return True


def _mark_success(payment, ref_id, record):
    """Pending (or wrongly failed) -> success, and grant premium. Only one caller can ever win this."""
    now = timezone.now()
    with transaction.atomic():
        won = Payment.objects.filter(
            pk=payment.pk, status__in=[Payment.Status.PENDING, Payment.Status.FAILED]
        ).update(
            status=Payment.Status.SUCCESS,
            esewa_ref_id=str(ref_id)[:50],
            raw_response=record,
            verified_at=now,
        )
        if won:
            Subscription.grant(payment.user, settings.PREMIUM_DAYS, now=now)
    payment.refresh_from_db()
    return Settlement(SUCCESS, payment)


def _mark_failed(payment, record):
    now = timezone.now()
    Payment.objects.filter(pk=payment.pk, status=Payment.Status.PENDING).update(
        status=Payment.Status.FAILED, raw_response=record, verified_at=now
    )
    payment.refresh_from_db()
    # If a rival request just marked it paid, report what the database now says.
    outcome = SUCCESS if payment.status == Payment.Status.SUCCESS else FAILED
    return Settlement(outcome, payment)