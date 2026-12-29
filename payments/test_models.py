import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from payments.models import Payment, Subscription

User = get_user_model()


class SubscriptionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", "x")
        self.now = timezone.now()

    def test_first_grant_starts_now(self):
        sub = Subscription.grant(self.user, 30, now=self.now)
        self.assertEqual(sub.starts_at, self.now)
        self.assertEqual(sub.expires_at, self.now + timedelta(days=30))

    def test_renewing_while_active_adds_days_after_the_current_expiry(self):
        Subscription.grant(self.user, 30, now=self.now)
        sub = Subscription.grant(self.user, 30, now=self.now + timedelta(days=10))
        self.assertEqual(sub.expires_at, self.now + timedelta(days=60))
        self.assertEqual(sub.starts_at, self.now)

    def test_renewing_after_expiry_starts_again_from_now(self):
        Subscription.grant(self.user, 30, now=self.now)
        later = self.now + timedelta(days=45)
        sub = Subscription.grant(self.user, 30, now=later)
        self.assertEqual(sub.starts_at, later)
        self.assertEqual(sub.expires_at, later + timedelta(days=30))

    def test_each_user_has_one_subscription_row(self):
        Subscription.grant(self.user, 30)
        Subscription.grant(self.user, 30)
        self.assertEqual(Subscription.objects.filter(user=self.user).count(), 1)

    def test_status_follows_the_expiry_date(self):
        active = Subscription.grant(self.user, 30)
        self.assertTrue(active.is_active)
        self.assertEqual(active.status, "active")
        active.expires_at = timezone.now() - timedelta(seconds=1)
        self.assertFalse(active.is_active)
        self.assertEqual(active.status, "expired")

    def test_str(self):
        self.assertIn("sita premium until", str(Subscription.grant(self.user, 30)))

    def test_user_without_subscription(self):
        self.assertFalse(Subscription.objects.filter(user=self.user).exists())

    def test_deleting_the_user_removes_the_subscription(self):
        Subscription.grant(self.user, 30)
        self.user.delete()
        self.assertEqual(Subscription.objects.count(), 0)


class PaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", "x")

    def make(self, **kw):
        return Payment.objects.create(user=self.user, amount="100.00", **kw)

    def test_new_payment_is_pending(self):
        payment = self.make()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertIsNone(payment.verified_at)
        self.assertEqual(payment.esewa_ref_id, "")

    def test_each_payment_gets_a_different_eSewa_safe_uuid(self):
        first, second = self.make(), self.make()
        self.assertNotEqual(first.transaction_uuid, second.transaction_uuid)
        for payment in (first, second):
            self.assertRegex(payment.transaction_uuid, r"^[A-Za-z0-9-]+$")  # eSewa: letters, digits and hyphen only

    def test_uuid_must_be_unique(self):
        first = self.make()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make(transaction_uuid=first.transaction_uuid)

    def test_amount_keeps_two_decimals(self):
        self.assertEqual(str(Payment.objects.get(pk=self.make().pk).amount), "100.00")

    def test_newest_first(self):
        old, new = self.make(), self.make()
        self.assertEqual(list(Payment.objects.all()), [new, old])

    def test_a_user_with_payments_cannot_be_deleted(self):
        self.make()
        with self.assertRaises(ProtectedError):
            self.user.delete()

    def test_raw_response_can_store_eSewas_reply(self):
        payment = self.make(raw_response={"status": "COMPLETE", "ref_id": "0007G36"})
        self.assertEqual(Payment.objects.get(pk=payment.pk).raw_response["ref_id"], "0007G36")

    def test_str(self):
        self.assertRegex(str(self.make()), r"^[A-Za-z0-9-]+ 100.00 pending$")


class PaymentAdminTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_superuser("root", "r@example.com", "x")
        self.client.force_login(self.staff)
        self.payment = Payment.objects.create(user=self.staff, amount="100.00")

    def test_staff_can_see_payments(self):
        self.assertEqual(self.client.get("/admin/payments/payment/").status_code, 200)
        self.assertContains(self.client.get(f"/admin/payments/payment/{self.payment.pk}/change/"), self.payment.transaction_uuid)

    def test_payments_cannot_be_added_or_deleted_by_hand(self):
        self.assertEqual(self.client.get("/admin/payments/payment/add/").status_code, 403)
        self.assertEqual(self.client.get(f"/admin/payments/payment/{self.payment.pk}/delete/").status_code, 403)

    def test_payments_cannot_be_edited_by_hand(self):
        response = self.client.post(
            f"/admin/payments/payment/{self.payment.pk}/change/", {"status": "success", "amount": "1"}
        )
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(str(self.payment.amount), "100.00")

    def test_staff_can_give_premium_by_hand(self):
        self.assertEqual(self.client.get("/admin/payments/subscription/add/").status_code, 200)
