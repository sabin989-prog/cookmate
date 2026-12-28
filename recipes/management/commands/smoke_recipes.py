"""Smoke test for recipes, uploads and media (Member 2, Week 3 Day 2).

Run it anywhere the project runs, most usefully inside the Docker container:

    docker compose exec <service> python manage.py smoke_recipes

It checks migrations, sample data, the list and detail pages, that MEDIA_ROOT is writable,
a real image upload through the create form, and that the uploaded image URL is served.
It creates one throw-away user and recipe and removes them (and their files) afterwards.
Exit code is non-zero if anything fails, so it can also be used in CI.
"""
import io

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.urls import reverse

from accounts import permissions

from recipes.choices import STATUS_APPROVED
from recipes.models import Recipe

SMOKE_USER = "smoke_test_user"
SMOKE_TITLE = "Smoke Test Recipe"


def make_png():
    from PIL import Image  # also proves Pillow works in this environment

    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), "orange").save(buffer, "PNG")
    return SimpleUploadedFile("smoke.png", buffer.getvalue(), content_type="image/png")


class Command(BaseCommand):
    help = "Check that recipes, uploads and media work in this environment (for example Docker)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-media-url", action="store_true",
            help="Do not check that uploaded images are served over HTTP (use when a web server serves /media/).")

    def handle(self, *args, **options):
        self.passed = self.failed = 0
        User = get_user_model()
        host = next((h for h in settings.ALLOWED_HOSTS if h != "*" and not h.startswith(".")), "localhost")
        client = Client(SERVER_NAME=host)
        recipe = user = None

        try:
            # 1. migrations
            plan = MigrationExecutor(connection).migration_plan(
                MigrationExecutor(connection).loader.graph.leaf_nodes())
            self.report(not plan, "Database migrations are applied",
                       f"{len(plan)} migration(s) pending: run `python manage.py migrate`")

            # 2. sample data
            approved = Recipe.objects.filter(status=STATUS_APPROVED).first()
            self.report(approved is not None, "Approved recipes exist",
                       "none found: run `python manage.py loaddata fixtures/sample_recipes.json`")

            # 3. pages
            self.report(client.get(reverse("recipes:list")).status_code == 200, "Recipe list page returns 200")
            if approved:
                code = client.get(reverse("recipes:detail", args=[approved.slug])).status_code
                self.report(code == 200, f"Recipe detail page returns 200 ({approved.slug})", f"got {code}")

            # 4. media folders writable
            self.check_media_writable()

            # 5. image upload through the real create form
            User.objects.filter(username=SMOKE_USER).delete()
            Recipe.objects.filter(title=SMOKE_TITLE).delete()
            user = User.objects.create_user(SMOKE_USER, password="smoke-only-password")
            client.force_login(user)
            response = client.post(reverse("recipes:create"), self.create_payload(image=make_png()))
            recipe = Recipe.objects.filter(title=SMOKE_TITLE).first()
            created = response.status_code == 302 and recipe is not None
            self.report(created, "Create form accepts a recipe with an image",
                       f"status {response.status_code}; the form did not save the recipe")
            if recipe is not None:
                self.report(bool(recipe.image) and self.file_exists(recipe), "Uploaded image file is on disk (MEDIA_ROOT)",
                           f"{recipe.image.name or 'no file'} not found under {settings.MEDIA_ROOT}")

                # 6. media served
                if options["skip_media_url"]:
                    self.skip("Uploaded image URL is served (skipped by --skip-media-url)")
                elif recipe.image:
                    code = client.get(recipe.image.url).status_code
                    self.report(code == 200, f"Uploaded image URL is served ({recipe.image.url})",
                               f"got {code}: with DEBUG off Django does not serve /media/; add a media route or web server")

            # 7. video
            if permissions.can_upload_video(user):
                self.skip("Video upload (covered by the test suite)")
            else:
                self.skip("Video upload (the role helper does not allow this user yet; expected until Week 3 Day 4)")
        finally:
            self.cleanup(recipe, user)

        self.stdout.write("")
        summary = f"{self.passed} passed, {self.failed} failed"
        if self.failed:
            raise CommandError(summary)
        self.stdout.write(self.style.SUCCESS(summary))

    # ---- helpers ----
    def report(self, ok, label, hint=""):
        if ok:
            self.passed += 1
            self.stdout.write(self.style.SUCCESS(f"[PASS] {label}"))
        else:
            self.failed += 1
            self.stdout.write(self.style.ERROR(f"[FAIL] {label}" + (f" -> {hint}" if hint else "")))

    def skip(self, label):
        self.stdout.write(self.style.WARNING(f"[SKIP] {label}"))

    def check_media_writable(self):
        import os
        root = str(settings.MEDIA_ROOT)
        try:
            for sub in ("recipes", "recipes/videos"):
                folder = os.path.join(root, sub)
                os.makedirs(folder, exist_ok=True)
                probe = os.path.join(folder, ".smoke_probe")
                with open(probe, "w") as handle:
                    handle.write("ok")
                os.remove(probe)
            self.report(True, f"MEDIA_ROOT is writable ({root})")
        except OSError as error:
            self.report(False, f"MEDIA_ROOT is writable ({root})", f"{error}: check the media volume and its permissions")

    def file_exists(self, recipe):
        import os
        try:
            return os.path.exists(recipe.image.path)
        except (ValueError, NotImplementedError):
            return False

    def create_payload(self, **extra):
        data = {
            "title": SMOKE_TITLE, "description": "Created by smoke_recipes", "cooking_time": 5,
            "location": "hills", "season": "winter",
            "ingredients-TOTAL_FORMS": 1, "ingredients-INITIAL_FORMS": 0,
            "ingredients-MIN_NUM_FORMS": 0, "ingredients-MAX_NUM_FORMS": 1000,
            "ingredients-0-name": "Water", "ingredients-0-quantity": "1 cup",
            "steps-TOTAL_FORMS": 1, "steps-INITIAL_FORMS": 0,
            "steps-MIN_NUM_FORMS": 0, "steps-MAX_NUM_FORMS": 1000,
            "steps-0-instruction": "Boil it",
        }
        data.update(extra)
        return data

    def cleanup(self, recipe, user):
        """Remove the test recipe, its image file and the test user, whatever happened."""
        recipe = recipe or Recipe.objects.filter(title=SMOKE_TITLE).first()
        if recipe is not None:
            image, video = recipe.image, recipe.video
            recipe.delete()
            if image:
                image.delete(save=False)
            if video:
                video.delete(save=False)
        get_user_model().objects.filter(username=SMOKE_USER).delete()
