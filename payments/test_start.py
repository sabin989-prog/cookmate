import html
import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.testing import TEST_TEMPLATES
from payments import esewa
from payments.models import Payment, Subscription
from payments.views import ATTEMPT_WINDOW, MAX_PENDING_ATTEMPTS

User = get_user_model()
PASSWORD = "Str0ng-pass-123"
SANDBOX = {
    "ESEWA_PRODUCT_CODE": "EPAYTEST",
    "ESEWA_SECRET_KEY": "8gBm/:&EnhH.1/q",
    "ESEWA_PAYMENT_URL": "https://rc-epay.esewa.com.np/api/epay/main/v2/form",
    "ESEWA_STATUS_URL": "https://rc.esewa.com.np/api/epay/transaction/status/",
    "PREMIUM_PRICE_NPR": Decimal("150"),
    "PREMIUM_DAYS": 30,
}


def hidden_fields(response):
    """The name/value pairs of the hidden inputs in the page that posts to eSewa."""
    text = response.content.decode()
    return {name: html.unescape(value) for name, value in re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', text)}


def messages_of(response):
    return [str(m) for m in response.wsgi_request._messages]


@override_settings(TEMPLATES=TEST_TEMPLATES, **SANDBOX)
class StartPaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse("payments:start")

    # --- who can start ------------------------------------------------------------------------
    def test_visitor_is_sent_to_login_and_nothing_is_created(self):
        self.client.logout()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertIn(f"next={reverse('payments:upgrade')}", response["Location"])
        self.assertEqual(Payment.objects.count(), 0)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(Payment.objects.count(), 0)

    def test_csrf_protection_is_on(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url).status_code, 403)
        self.assertEqual(Payment.objects.count(), 0)

    # --- what gets created --------------------------------------------------------------------
    def test_creates_one_pending_payment_for_this_user(self):
        self.client.post(self.url)
        payment = Payment.objects.get()
        self.assertEqual(payment.user, self.user)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.amount, Decimal("150"))
        self.assertIsNone(payment.verified_at)

    def test_the_amount_cannot_be_changed_from_the_browser(self):
        self.client.post(self.url, {"amount": "1", "total_amount": "1", "price": "1", "user": "999"})
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, Decimal("150"))
        self.assertEqual(payment.user, self.user)

    def test_no_premium_is_given_when_payment_starts(self):
        self.client.post(self.url)
        self.assertFalse(Subscription.objects.exists())

    def test_every_attempt_has_its_own_transaction_uuid(self):
        self.client.post(self.url)
        self.client.post(self.url)
        uuids = list(Payment.objects.values_list("transaction_uuid", flat=True))
        self.assertEqual(len(set(uuids)), 2)

    # --- the page that sends the customer to eSewa -----------------------------------------------
    def test_page_posts_the_signed_form_to_eSewa(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'action="{SANDBOX["ESEWA_PAYMENT_URL"]}"')
        self.assertContains(response, 'method="post"')

        fields = hidden_fields(response)
        payment = Payment.objects.get()
        self.assertEqual(fields["transaction_uuid"], payment.transaction_uuid)
        self.assertEqual(fields["total_amount"], "150")
        self.assertEqual(fields["amount"], "150")
        self.assertEqual(fields["product_code"], "EPAYTEST")
        self.assertEqual(fields["signed_field_names"], "total_amount,transaction_uuid,product_code")
        self.assertEqual(fields["signature"], esewa.sign(fields))  # the signature really covers what is sent

    def test_page_has_all_eleven_fields_and_none_is_empty(self):
        fields = hidden_fields(self.client.post(self.url))
        self.assertEqual(len(fields), 11)
        self.assertTrue(all(value for value in fields.values()))

    def test_return_urls_are_absolute_and_point_to_us(self):
        fields = hidden_fields(self.client.post(self.url))
        self.assertEqual(fields["success_url"], "http://testserver" + reverse("payments:esewa_success"))
        self.assertEqual(fields["failure_url"], "http://testserver" + reverse("payments:esewa_failure"))

    def test_page_has_a_button_for_when_javascript_is_off(self):
        response = self.client.post(self.url)
        self.assertContains(response, "<noscript>")
        self.assertContains(response, "Continue to eSewa")

    def test_page_must_not_be_cached(self):
        self.assertIn("no-store", self.client.post(self.url)["Cache-Control"])

    def test_secret_key_never_appears_in_the_page(self):
        self.assertNotContains(self.client.post(self.url), SANDBOX["ESEWA_SECRET_KEY"])

    # --- when something is wrong ---------------------------------------------------------------------
    @override_settings(ESEWA_SECRET_KEY="")
    def test_missing_secret_key_shows_a_friendly_message_and_leaves_no_payment(self):
        with self.assertLogs("payments.views", level="ERROR"):  # the problem is logged for the developers
            response = self.client.post(self.url)
        self.assertRedirects(response, reverse("payments:upgrade"), fetch_redirect_response=False)
        self.assertEqual(messages_of(response), ["Payments are not available right now. Please try again later."])
        self.assertEqual(Payment.objects.count(), 0)

    # --- the attempt limit ------------------------------------------------------------------------------
    def make_pending(self, user, count, age=timedelta(0), status=Payment.Status.PENDING):
        for _ in range(count):
            payment = Payment.objects.create(user=user, amount="150", status=status)
            Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - age)

    def test_too_many_recent_attempts_are_refused(self):
        self.make_pending(self.user, MAX_PENDING_ATTEMPTS)
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("payments:upgrade"), fetch_redirect_response=False)
        self.assertIn("Too many payment attempts", messages_of(response)[0])
        self.assertEqual(Payment.objects.count(), MAX_PENDING_ATTEMPTS)

    def test_one_below_the_limit_is_still_allowed(self):
        self.make_pending(self.user, MAX_PENDING_ATTEMPTS - 1)
        self.assertEqual(self.client.post(self.url).status_code, 200)

    def test_old_attempts_do_not_count(self):
        self.make_pending(self.user, MAX_PENDING_ATTEMPTS, age=ATTEMPT_WINDOW + timedelta(minutes=1))
        self.assertEqual(self.client.post(self.url).status_code, 200)

    def test_finished_payments_do_not_count(self):
        self.make_pending(self.user, MAX_PENDING_ATTEMPTS, status=Payment.Status.FAILED)
        self.assertEqual(self.client.post(self.url).status_code, 200)

    def test_the_limit_is_per_user(self):
        other = User.objects.create_user("ram", "ram@example.com", PASSWORD)
        self.make_pending(other, MAX_PENDING_ATTEMPTS)
        self.assertEqual(self.client.post(self.url).status_code, 200)


@override_settings(TEMPLATES=TEST_TEMPLATES, **SANDBOX)
class UpgradePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.url = reverse("payments:upgrade")

    def test_shows_plan_and_price_from_settings(self):
        response = self.client.get(self.url)
        self.assertContains(response, "30-day premium plan")
        self.assertContains(response, "NPR 150")

    @override_settings(PREMIUM_PRICE_NPR=Decimal("249.50"), PREMIUM_DAYS=60)
    def test_price_and_days_follow_the_settings(self):
        response = self.client.get(self.url)
        self.assertContains(response, "60-day premium plan")
        self.assertContains(response, "NPR 249.5")

    def test_visitor_sees_a_login_link_not_a_pay_button(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Log in to upgrade")
        self.assertContains(response, f"{reverse('accounts:login')}?next=")
        self.assertNotContains(response, reverse("payments:start"))

    def test_logged_in_user_sees_the_pay_form(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, f'action="{reverse("payments:start")}"')
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertContains(response, "Pay NPR 150 with eSewa")
        self.assertNotContains(response, "active until")

    def test_active_subscriber_sees_the_expiry_and_an_extend_button(self):
        Subscription.grant(self.user, 30)
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, "active until")
        self.assertContains(response, "Extend with eSewa")

    def test_expired_subscriber_is_treated_like_a_new_customer(self):
        Subscription.objects.create(
            user=self.user, starts_at=timezone.now() - timedelta(days=60), expires_at=timezone.now() - timedelta(days=30)
        )
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertNotContains(response, "active until")
        self.assertContains(response, "Pay NPR 150 with eSewa")

    def test_page_does_not_accept_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(self.url).status_code, 405)


@override_settings(TEMPLATES=TEST_TEMPLATES, **SANDBOX)
class ReturnPagePlaceholderTests(TestCase):
    """Day 4 placeholders: coming back from eSewa must not change any data yet."""

    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.client.force_login(self.user)
        self.payment = Payment.objects.create(user=self.user, amount="150")

    def test_pages_load(self):
        self.assertContains(self.client.get(reverse("payments:esewa_success")), "We received your return")
        self.assertContains(self.client.get(reverse("payments:esewa_failure")), "was not completed")

    def test_a_forged_success_response_changes_nothing(self):
        import base64, json

        forged = base64.b64encode(
            json.dumps({"status": "COMPLETE", "transaction_uuid": self.payment.transaction_uuid, "total_amount": "150"}).encode()
        ).decode()
        self.client.get(reverse("payments:esewa_success"), {"data": forged})
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertFalse(Subscription.objects.exists())

    def test_the_return_pages_do_not_accept_post(self):
        for name in ("payments:esewa_success", "payments:esewa_failure"):
            self.assertEqual(self.client.post(reverse(name)).status_code, 405)