import shutil
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .choices import STATUS_APPROVED
from .models import Recipe
from .tests import make_recipe


class SmokeRecipesCommandTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.media, ignore_errors=True)
        super().tearDownClass()

    def run_command(self):
        out = StringIO()
        # skip_checks=False also runs Django's system checks, as `manage.py smoke_recipes` does
        call_command("smoke_recipes", "--skip-media-url", stdout=out, skip_checks=False)
        return out.getvalue()

    def test_passes_and_cleans_up_after_itself(self):
        author = get_user_model().objects.create_user("someone", password="pw")
        make_recipe(author, "Existing", STATUS_APPROVED)
        output = self.run_command()
        self.assertIn("[PASS] Create form accepts a recipe with an image", output)
        self.assertIn("[PASS] Uploaded image file is on disk", output)
        self.assertIn("0 failed", output)
        self.assertFalse(Recipe.objects.filter(title="Smoke Test Recipe").exists())
        self.assertFalse(get_user_model().objects.filter(username="smoke_test_user").exists())

    def test_fails_loudly_when_there_is_no_sample_data(self):
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command("smoke_recipes", "--skip-media-url", stdout=out)
        self.assertIn("[FAIL] Approved recipes exist", out.getvalue())
