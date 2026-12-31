from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from .admin import ChefProfileAdminForm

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


class AdminActionTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser("boss", "boss@example.com", "pass12345")
        self.applicant = User.objects.create_user("c1", password="pass12345")
        self.profile = ChefProfile.objects.create(
            user=self.applicant, bio="Cook with many years of experience.",
            specialties="Newari", service_area="Kathmandu")
        self.url = reverse("admin:chefs_chefprofile_changelist")

    def post_action(self, action, **extra):
        data = {"action": action, "_selected_action": [self.profile.pk], **extra}
        return self.client.post(self.url, data)

    def test_approve_action(self):
        self.client.force_login(self.admin_user)
        self.post_action("approve_applications")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, "approved")

    def test_approve_clears_old_reason(self):
        self.profile.status = "rejected"
        self.profile.rejection_reason = "Needs more detail"
        self.profile.save()
        self.client.force_login(self.admin_user)
        self.post_action("approve_applications")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.rejection_reason, "")

    def test_reject_first_asks_for_reason(self):
        self.client.force_login(self.admin_user)
        response = self.post_action("reject_applications")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reason for rejection")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, "pending")

    def test_reject_with_reason(self):
        self.client.force_login(self.admin_user)
        self.post_action("reject_applications", apply="1", reason="Please add more detail.")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, "rejected")
        self.assertEqual(self.profile.rejection_reason, "Please add more detail.")

    def test_reject_without_reason_does_nothing(self):
        self.client.force_login(self.admin_user)
        self.post_action("reject_applications", apply="1", reason="   ")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, "pending")

    def test_non_staff_cannot_run_actions(self):
        self.client.force_login(self.applicant)
        response = self.post_action("approve_applications")
        self.assertEqual(response.status_code, 302)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, "pending")

    def test_admin_form_requires_reason_when_rejected(self):
        form = ChefProfileAdminForm(data={
            "user": self.applicant.pk, "bio": "Cook", "specialties": "x",
            "experience_years": 1, "service_area": "y",
            "status": "rejected", "rejection_reason": ""}, instance=self.profile)
        self.assertFalse(form.is_valid())
        self.assertIn("rejection_reason", form.errors)

    def test_rejected_applicant_sees_reason_on_apply_page(self):
        self.profile.status = "rejected"
        self.profile.rejection_reason = "Please add more detail."
        self.profile.save()
        self.client.force_login(self.applicant)
        response = self.client.get(reverse("chefs:apply"))
        self.assertContains(response, "Please add more detail.")

class ChefPagesTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("approvedchef", password="pass12345")
        self.pending_user = User.objects.create_user("pendingchef", password="pass12345")
        self.staff = User.objects.create_user("staffer", password="pass12345", is_staff=True)
        self.visitor = User.objects.create_user("visitor", password="pass12345")
        self.approved = ChefProfile.objects.create(
            user=self.owner, bio="Cook", specialties="Newari",
            service_area="Kathmandu", status="approved")
        self.pending = ChefProfile.objects.create(
            user=self.pending_user, bio="Cook", specialties="Grills",
            service_area="Lalitpur", status="pending")

    def test_list_shows_only_approved(self):
        response = self.client.get(reverse("chefs:list"))
        self.assertContains(response, "approvedchef")
        self.assertNotContains(response, "pendingchef")

    def test_detail_of_approved_chef_is_public(self):
        response = self.client.get(reverse("chefs:detail", args=[self.approved.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Newari")

    def test_detail_of_pending_chef_is_404_for_public(self):
        response = self.client.get(reverse("chefs:detail", args=[self.pending.pk]))
        self.assertEqual(response.status_code, 404)

    def test_detail_of_pending_chef_is_404_for_other_users(self):
        self.client.force_login(self.visitor)
        response = self.client.get(reverse("chefs:detail", args=[self.pending.pk]))
        self.assertEqual(response.status_code, 404)

    def test_owner_and_staff_can_preview_pending(self):
        for person in (self.pending_user, self.staff):
            self.client.force_login(person)
            response = self.client.get(reverse("chefs:detail", args=[self.pending.pk]))
            self.assertEqual(response.status_code, 200)

    def test_missing_chef_is_404(self):
        response = self.client.get(reverse("chefs:detail", args=[9999]))
        self.assertEqual(response.status_code, 404)

    def test_visitor_is_asked_to_log_in_to_book(self):
        response = self.client.get(reverse("chefs:detail", args=[self.approved.pk]))
        self.assertContains(response, "Log in with a premium account")

    def test_private_details_are_not_shown(self):
        self.owner.email = "secret@example.com"
        self.owner.save()
        response = self.client.get(reverse("chefs:detail", args=[self.approved.pk]))
        self.assertNotContains(response, "secret@example.com")