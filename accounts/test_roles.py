"""The three role helpers, against real data: Subscription rows and ChefProfile rows."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.utils import timezone

from chefs.models import ChefProfile
from payments.models import Subscription

from .permissions import can_upload_video, is_chef, is_premium

User = get_user_model()


def make_user(name="sita", **extra):
    return User.objects.create_user(name, f"{name}@example.com", "Str0ng-pass-123", **extra)


def give_subscription(user, starts_days_ago, expires_in_days):
    now = timezone.now()
    return Subscription.objects.create(
        user=user, starts_at=now - timedelta(days=starts_days_ago), expires_at=now + timedelta(days=expires_in_days)
    )


def make_chef(user, status):
    return ChefProfile.objects.create(
        user=user, bio="Cook", specialties="Newari", experience_years=3, service_area="Kathmandu", status=status
    )


class IsPremiumTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_no_subscription_means_not_premium(self):
        self.assertFalse(is_premium(self.user))

    def test_active_subscription_means_premium(self):
        give_subscription(self.user, 5, 25)
        self.assertTrue(is_premium(self.user))

    def test_expired_subscription_means_not_premium(self):
        give_subscription(self.user, 40, -10)
        self.assertFalse(is_premium(self.user))

    def test_the_moment_it_expires_premium_ends(self):
        subscription = give_subscription(self.user, 5, 25)
        self.assertTrue(is_premium(self.user))
        subscription.expires_at = timezone.now() - timedelta(seconds=1)
        subscription.save()
        self.assertFalse(is_premium(self.user))

    def test_renewing_an_expired_subscription_makes_the_user_premium_again(self):
        give_subscription(self.user, 40, -10)
        Subscription.grant(self.user, 30)
        self.assertTrue(is_premium(self.user))

    def test_someone_elses_subscription_does_not_count(self):
        give_subscription(make_user("ram"), 5, 25)
        self.assertFalse(is_premium(self.user))

    def test_visitors_and_unsaved_users(self):
        self.assertFalse(is_premium(AnonymousUser()))
        self.assertFalse(is_premium(User(username="unsaved")))

    def test_a_subscription_can_be_created_with_status_as_in_the_decision_log(self):
        now = timezone.now()
        subscription = Subscription.objects.create(
            user=self.user, starts_at=now, expires_at=now + timedelta(days=1), status="expired"  # ignored: derived
        )
        self.assertEqual(subscription.status, "active")

    def test_one_query(self):
        with self.assertNumQueries(1):
            is_premium(self.user)


class IsChefTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_no_application_means_not_a_chef(self):
        self.assertFalse(is_chef(self.user))

    def test_only_an_approved_application_counts(self):
        for status, expected in (
            (ChefProfile.Status.PENDING, False),
            (ChefProfile.Status.REJECTED, False),
            (ChefProfile.Status.APPROVED, True),
        ):
            ChefProfile.objects.filter(user=self.user).delete()
            make_chef(self.user, status)
            self.assertEqual(is_chef(self.user), expected, status)

    def test_a_chef_who_is_later_rejected_stops_being_a_chef(self):
        profile = make_chef(self.user, ChefProfile.Status.APPROVED)
        self.assertTrue(is_chef(self.user))
        profile.status = ChefProfile.Status.REJECTED
        profile.save()
        self.assertFalse(is_chef(self.user))

    def test_visitors_and_unsaved_users(self):
        self.assertFalse(is_chef(AnonymousUser()))
        self.assertFalse(is_chef(User(username="unsaved")))

    def test_one_query(self):
        with self.assertNumQueries(1):
            is_chef(self.user)


class CanUploadVideoTests(TestCase):
    def test_regular_user_cannot(self):
        self.assertFalse(can_upload_video(make_user()))

    def test_premium_user_can(self):
        user = make_user()
        give_subscription(user, 5, 25)
        self.assertTrue(can_upload_video(user))

    def test_expired_premium_user_cannot(self):
        user = make_user()
        give_subscription(user, 40, -10)
        self.assertFalse(can_upload_video(user))

    def test_approved_chef_can_without_paying(self):
        user = make_user()
        make_chef(user, ChefProfile.Status.APPROVED)
        self.assertTrue(can_upload_video(user))
        self.assertFalse(is_premium(user))

    def test_pending_chef_cannot(self):
        user = make_user()
        make_chef(user, ChefProfile.Status.PENDING)
        self.assertFalse(can_upload_video(user))

    def test_staff_can(self):
        self.assertTrue(can_upload_video(make_user(is_staff=True)))

    def test_visitor_cannot(self):
        self.assertFalse(can_upload_video(AnonymousUser()))

    def test_a_premium_chef_is_both(self):
        user = make_user()
        give_subscription(user, 5, 25)
        make_chef(user, ChefProfile.Status.APPROVED)
        self.assertTrue(is_premium(user) and is_chef(user) and can_upload_video(user))