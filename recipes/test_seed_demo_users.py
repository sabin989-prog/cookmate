from io import StringIO
from unittest import skipIf, skipUnless

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

User = get_user_model()
DEMO = ("demo_regular", "demo_premium", "demo_expired", "demo_chef", "demo_admin")


def get_model(app, name):
    try:
        return apps.get_model(app, name)
    except LookupError:
        return None


Subscription = get_model("payments", "Subscription")
ChefProfile = get_model("chefs", "ChefProfile")


def seed(*extra):
    out = StringIO()
    call_command("seed_demo_users", "--force", *extra, stdout=out, skip_checks=False)
    return out.getvalue()


class SeedDemoUsersTests(TestCase):
    def test_refuses_when_debug_is_off_without_force(self):
        # Django's test runner always runs with DEBUG off.
        with self.assertRaises(CommandError):
            call_command("seed_demo_users", stdout=StringIO())
        self.assertFalse(User.objects.filter(username__in=DEMO).exists())

    def test_creates_one_account_per_role_with_the_right_flags(self):
        seed()
        self.assertEqual(User.objects.filter(username__in=DEMO).count(), 5)
        for name in DEMO:
            user = User.objects.get(username=name)
            self.assertEqual((user.is_staff, user.is_superuser), ((True, True) if name == "demo_admin" else (False, False)))
            self.assertTrue(user.check_password("demo-pass-123"))

    def test_can_be_run_twice_and_the_password_can_be_chosen(self):
        seed()
        seed("--password", "another-pass-9")
        self.assertEqual(User.objects.filter(username__in=DEMO).count(), 5)
        self.assertTrue(User.objects.get(username="demo_chef").check_password("another-pass-9"))

    @skipIf(Subscription is not None, "Subscription exists: the other tests cover it")
    def test_says_what_it_skipped_while_the_subscription_model_is_missing(self):
        self.assertIn("[SKIP] payments.Subscription not found yet", seed())

    @skipIf(ChefProfile is not None, "ChefProfile exists: the other tests cover it")
    def test_says_what_it_skipped_while_the_chef_model_is_missing(self):
        self.assertIn("[SKIP] chefs.ChefProfile not found yet", seed())

    @skipUnless(Subscription is not None, "needs Member 1's Subscription model")
    def test_premium_is_active_and_expired_has_ended(self):
        seed()
        premium = Subscription.objects.get(user__username="demo_premium")
        expired = Subscription.objects.get(user__username="demo_expired")
        self.assertGreater(premium.expires_at, timezone.now())
        self.assertLess(expired.expires_at, timezone.now())
        self.assertEqual((premium.status, expired.status), ("active", "expired"))
        seed()  # running again resets instead of duplicating
        self.assertEqual(Subscription.objects.filter(user__username__in=("demo_premium", "demo_expired")).count(), 2)

    @skipUnless(ChefProfile is not None, "needs Member 3's ChefProfile model")
    def test_chef_has_an_approved_profile(self):
        seed()
        profile = ChefProfile.objects.get(user__username="demo_chef")
        self.assertEqual(profile.status, "approved")
        seed()
        self.assertEqual(ChefProfile.objects.filter(user__username="demo_chef").count(), 1)
