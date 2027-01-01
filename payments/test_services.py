from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from payments import esewa, services
from payments.models import Payment, Subscription
from payments.test_esewa import SANDBOX, signed_response

User = get_user_model()
CHECK = "payments.esewa.check_status"


@override_settings(PREMIUM_DAYS=30, **SANDBOX)
class SettleTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", "x")
        self.payment = Payment.objects.create(user=self.user, amount=Decimal("150"))

    def settle(self, status, callback=None, **extra):
        with mock.patch(CHECK, return_value=dict({"status": status, "ref_id": "0007G36"}, **extra)) as check:
            result = services.settle_payment(self.payment, callback)
        return result, check

    def reload(self):
        self.payment.refresh_from_db()
        return self.payment

    def callback(self, **changes):
        """A response eSewa could have sent for THIS payment, correctly signed."""
        values = {"transaction_uuid": self.payment.transaction_uuid, "total_amount": "150.0"}
        values.update(changes)
        return signed_response(**values)

    def assertNoPremium(self):
        self.assertFalse(Subscription.objects.filter(user=self.user).exists())


class PaidTests(SettleTestCase):
    def test_complete_marks_the_payment_paid_and_gives_premium(self):
        result, _ = self.settle("COMPLETE")
        self.assertEqual(result.outcome, services.SUCCESS)
        payment = self.reload()
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertEqual(payment.esewa_ref_id, "0007G36")
        self.assertIsNotNone(payment.verified_at)
        subscription = Subscription.objects.get(user=self.user)
        self.assertAlmostEqual(
            subscription.expires_at, timezone.now() + timedelta(days=30), delta=timedelta(seconds=30)
        )
        self.assertTrue(subscription.is_active)

    def test_what_eSewa_said_is_kept_for_support(self):
        self.settle("COMPLETE")
        record = self.reload().raw_response
        self.assertEqual(record["status_check"]["status"], "COMPLETE")
        self.assertIsNone(record["signature_valid"])

    def test_it_asks_eSewa_about_OUR_uuid_and_OUR_amount(self):
        liar = self.callback(total_amount="150.0")
        _, check = self.settle("COMPLETE", callback=liar)
        check.assert_called_once_with(self.payment.transaction_uuid, Decimal("150"))

    def test_reference_falls_back_to_the_callbacks_transaction_code(self):
        with mock.patch(CHECK, return_value={"status": "COMPLETE", "ref_id": None}):
            services.settle_payment(self.payment, self.callback(transaction_code="0LD5CEH"))
        self.assertEqual(self.reload().esewa_ref_id, "0LD5CEH")

    def test_days_come_from_the_setting(self):
        with override_settings(PREMIUM_DAYS=7):
            self.settle("COMPLETE")
        expires = Subscription.objects.get(user=self.user).expires_at
        self.assertAlmostEqual(expires, timezone.now() + timedelta(days=7), delta=timedelta(seconds=30))


class OnlyOnceTests(SettleTestCase):
    def test_settling_again_does_not_extend_or_ask_eSewa_again(self):
        self.settle("COMPLETE")
        expires = Subscription.objects.get(user=self.user).expires_at
        result, check = self.settle("COMPLETE")
        self.assertEqual(result.outcome, services.SUCCESS)
        check.assert_not_called()
        self.assertEqual(Subscription.objects.get(user=self.user).expires_at, expires)

    def test_a_second_request_that_loaded_the_payment_earlier_cannot_grant_again(self):
        """Two requests at the same moment: both saw 'pending'. Only one may win."""
        first = Payment.objects.get(pk=self.payment.pk)
        second = Payment.objects.get(pk=self.payment.pk)
        services._mark_success(first, "REF1", {})
        expires = Subscription.objects.get(user=self.user).expires_at
        result = services._mark_success(second, "REF2", {})
        self.assertEqual(result.outcome, services.SUCCESS)
        self.assertEqual(Subscription.objects.get(user=self.user).expires_at, expires)
        self.assertEqual(self.reload().esewa_ref_id, "REF1")  # the loser changed nothing

    def test_a_late_failed_message_cannot_undo_a_paid_payment(self):
        first = Payment.objects.get(pk=self.payment.pk)
        services._mark_success(first, "REF1", {})
        loser = Payment.objects.get(pk=self.payment.pk)
        loser.status = Payment.Status.PENDING  # a stale copy
        result = services._mark_failed(loser, {})
        self.assertEqual(result.outcome, services.SUCCESS)
        self.assertEqual(self.reload().status, Payment.Status.SUCCESS)

    def test_paying_while_premium_adds_days_after_the_current_expiry(self):
        now = timezone.now()
        Subscription.objects.create(user=self.user, starts_at=now - timedelta(days=20), expires_at=now + timedelta(days=10))
        self.settle("COMPLETE")
        expires = Subscription.objects.get(user=self.user).expires_at
        self.assertAlmostEqual(expires, now + timedelta(days=40), delta=timedelta(seconds=30))

    def test_paying_after_expiry_starts_premium_again_from_now(self):
        now = timezone.now()
        Subscription.objects.create(user=self.user, starts_at=now - timedelta(days=60), expires_at=now - timedelta(days=30))
        self.settle("COMPLETE")
        subscription = Subscription.objects.get(user=self.user)
        self.assertAlmostEqual(subscription.expires_at, now + timedelta(days=30), delta=timedelta(seconds=30))

    def test_two_different_payments_each_give_their_days_once(self):
        other = Payment.objects.create(user=self.user, amount=Decimal("150"))
        self.settle("COMPLETE")
        with mock.patch(CHECK, return_value={"status": "COMPLETE", "ref_id": "REF2"}):
            services.settle_payment(other)
        expires = Subscription.objects.get(user=self.user).expires_at
        self.assertAlmostEqual(expires, timezone.now() + timedelta(days=60), delta=timedelta(seconds=60))
        self.assertEqual(Subscription.objects.filter(user=self.user).count(), 1)

    def test_a_payment_wrongly_marked_failed_is_fixed_when_eSewa_later_says_complete(self):
        self.settle("NOT_FOUND")
        self.assertEqual(self.reload().status, Payment.Status.FAILED)
        result, _ = self.settle("COMPLETE")
        self.assertEqual(result.outcome, services.SUCCESS)
        self.assertEqual(self.reload().status, Payment.Status.SUCCESS)
        self.assertTrue(Subscription.objects.get(user=self.user).is_active)


class NotPaidTests(SettleTestCase):
    def test_pending_and_unknown_statuses_stay_open(self):
        for status in ("PENDING", "AMBIGUOUS", "SOMETHING_NEW"):
            result, _ = self.settle(status)
            self.assertEqual(result.outcome, services.PENDING, status)
            self.assertEqual(self.reload().status, Payment.Status.PENDING, status)
            self.assertIsNone(self.reload().verified_at)
        self.assertNoPremium()

    def test_pending_keeps_eSewas_answer_for_later(self):
        self.settle("PENDING")
        self.assertEqual(self.reload().raw_response["status_check"]["status"], "PENDING")

    def test_cancelled_missing_and_refunded_payments_fail_without_premium(self):
        for status in ("CANCELED", "NOT_FOUND", "FULL_REFUND", "PARTIAL_REFUND"):
            Payment.objects.filter(pk=self.payment.pk).update(status=Payment.Status.PENDING)
            result, _ = self.settle(status)
            self.assertEqual(result.outcome, services.FAILED, status)
            self.assertEqual(self.reload().status, Payment.Status.FAILED, status)
            self.assertIsNotNone(self.reload().verified_at)
        self.assertNoPremium()

    def test_status_is_matched_ignoring_letter_case(self):
        result, _ = self.settle("complete")
        self.assertEqual(result.outcome, services.SUCCESS)


class EsewaDownTests(SettleTestCase):
    def test_when_eSewa_cannot_be_reached_nothing_changes(self):
        for error in (esewa.EsewaUnavailable("down"), esewa.EsewaResponseError("odd"), esewa.EsewaConfigError("key")):
            with mock.patch(CHECK, side_effect=error), self.assertLogs("payments.services", level="WARNING"):
                result = services.settle_payment(self.payment)
            self.assertEqual(result.outcome, services.UNAVAILABLE, type(error).__name__)
            self.assertEqual(self.reload().status, Payment.Status.PENDING)
        self.assertNoPremium()

    def test_a_payment_is_never_marked_failed_because_eSewa_was_down(self):
        with mock.patch(CHECK, side_effect=esewa.EsewaUnavailable("down")), self.assertLogs("payments.services", level="WARNING"):
            services.settle_payment(self.payment)
        self.assertNotEqual(self.reload().status, Payment.Status.FAILED)

    def test_it_recovers_on_the_next_try(self):
        with mock.patch(CHECK, side_effect=esewa.EsewaUnavailable("down")), self.assertLogs("payments.services", level="WARNING"):
            services.settle_payment(self.payment)
        result, _ = self.settle("COMPLETE")
        self.assertEqual(result.outcome, services.SUCCESS)


class ReturnedDataTests(SettleTestCase):
    """What the browser brings back is only a hint, and a suspicious hint is never enough."""

    def test_a_correct_signature_is_recorded(self):
        self.settle("COMPLETE", callback=self.callback())
        self.assertTrue(self.reload().raw_response["signature_valid"])

    def test_a_forged_COMPLETE_is_worth_nothing_if_eSewa_says_otherwise(self):
        result, _ = self.settle("NOT_FOUND", callback=self.callback(status="COMPLETE"))
        self.assertEqual(result.outcome, services.FAILED)
        self.assertNoPremium()

    def test_a_forged_COMPLETE_for_a_payment_eSewa_still_shows_pending_gives_nothing(self):
        result, _ = self.settle("PENDING", callback=self.callback(status="COMPLETE"))
        self.assertEqual(result.outcome, services.PENDING)
        self.assertNoPremium()

    def test_a_different_amount_is_refused_before_eSewa_is_even_asked(self):
        result, check = self.settle("COMPLETE", callback=self.callback(total_amount="1.0"))
        self.assertEqual(result.outcome, services.INVALID)
        check.assert_not_called()
        self.assertEqual(self.reload().status, Payment.Status.PENDING)
        self.assertNoPremium()

    def test_an_unreadable_amount_is_refused(self):
        result, check = self.settle("COMPLETE", callback=self.callback(total_amount="lots"))
        self.assertEqual(result.outcome, services.INVALID)
        check.assert_not_called()

    def test_eSewas_comma_in_big_amounts_is_understood(self):
        big = Payment.objects.create(user=self.user, amount=Decimal("1000"))
        payload = signed_response(transaction_uuid=big.transaction_uuid, total_amount="1,000.0")
        with mock.patch(CHECK, return_value={"status": "COMPLETE", "ref_id": "R"}):
            self.assertEqual(services.settle_payment(big, payload).outcome, services.SUCCESS)

    def test_a_bad_signature_is_logged_and_recorded_but_eSewas_own_answer_still_decides(self):
        payload = self.callback()
        payload["signature"] = "not-the-real-signature"
        with self.assertLogs("payments.services", level="WARNING") as logs:
            result, _ = self.settle("COMPLETE", callback=payload)
        self.assertTrue(any("did not verify" in line for line in logs.output))
        self.assertEqual(result.outcome, services.SUCCESS)
        self.assertFalse(self.reload().raw_response["signature_valid"])

    @override_settings(ESEWA_REQUIRE_SIGNED_RESPONSE=True)
    def test_when_a_signed_response_is_required_a_bad_signature_is_refused(self):
        payload = self.callback()
        payload["signature"] = "not-the-real-signature"
        with self.assertLogs("payments.services", level="WARNING"):
            result, check = self.settle("COMPLETE", callback=payload)
        self.assertEqual(result.outcome, services.INVALID)
        check.assert_not_called()
        self.assertNoPremium()

    @override_settings(ESEWA_REQUIRE_SIGNED_RESPONSE=True)
    def test_when_a_signed_response_is_required_a_good_signature_works(self):
        result, _ = self.settle("COMPLETE", callback=self.callback())
        self.assertEqual(result.outcome, services.SUCCESS)