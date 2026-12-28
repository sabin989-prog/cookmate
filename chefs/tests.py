from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

# Create your tests here.

from .models import ChefProfile

User = get_user_model()


class ChefProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("chefuser", password="pass12345")

    def make_profile(self, **extra):
        return ChefProfile.objects.create(
            user=self.user, bio="Cook", specialties="Newari",
            service_area="Kathmandu", **extra)

    def test_new_application_is_pending(self):
        profile = self.make_profile()
        self.assertEqual(profile.status, "pending")
        self.assertFalse(profile.is_approved)

    def test_approved_profile(self):
        profile = self.make_profile(status="approved")
        self.assertTrue(profile.is_approved)

    def test_one_profile_per_user(self):
        self.make_profile()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_profile()