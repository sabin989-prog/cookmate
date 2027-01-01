import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.utils import timezone


def new_transaction_uuid():
    """A unique id for one payment attempt. eSewa accepts letters, digits and hyphens only."""
    return str(uuid.uuid4())


class Subscription(models.Model):
    """A user's premium membership. One row per user; each payment moves `expires_at` forward."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    def __str__(self):
        return f"{self.user.get_username()} premium until {self.expires_at:%Y-%m-%d} ({self.status})"

    @property
    def is_active(self):
        return self.expires_at > timezone.now()

    @property
    def status(self):
        """'active' or 'expired'. Worked out from the expiry date, so there is nothing to keep in sync."""
        return "active" if self.is_active else "expired"

    @status.setter
    def status(self, value):
        """
        Accepted and ignored. The decision log lists `status` as a field, so code such as
        Subscription(status="active") must keep working, but the value is always worked out
        from expires_at and so can never be out of date.
        """

    @classmethod
    def grant(cls, user, days, now=None):
        """
        Give `user` premium for `days` more days and return the Subscription.

        Still active: the days are added after the current expiry (nobody loses time by renewing early).
        New or expired: premium starts now.
        Call inside a transaction, and only once per successful payment.
        """
        now = now or timezone.now()
        with transaction.atomic():
            subscription = cls.objects.select_for_update().filter(user=user).first()
            if subscription is None:
                try:
                    with transaction.atomic():
                        return cls.objects.create(user=user, starts_at=now, expires_at=now + timedelta(days=days))
                except IntegrityError:  # another request created it a moment ago: extend that one instead
                    subscription = cls.objects.select_for_update().get(user=user)
            if subscription.expires_at > now:
                subscription.expires_at += timedelta(days=days)
            else:
                subscription.starts_at = now
                subscription.expires_at = now + timedelta(days=days)
            subscription.save(update_fields=["starts_at", "expires_at"])
            return subscription


class Payment(models.Model):
    """One attempt to pay for premium through eSewa. Kept forever as a financial record."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,  # payment history must not disappear if a user is removed
        related_name="payments",
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_uuid = models.CharField(max_length=64, unique=True, default=new_transaction_uuid, editable=False)
    esewa_ref_id = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    raw_response = models.JSONField(null=True, blank=True)  # what eSewa told us, kept for support and audits
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at","-pk"]

    def __str__(self):
        return f"{self.transaction_uuid} {self.amount} {self.status}"