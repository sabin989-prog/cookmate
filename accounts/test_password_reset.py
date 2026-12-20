import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .testing import TEST_TEMPLATES

User = get_user_model()
OLD = "Old-pass-12345"
NEW = "Brand-new-pass-678"


@override_settings(TEMPLATES=TEST_TEMPLATES)
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sita", "sita@example.com", OLD)

    def request_reset(self, email="sita@example.com"):
        return self.client.post(reverse("accounts:password_reset"), {"email": email})

    def reset_link_from_email(self):
        match = re.search(r"https?://[^/\s]+(/accounts/reset/[^/\s]+/[^/\s]+/)", mail.outbox[0].body)
        self.assertIsNotNone(match, "the email has no reset link")
        return match.group(1)

    # --- pages ------------------------------------------------------------
    def test_reset_page_loads(self):
        self.assertEqual(self.client.get(reverse("accounts:password_reset")).status_code, 200)

    def test_login_page_links_to_reset(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:password_reset"))

    def test_url_names_resolve(self):
        self.assertEqual(reverse("accounts:password_reset"), "/accounts/password-reset/")
        self.assertEqual(reverse("accounts:password_reset_done"), "/accounts/password-reset/done/")
        self.assertEqual(reverse("accounts:password_reset_complete"), "/accounts/reset/done/")

    # --- sending the email --------------------------------------------------
    def test_existing_email_sends_one_email_with_a_link(self):
        response = self.request_reset()
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["sita@example.com"])
        self.assertEqual(message.subject, "Reset your CookMate password")
        self.assertIn("sita", message.body)
        self.reset_link_from_email()

    def test_email_match_ignores_letter_case(self):
        self.request_reset("SITA@Example.com")
        self.assertEqual(len(mail.outbox), 1)

    def test_unknown_email_looks_the_same_and_sends_nothing(self):
        response = self.request_reset("nobody@example.com")
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_deactivated_user_gets_no_email(self):
        self.user.is_active = False
        self.user.save()
        self.request_reset()
        self.assertEqual(len(mail.outbox), 0)

    def test_empty_or_invalid_email_is_rejected(self):
        for value in ("", "not-an-email"):
            response = self.request_reset(value)
            self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    # --- using the link -----------------------------------------------------
    def test_full_flow_changes_the_password(self):
        self.request_reset()
        link = self.reset_link_from_email()

        redirect = self.client.get(link)  # Django swaps the token for a session value
        self.assertEqual(redirect.status_code, 302)
        form_url = redirect["Location"]
        self.assertContains(self.client.get(form_url), "Choose a new password")

        done = self.client.post(form_url, {"new_password1": NEW, "new_password2": NEW})
        self.assertRedirects(done, reverse("accounts:password_reset_complete"))

        self.client.logout()
        self.assertFalse(self.client.login(username="sita", password=OLD))
        self.assertTrue(self.client.login(username="sita", password=NEW))

    def test_link_cannot_be_used_twice(self):
        self.request_reset()
        link = self.reset_link_from_email()
        form_url = self.client.get(link)["Location"]
        self.client.post(form_url, {"new_password1": NEW, "new_password2": NEW})

        second = self.client.get(link, follow=True)
        self.assertContains(second, "This link does not work")

    def test_garbage_link_shows_a_friendly_message(self):
        url = reverse("accounts:password_reset_confirm", args=["MQ", "bad-token"])
        response = self.client.get(url, follow=True)
        self.assertContains(response, "This link does not work")

    def test_mismatched_and_weak_passwords_are_rejected(self):
        self.request_reset()
        form_url = self.client.get(self.reset_link_from_email())["Location"]

        mismatch = self.client.post(form_url, {"new_password1": NEW, "new_password2": "different"})
        self.assertEqual(mismatch.status_code, 200)
        weak = self.client.post(form_url, {"new_password1": "12345678", "new_password2": "12345678"})
        self.assertEqual(weak.status_code, 200)

        self.assertTrue(User.objects.get(username="sita").check_password(OLD))
