import os
import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .testing import TEST_TEMPLATES

User = get_user_model()
PASSWORD = "Str0ng-pass-123"
URL = "accounts:profile_edit"


def make_image(fmt="PNG", name=None, size=(20, 20), noise=False):
    """Build a real in-memory picture. `noise=True` makes a bigger, hard-to-compress file."""
    if noise:
        image = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    else:
        image = Image.new("RGB", size, (200, 80, 40))
    buffer = BytesIO()
    image.save(buffer, format=fmt)
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}[fmt]
    return SimpleUploadedFile(name or f"photo.{ext}", buffer.getvalue(), content_type=f"image/{ext}")


def form_data(**changes):
    data = {"email": "sita@example.com", "bio": "", "phone": "", "address": ""}
    data.update(changes)
    return data


@override_settings(TEMPLATES=TEST_TEMPLATES)
class ProfileEditTests(TestCase):
    def setUp(self):
        # Uploaded files go to a throw-away folder, never into the real media/ folder.
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

        self.user = User.objects.create_user("sita", "sita@example.com", PASSWORD)
        self.client.force_login(self.user)

    def post(self, **changes):
        return self.client.post(reverse(URL), form_data(**changes))

    def saved_files(self):
        folder = os.path.join(self.media, "profiles")
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    # --- access --------------------------------------------------------------
    def test_anonymous_user_is_redirected_to_login(self):
        self.client.logout()
        response = self.client.get(reverse(URL))
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={reverse(URL)}", fetch_redirect_response=False
        )

    def test_page_shows_current_values(self):
        self.user.profile.bio = "I love dal bhat."
        self.user.profile.save()
        response = self.client.get(reverse(URL))
        self.assertContains(response, "sita@example.com")
        self.assertContains(response, "I love dal bhat.")
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_profile_page_links_to_edit_page(self):
        self.assertContains(self.client.get(reverse("accounts:profile")), reverse(URL))

    def test_user_can_only_change_their_own_profile(self):
        other = User.objects.create_user("ram", "ram@example.com", PASSWORD)
        self.post(bio="Changed by sita")
        other.profile.refresh_from_db()
        self.assertEqual(other.profile.bio, "")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.bio, "Changed by sita")

    # --- text fields -------------------------------------------------------------
    def test_update_details(self):
        response = self.post(
            email="New.Sita@Example.com", bio="Home cook.", phone="+977 9812345678", address="Dharan, Nepal"
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.email, "new.sita@example.com")
        self.assertEqual(self.user.profile.bio, "Home cook.")
        self.assertEqual(self.user.profile.phone, "+977 9812345678")
        self.assertEqual(self.user.profile.address, "Dharan, Nepal")

    def test_success_message_is_shown_on_the_profile_page(self):
        response = self.client.post(reverse(URL), form_data(bio="Hi"), follow=True)
        self.assertContains(response, "Your profile has been updated.")

    def test_keeping_your_own_email_is_allowed(self):
        self.assertRedirects(self.post(bio="Same email"), reverse("accounts:profile"))

    def test_email_used_by_someone_else_is_rejected(self):
        User.objects.create_user("ram", "ram@example.com", PASSWORD)
        response = self.post(email="RAM@example.com")
        self.assertContains(response, "An account with this email already exists.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "sita@example.com")

    def test_email_is_required(self):
        self.assertEqual(self.post(email="").status_code, 200)

    def test_invalid_phone_is_rejected(self):
        for bad in ("abc", "12", "+977-abc-123456", "98 98 98 98; DROP TABLE"):
            self.assertContains(self.post(phone=bad), "Enter a valid phone number")

    def test_valid_phone_formats_are_accepted(self):
        for good in ("9812345678", "+977 9812345678", "+977-9812345678", "01-4412345"):
            self.assertRedirects(self.post(phone=good), reverse("accounts:profile"))

    def test_bio_longer_than_500_characters_is_rejected(self):
        response = self.post(bio="x" * 501)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.post(bio="x" * 500).status_code, 302)

    # --- picture upload ----------------------------------------------------------------
    def test_png_jpg_and_webp_are_accepted(self):
        for fmt in ("PNG", "JPEG", "WEBP"):
            response = self.client.post(reverse(URL), form_data(profile_image=make_image(fmt)))
            self.assertRedirects(response, reverse("accounts:profile"), msg_prefix=fmt)

    def test_uploaded_picture_is_saved_and_shown(self):
        self.client.post(reverse(URL), form_data(profile_image=make_image("PNG", name="me.png")))
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.profile_image.name.startswith("profiles/"))
        self.assertEqual(len(self.saved_files()), 1)
        self.assertContains(self.client.get(reverse("accounts:profile")), self.user.profile.profile_image.url)

    def test_gif_is_rejected(self):
        response = self.client.post(reverse(URL), form_data(profile_image=make_image("GIF")))
        self.assertContains(response, "Please upload a JPG, PNG or WebP picture.")
        self.assertEqual(self.saved_files(), [])

    def test_a_text_file_renamed_to_png_is_rejected(self):
        fake = SimpleUploadedFile("evil.png", b"<script>alert(1)</script>", content_type="image/png")
        response = self.client.post(reverse(URL), form_data(profile_image=fake))
        self.assertContains(response, "Please upload a JPG, PNG or WebP picture.")
        self.assertEqual(self.saved_files(), [])

    def test_svg_is_rejected(self):
        svg = SimpleUploadedFile("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", content_type="image/svg+xml")
        response = self.client.post(reverse(URL), form_data(profile_image=svg))
        self.assertContains(response, "Please upload a JPG, PNG or WebP picture.")

    @override_settings(IMAGE_MAX_UPLOAD_MB=0.001)  # about 1 KB, so any real picture is too big
    def test_picture_over_the_size_limit_is_rejected(self):
        big = make_image("PNG", size=(64, 64), noise=True)
        self.assertGreater(big.size, 1024)
        response = self.client.post(reverse(URL), form_data(profile_image=big))
        self.assertContains(response, "This picture is too large.")
        self.assertEqual(self.saved_files(), [])

    def test_a_failed_upload_does_not_change_other_fields(self):
        response = self.client.post(
            reverse(URL), form_data(bio="Should not be saved", profile_image=make_image("GIF"))
        )
        self.assertEqual(response.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.bio, "")

    # --- replacing and removing -----------------------------------------------------------
    def test_replacing_a_picture_deletes_the_old_file(self):
        self.client.post(reverse(URL), form_data(profile_image=make_image("PNG", name="first.png")))
        first = self.saved_files()
        self.assertEqual(len(first), 1)

        self.client.post(reverse(URL), form_data(profile_image=make_image("JPEG", name="second.jpg")))
        second = self.saved_files()
        self.assertEqual(len(second), 1, "the old picture should be removed from disk")
        self.assertNotEqual(first, second)

    def test_saving_without_a_new_picture_keeps_the_old_one(self):
        self.client.post(reverse(URL), form_data(profile_image=make_image("PNG")))
        kept = self.saved_files()
        self.post(bio="Only the bio changed")
        self.assertEqual(self.saved_files(), kept)
        self.user.profile.refresh_from_db()
        self.assertTrue(self.user.profile.profile_image)

    def test_remove_picture_checkbox_deletes_file_and_clears_field(self):
        self.client.post(reverse(URL), form_data(profile_image=make_image("PNG")))
        self.assertEqual(len(self.saved_files()), 1)
        self.post(remove_image="on")
        self.user.profile.refresh_from_db()
        self.assertFalse(self.user.profile.profile_image)
        self.assertEqual(self.saved_files(), [])

    def test_remove_checkbox_with_no_picture_is_harmless(self):
        self.assertRedirects(self.post(remove_image="on"), reverse("accounts:profile"))
