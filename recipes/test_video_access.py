from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from .choices import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from .models import Recipe
from .video_access import can_watch_video

User = get_user_model()


class CanWatchVideoTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="pw")
        self.other = User.objects.create_user("other", password="pw")
        self.staff = User.objects.create_user("staff", password="pw", is_staff=True)
        self.visitor = AnonymousUser()
        self.everyone = {"visitor": self.visitor, "other": self.other, "owner": self.owner, "staff": self.staff}

    def recipe(self, status, video="recipes/videos/clip.mp4"):
        return Recipe(title="R", author=self.owner, status=status, video=video)

    def test_nobody_can_watch_a_recipe_without_a_video(self):
        for status in (STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED):
            for name, user in self.everyone.items():
                with self.subTest(status=status, viewer=name):
                    self.assertFalse(can_watch_video(user, self.recipe(status, video="")))
                    self.assertFalse(can_watch_video(user, self.recipe(status, video=None)))

    def test_everyone_can_watch_an_approved_recipes_video(self):
        for name, user in self.everyone.items():
            with self.subTest(viewer=name):
                self.assertTrue(can_watch_video(user, self.recipe(STATUS_APPROVED)))

    def test_only_the_owner_and_staff_can_watch_an_unapproved_recipes_video(self):
        for status in (STATUS_PENDING, STATUS_REJECTED):
            for name, user in self.everyone.items():
                with self.subTest(status=status, viewer=name):
                    expected = name in ("owner", "staff")
                    self.assertEqual(can_watch_video(user, self.recipe(status)), expected)

    def test_the_authors_premium_status_does_not_matter(self):
        # Expired premium: the existing approved video stays watchable; the rule never looks at the author's role.
        self.assertTrue(can_watch_video(self.other, self.recipe(STATUS_APPROVED)))
