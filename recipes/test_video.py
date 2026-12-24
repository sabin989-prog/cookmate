import os
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .choices import STATUS_PENDING
from .forms import RecipeForm
from .models import Recipe
from .test_manage import ManageBase, build_edit_payload
from .validators import validate_video

User = get_user_model()

# The role helper is a stub (always False) until Week 3, so tests switch it on here.
PERMISSION = "accounts.permissions.can_upload_video"


def allow_video():
    return mock.patch(PERMISSION, return_value=True)


MP4_HEADER = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00"
WEBM_HEADER = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01"


def make_video(name="clip.mp4", header=None, size=2048):
    if header is None:
        header = WEBM_HEADER if name.endswith(".webm") else MP4_HEADER
    content_type = "video/webm" if name.endswith(".webm") else "video/mp4"
    return SimpleUploadedFile(name, header + b"0" * (size - len(header)), content_type=content_type)


def create_payload(**overrides):
    data = {
        "title": "Video Recipe", "description": "Watch it", "cooking_time": 25,
        "location": "hills", "season": "winter",
        "ingredients-TOTAL_FORMS": 1, "ingredients-INITIAL_FORMS": 0,
        "ingredients-MIN_NUM_FORMS": 0, "ingredients-MAX_NUM_FORMS": 1000,
        "ingredients-0-name": "Rice", "ingredients-0-quantity": "1 cup",
        "steps-TOTAL_FORMS": 1, "steps-INITIAL_FORMS": 0,
        "steps-MIN_NUM_FORMS": 0, "steps-MAX_NUM_FORMS": 1000,
        "steps-0-instruction": "Cook it",
    }
    data.update(overrides)
    return data


class ValidateVideoTests(SimpleTestCase):
    def test_accepts_mp4_and_webm(self):
        validate_video(make_video("a.mp4"))
        validate_video(make_video("a.webm"))

    def test_rejects_other_extensions(self):
        for name in ("a.avi", "a.mov", "a.mkv", "a.txt"):
            with self.assertRaisesMessage(ValidationError, "MP4 or WebM"):
                validate_video(make_video(name))

    def test_rejects_a_text_file_renamed_to_mp4(self):
        fake = SimpleUploadedFile("fake.mp4", b"just some text, not a video")
        with self.assertRaisesMessage(ValidationError, "not a valid"):
            validate_video(fake)

    def test_rejects_webm_content_with_mp4_extension(self):
        with self.assertRaisesMessage(ValidationError, "not a valid"):
            validate_video(make_video("a.mp4", header=WEBM_HEADER))

    @override_settings(RECIPE_VIDEO_MAX_MB=1)
    def test_size_limit_comes_from_settings(self):
        validate_video(make_video("ok.mp4", size=1024 * 1024))  # exactly at the limit
        with self.assertRaisesMessage(ValidationError, "maximum size is 1 MB"):
            validate_video(make_video("big.mp4", size=1024 * 1024 + 1))

    def test_default_limit_is_50_mb(self):
        with self.assertRaisesMessage(ValidationError, "50 MB"):
            validate_video(make_video("big.mp4", size=50 * 1024 * 1024 + 1))

    def test_file_can_still_be_read_after_validation(self):
        upload = make_video("a.mp4")
        validate_video(upload)
        self.assertEqual(upload.read(4), MP4_HEADER[:4])


class RecipeFormVideoTests(TestCase):
    base = dict(title="Form Test", description="x", cooking_time=15, location="hills", season="winter")

    def setUp(self):
        self.user = User.objects.create_user("videouser", password="pw")

    def test_video_field_is_removed_for_users_who_cannot_upload(self):
        self.assertNotIn("video", RecipeForm(user=self.user).fields)
        self.assertNotIn("video", RecipeForm().fields)  # no user given

    def test_video_upload_is_rejected_for_users_who_cannot_upload(self):
        form = RecipeForm(data=self.base, files={"video": make_video()}, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn("premium members and chefs", form.non_field_errors()[0])

    def test_allowed_user_gets_the_field_with_help_text(self):
        with allow_video():
            form = RecipeForm(user=self.user)
        self.assertIn("video", form.fields)
        self.assertIn("MP4 or WebM, maximum 50 MB", form.fields["video"].help_text)

    def test_allowed_user_valid_and_invalid_videos(self):
        with allow_video():
            good = RecipeForm(data=self.base, files={"video": make_video()}, user=self.user)
            bad = RecipeForm(data=self.base, files={"video": make_video("clip.avi")}, user=self.user)
            no_video = RecipeForm(data=self.base, user=self.user)
        self.assertTrue(good.is_valid(), good.errors)
        self.assertFalse(bad.is_valid())
        self.assertIn("video", bad.errors)
        self.assertTrue(no_video.is_valid(), no_video.errors)  # video stays optional


class CreateWithVideoTests(ManageBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.url = reverse("recipes:create")

    def test_blocked_user_sees_notice_and_no_video_field(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Video upload is available to premium members and chefs.")
        self.assertNotContains(response, 'name="video"')

    def test_allowed_user_sees_the_video_field(self):
        with allow_video():
            response = self.client.get(self.url)
        self.assertContains(response, 'name="video"')
        self.assertContains(response, "MP4 or WebM, maximum 50 MB")
        self.assertNotContains(response, "Video upload is available to premium members")

    def test_blocked_user_cannot_upload_a_video(self):
        response = self.client.post(self.url, create_payload(video=make_video()))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "available to premium members and chefs")
        self.assertFalse(Recipe.objects.filter(title="Video Recipe").exists())

    def test_blocked_user_can_still_create_without_a_video(self):
        self.client.post(self.url, create_payload())
        recipe = Recipe.objects.get(title="Video Recipe")
        self.assertFalse(recipe.video)

    def test_allowed_user_creates_a_pending_recipe_with_a_video(self):
        with allow_video():
            self.client.post(self.url, create_payload(video=make_video()))
        recipe = Recipe.objects.get(title="Video Recipe")
        self.assertEqual(recipe.status, STATUS_PENDING)
        self.assertTrue(recipe.video.name.startswith("recipes/videos/"))
        self.assertTrue(os.path.exists(recipe.video.path))

    def test_view_drops_the_video_if_permission_is_lost_after_the_form(self):
        # 1st call (form) says yes, 2nd call (view safeguard) says no.
        with mock.patch(PERMISSION, side_effect=[True, False]):
            self.client.post(self.url, create_payload(video=make_video()))
        recipe = Recipe.objects.get(title="Video Recipe")
        self.assertFalse(recipe.video)

    def test_invalid_video_types_are_rejected(self):
        with allow_video():
            response = self.client.post(self.url, create_payload(video=make_video("clip.avi")))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "MP4 or WebM")
        self.assertFalse(Recipe.objects.filter(title="Video Recipe").exists())

    @override_settings(RECIPE_VIDEO_MAX_MB=1)
    def test_oversized_video_is_rejected(self):
        with allow_video():
            response = self.client.post(
                self.url, create_payload(video=make_video("big.mp4", size=1024 * 1024 + 1)))
        self.assertContains(response, "maximum size is 1 MB")
        self.assertFalse(Recipe.objects.filter(title="Video Recipe").exists())


class EditAndDeleteWithVideoTests(ManageBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)

    def upload(self, name):
        with allow_video():
            self.client.post(self.edit_url, build_edit_payload(self.recipe, video=make_video(name)))
        self.recipe.refresh_from_db()

    def test_owner_can_add_a_video_when_allowed(self):
        self.upload("first.mp4")
        self.assertTrue(os.path.exists(self.recipe.video.path))
        self.assertEqual(self.recipe.status, STATUS_PENDING)

    def test_replacing_the_video_deletes_the_old_file(self):
        self.upload("first.mp4")
        old_path = self.recipe.video.path
        self.upload("second.webm")
        self.assertTrue(os.path.exists(self.recipe.video.path))
        self.assertNotEqual(self.recipe.video.path, old_path)
        self.assertFalse(os.path.exists(old_path))

    def test_clearing_the_video_deletes_the_file(self):
        self.upload("first.mp4")
        path = self.recipe.video.path
        with allow_video():
            self.client.post(self.edit_url, build_edit_payload(self.recipe, **{"video-clear": "on"}))
        self.recipe.refresh_from_db()
        self.assertFalse(self.recipe.video)
        self.assertFalse(os.path.exists(path))

    def test_user_who_lost_the_right_keeps_the_existing_video(self):
        self.upload("first.mp4")
        name = self.recipe.video.name
        # Right is gone (expired premium): a normal edit must not touch the video.
        self.client.post(self.edit_url, build_edit_payload(self.recipe, title="Edited later"))
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Edited later")
        self.assertEqual(self.recipe.video.name, name)
        self.assertTrue(os.path.exists(self.recipe.video.path))

    def test_user_who_lost_the_right_cannot_upload_a_new_one(self):
        self.upload("first.mp4")
        name = self.recipe.video.name
        response = self.client.post(
            self.edit_url, build_edit_payload(self.recipe, video=make_video("second.mp4")))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "available to premium members and chefs")
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.video.name, name)

    def test_deleting_the_recipe_removes_the_video_file(self):
        self.upload("first.mp4")
        path = self.recipe.video.path
        self.client.post(self.delete_url)
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())
        self.assertFalse(os.path.exists(path))
