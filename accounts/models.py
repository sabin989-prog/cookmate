from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """Extra information for every user. Created automatically when a user registers."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    profile_image = models.ImageField(upload_to="profiles/", blank=True, null=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"Profile of {self.user.get_username()}"


class SavedRecipe(models.Model):
    """A recipe a user has saved to find again later. One row per (user, recipe)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_recipes",
    )
    recipe = models.ForeignKey(
        "recipes.Recipe",
        on_delete=models.CASCADE,
        related_name="saves",  # recipe.saves.count() is the popularity score
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "recipe"], name="unique_saved_recipe_per_user"),
        ]

    def __str__(self):
        return f"{self.user.get_username()} saved {self.recipe}"
