from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify

from .choices import LOCATION_CHOICES, SEASON_CHOICES, STATUS_CHOICES, STATUS_PENDING


class Recipe(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, editable=False)
    description = models.TextField()
    image = models.ImageField(upload_to="recipes/", blank=True, null=True)
    video = models.FileField(upload_to="recipes/videos/", blank=True, null=True)
    cooking_time = models.PositiveIntegerField(
        validators=[MinValueValidator(1)], help_text="Cooking time in minutes"
    )
    location = models.CharField(max_length=30, choices=LOCATION_CHOICES)
    season = models.CharField(max_length=20, choices=SEASON_CHOICES)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recipes"
    )
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    rejection_reason = models.TextField(blank=True)
    view_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def _make_unique_slug(self):
        base = slugify(self.title)[:200] or "recipe"
        slug, n = base, 2
        while Recipe.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug = f"{base}-{n}"
            n += 1
        return slug

    def save(self, *args, **kwargs):
        # Slug is created once and never changed, so old links keep working.
        if not self.slug:
            self.slug = self._make_unique_slug()
        super().save(*args, **kwargs)


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name="ingredients"
    )
    name = models.CharField(max_length=120)
    quantity = models.CharField(max_length=60)

    def __str__(self):
        return f"{self.quantity} {self.name}"


class RecipeStep(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="steps")
    step_number = models.PositiveIntegerField()
    instruction = models.TextField()

    class Meta:
        ordering = ["step_number"]
        unique_together = ("recipe", "step_number")

    def __str__(self):
        return f"{self.recipe.title} - step {self.step_number}"
