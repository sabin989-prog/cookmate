"""The two pages eSewa sends the customer back to, tested the way a customer (or an attacker) would use them."""
import base64
import json
from decimal import Decimal
from unittest import mock
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.permissions import can_upload_video, is_premium
from accounts.testing import TEST_TEMPLATES
from payments import esewa
from payments.models import Payment, Subscription
from payments.test_esewa import SANDBOX, signed_response

User = get_user_model()
PASSWORD = "Str0ng-pass-123"
CHECK = "payments.esewa.check_status"
SUCCESS_URL = "payments:esewa_success"
FAILURE_URL = "payments:esewa_failure"


def encoded(payload):
    return base64.b64encode(json.dumps(payload).encode()).decode()


@override_settings(TEMPLATES=TEST_TEMPLATES, PREMIUM_DAYS=30, **SANDBOX)
class CallbackTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.other = User.objects.create_user("ram", "ram@example.com", PASSWORD)
        self.client.force_login(self.user)
        self.payment = Payment.objects.create(user=self.user, amount=Decimal("150"))

    def success_url(self, payment=None, **changes):
        payment = payment or self.payment
        payload = signed_response(transaction_uuid=payment.transaction_uuid, total_amount="150.0", **changes)
        return reverse(SUCCESS_URL) + "?data=" + quote(encoded(payload))

    def come_back(self, status="COMPLETE", url=None, **extra):
        with mock.patch(CHECK, return_value=dict({"status": status, "ref_id": "0007G36"}, **extra)) as check:
            response = self.client.get(url or self.success_url())
        return response, check

    def reload(self, payment=None):
        payment = payment or self.payment
        payment.refresh_from_db()
        return payment


class SuccessPageTests(CallbackTestCase):
    def test_a_confirmed_payment_gives_premium_and_says_so(self):
        response, _ = self.come_back("COMPLETE")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You are premium now")
        self.assertContains(response, "Premium is active until")
        self.assertContains(response, self.payment.transaction_uuid)  # the reference, for support
        self.assertEqual(self.reload().status, Payment.Status.SUCCESS)
        self.assertTrue(Subscription.objects.get(user=self.user).is_active)

    def test_reloading_the_page_does_not_give_more_days(self):
        self.come_back("COMPLETE")
        expires = Subscription.objects.get(user=self.user).expires_at
        for _ in range(3):
            response, check = self.come_back("COMPLETE")
            self.assertContains(response, "You are premium now")
            check.assert_not_called()
        self.assertEqual(Subscription.objects.get(user=self.user).expires_at, expires)

    def test_pending_says_wait_and_do_not_pay_again(self):
        response, _ = self.come_back("PENDING")
        self.assertContains(response, "still being processed")
        self.assertContains(response, "do not pay again")
        self.assertFalse(Subscription.objects.exists())

    def test_cancelled_says_not_completed(self):
        response, _ = self.come_back("CANCELED")
        self.assertContains(response, "not completed")
        self.assertEqual(self.reload().status, Payment.Status.FAILED)
        self.assertFalse(Subscription.objects.exists())

    def test_when_eSewa_is_down_the_customer_is_told_and_nothing_is_lost(self):
        with mock.patch(CHECK, side_effect=esewa.EsewaUnavailable("down")), self.assertLogs("payments.services", level="WARNING"):
            response = self.client.get(self.success_url())
        self.assertContains(response, "could not confirm your payment yet")
        self.assertContains(response, "do not pay again")
        self.assertEqual(self.reload().status, Payment.Status.PENDING)

    def test_the_whole_point_premium_features_switch_on(self):
        self.assertFalse(is_premium(self.user))
        self.assertNotContains(self.client.get(reverse("recipes:create")), 'name="video"')
        self.come_back("COMPLETE")
        self.assertTrue(is_premium(self.user))
        self.assertTrue(can_upload_video(self.user))
        self.assertContains(self.client.get(reverse("recipes:create")), 'name="video"')
        self.assertContains(self.client.get(reverse("payments:upgrade")), "active until")


class SuccessPageSecurityTests(CallbackTestCase):
    def test_a_forged_success_message_gives_nothing_when_eSewa_disagrees(self):
        response, _ = self.come_back("NOT_FOUND", url=self.success_url(status="COMPLETE"))
        self.assertNotContains(response, "You are premium now")
        self.assertFalse(Subscription.objects.exists())
        self.assertFalse(is_premium(self.user))

    def test_a_forged_message_with_a_lower_amount_is_refused_outright(self):
        payload = signed_response(transaction_uuid=self.payment.transaction_uuid, total_amount="1.0")
        response, check = self.come_back("COMPLETE", url=reverse(SUCCESS_URL) + "?data=" + quote(encoded(payload)))
        self.assertEqual(response.status_code, 400)
        check.assert_not_called()
        self.assertFalse(Subscription.objects.exists())
        self.assertEqual(self.reload().status, Payment.Status.PENDING)

    def test_someone_elses_payment_cannot_be_settled_and_looks_like_an_unknown_one(self):
        theirs = Payment.objects.create(user=self.other, amount=Decimal("150"))
        response, check = self.come_back("COMPLETE", url=self.success_url(payment=theirs))
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "could not read this payment", status_code=400)
        check.assert_not_called()
        self.assertEqual(self.reload(theirs).status, Payment.Status.PENDING)
        self.assertFalse(Subscription.objects.exists())

    def test_an_unknown_payment_is_refused(self):
        payload = signed_response(transaction_uuid="00000000-0000-0000-0000-000000000000", total_amount="150.0")
        response, check = self.come_back("COMPLETE", url=reverse(SUCCESS_URL) + "?data=" + quote(encoded(payload)))
        self.assertEqual(response.status_code, 400)
        check.assert_not_called()

    def test_unreadable_data_is_refused(self):
        for query in ("", "?data=", "?data=%%%", "?data=" + quote(base64.b64encode(b"not json").decode()),
                      "?data=" + quote(base64.b64encode(b"[1]").decode())):
            response, check = self.come_back("COMPLETE", url=reverse(SUCCESS_URL) + query)
            self.assertEqual(response.status_code, 400, query)
            check.assert_not_called()
        self.assertEqual(self.reload().status, Payment.Status.PENDING)

    def test_a_visitor_must_log_in_and_then_lands_back_on_the_same_page(self):
        self.client.logout()
        url = self.success_url()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertIn("next=", response["Location"])

        login = self.client.post(response["Location"], {"username": "sita", "password": PASSWORD,
                                                         "next": url})
        self.assertEqual(login.status_code, 302)
        self.assertEqual(login["Location"], url)
        with mock.patch(CHECK, return_value={"status": "COMPLETE", "ref_id": "R"}):
            self.assertContains(self.client.get(login["Location"]), "You are premium now")

    def test_pages_do_not_accept_post(self):
        for name in (SUCCESS_URL, FAILURE_URL):
            self.assertEqual(self.client.post(reverse(name)).status_code, 405)

    def test_visiting_with_no_pending_payment_for_someone_else_changes_nothing(self):
        theirs = Payment.objects.create(user=self.other, amount=Decimal("150"))
        self.come_back("COMPLETE")
        self.assertEqual(self.reload(theirs).status, Payment.Status.PENDING)
        self.assertFalse(Subscription.objects.filter(user=self.other).exists())


class FailurePageTests(CallbackTestCase):
    def go(self, status):
        with mock.patch(CHECK, return_value={"status": status, "ref_id": None}) as check:
            return self.client.get(reverse(FAILURE_URL)), check

    def test_a_cancelled_payment_is_marked_failed(self):
        response, _ = self.go("CANCELED")
        self.assertContains(response, "not completed")
        self.assertEqual(self.reload().status, Payment.Status.FAILED)
        self.assertFalse(Subscription.objects.exists())

    def test_if_eSewa_says_it_is_still_pending_it_stays_pending(self):
        response, _ = self.go("PENDING")
        self.assertContains(response, "still being processed")
        self.assertEqual(self.reload().status, Payment.Status.PENDING)

    def test_if_the_customer_actually_paid_the_failure_page_still_gives_premium(self):
        """eSewa's own answer wins, whichever page the customer lands on."""
        response, _ = self.go("COMPLETE")
        self.assertContains(response, "You are premium now")
        self.assertEqual(self.reload().status, Payment.Status.SUCCESS)

    def test_it_looks_at_the_latest_unfinished_payment_only(self):
        older = self.payment
        newer = Payment.objects.create(user=self.user, amount=Decimal("150"))
        with mock.patch(CHECK, return_value={"status": "CANCELED"}) as check:
            self.client.get(reverse(FAILURE_URL))
        check.assert_called_once_with(newer.transaction_uuid, Decimal("150"))
        self.assertEqual(self.reload(older).status, Payment.Status.PENDING)
        self.assertEqual(self.reload(newer).status, Payment.Status.FAILED)

    def test_other_peoples_and_finished_payments_are_never_touched(self):
        theirs = Payment.objects.create(user=self.other, amount=Decimal("150"))
        Payment.objects.filter(pk=self.payment.pk).update(status=Payment.Status.SUCCESS)
        response, check = self.go("CANCELED")
        check.assert_not_called()
        self.assertContains(response, "not completed")
        self.assertEqual(self.reload(theirs).status, Payment.Status.PENDING)
        self.assertEqual(self.reload().status, Payment.Status.SUCCESS)

    def test_with_nothing_to_check_it_just_says_not_completed(self):
        Payment.objects.all().delete()
        response, check = self.go("CANCELED")
        check.assert_not_called()
        self.assertContains(response, "not completed")

    def test_a_visitor_must_log_in(self):
        self.client.logout()
        response = self.client.get(reverse(FAILURE_URL))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))