from django.conf import settings
from django.db import models

# Create your models here.

class ChefProfile(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    bio = models.TextField()
    specialties = models.CharField(max_length=200, help_text="For example: Newari, grills, baking")
    experience_years = models.PositiveSmallIntegerField(default=0)
    service_area = models.CharField(max_length=150, help_text="Where you can travel to cook")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} ({self.get_status_display()})"

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED