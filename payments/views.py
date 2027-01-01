import logging
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from . import esewa, services
from .models import Payment

logger = logging.getLogger(__name__)

# A logged-in user cannot flood the table with unpaid attempts.
MAX_PENDING_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=10)


def _active_subscription(user):
    """The user's subscription if it is still running, else None. (Reads the Subscription row directly.)"""
    if not user.is_authenticated:
        return None
    subscription = getattr(user, "subscription", None)
    return subscription if subscription is not None and subscription.is_active else None


@require_safe
def upgrade(request):
    """The premium page: plan, price (from settings) and the button that starts an eSewa payment."""
    context = {
        "price": esewa.format_amount(settings.PREMIUM_PRICE_NPR),
        "days": settings.PREMIUM_DAYS,
        "subscription": _active_subscription(request.user),
    }
    return render(request, "payments/upgrade.html", context)


@never_cache
@require_POST
def start_payment(request):
    """
    Create a pending Payment and send the customer to eSewa with a signed form.

    The amount always comes from settings. Nothing the browser sends can change it.
    """
    if not request.user.is_authenticated:
        return redirect_to_login(reverse("payments:upgrade"))

    recent_attempts = Payment.objects.filter(
        user=request.user,
        status=Payment.Status.PENDING,
        created_at__gte=timezone.now() - ATTEMPT_WINDOW,
    ).count()
    if recent_attempts >= MAX_PENDING_ATTEMPTS:
        messages.warning(request, "Too many payment attempts in a short time. Please wait a few minutes and try again.")
        return redirect("payments:upgrade")

    payment = Payment.objects.create(user=request.user, amount=settings.PREMIUM_PRICE_NPR)
    try:
        form = esewa.build_payment_form(
            payment,
            success_url=request.build_absolute_uri(reverse("payments:esewa_success")),
            failure_url=request.build_absolute_uri(reverse("payments:esewa_failure")),
        )
    except esewa.EsewaError:
        logger.exception("Could not build the eSewa payment form")
        payment.delete()  # it never reached eSewa, so there is nothing to keep
        messages.error(request, "Payments are not available right now. Please try again later.")
        return redirect("payments:upgrade")

    return render(request, "payments/redirect_to_esewa.html", {"form": form})


# --- Where eSewa sends the customer back ------------------------------------------------------------
# Both pages are reached by a redirect (GET), so they must be safe to open again: settle_payment()
# changes things at most once. Neither page trusts what the browser brings back; see services.py.

def _result_page(request, outcome, payment=None, status=200):
    context = {
        "outcome": outcome,
        "payment": payment,
        "subscription": _active_subscription(request.user),
    }
    return render(request, "payments/payment_return.html", context, status=status)


@require_safe
def esewa_success(request):
    """eSewa sends the customer here after paying, with ?data=<signed response>."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())  # log in, then come straight back here

    try:
        payload = esewa.decode_callback(request.GET.get("data"))
    except esewa.EsewaResponseError:
        return _result_page(request, services.INVALID, status=400)

    # Only the user who started this payment can settle it. Unknown and someone else's look the same.
    payment = Payment.objects.filter(
        transaction_uuid=str(payload.get("transaction_uuid", "")), user=request.user
    ).first()
    if payment is None:
        return _result_page(request, services.INVALID, status=400)

    settlement = services.settle_payment(payment, payload)
    return _result_page(request, settlement.outcome, settlement.payment, status=400 if settlement.outcome == services.INVALID else 200)


@require_safe
def esewa_failure(request):
    """
    eSewa sends the customer here after a failed or still-pending payment. It does not tell us which
    payment, so we take the customer's latest unfinished one and ask eSewa what really happened.
    """
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())

    payment = Payment.objects.filter(user=request.user, status=Payment.Status.PENDING).order_by("-created_at", "-pk").first()
    if payment is None:
        return _result_page(request, services.FAILED)
    settlement = services.settle_payment(payment)
    return _result_page(request, settlement.outcome, settlement.payment)