from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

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


class ApplyViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("applicant", password="pass12345")
        self.url = reverse("chefs:apply")
        self.data = {
            "bio": "I have cooked Newari food for family events for many years.",
            "specialties": "Newari, grills",
            "experience_years": 5,
            "service_area": "Kathmandu Valley",
        }

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_logged_in_user_sees_form(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["form"])

    def test_valid_application_is_pending(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, self.data)
        self.assertRedirects(response, self.url)
        profile = ChefProfile.objects.get(user=self.user)
        self.assertEqual(profile.status, "pending")

    def test_status_cannot_be_set_from_form(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {**self.data, "status": "approved", "rejection_reason": "x"})
        profile = ChefProfile.objects.get(user=self.user)
        self.assertEqual(profile.status, "pending")
        self.assertEqual(profile.rejection_reason, "")

    def test_second_application_is_not_created(self):
        self.client.force_login(self.user)
        self.client.post(self.url, self.data)
        self.client.post(self.url, {**self.data, "bio": "A different bio that is long enough to pass."})
        self.assertEqual(ChefProfile.objects.filter(user=self.user).count(), 1)

    def test_rejected_user_can_reapply(self):
        ChefProfile.objects.create(
            user=self.user, bio="old", specialties="x", service_area="y",
            status="rejected", rejection_reason="Needs more detail")
        self.client.force_login(self.user)
        self.client.post(self.url, self.data)
        profile = ChefProfile.objects.get(user=self.user)
        self.assertEqual(profile.status, "pending")
        self.assertEqual(profile.rejection_reason, "")

    def test_short_bio_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {**self.data, "bio": "Too short"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ChefProfile.objects.filter(user=self.user).exists())