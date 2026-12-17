"""Choices for the recipes app. Member 2 owns this file.

left value are stored in the database and used in URLs/filters.
right value are shown to users.
"""

# --- Status (moderation) ---
STATUS_PENDING = "pending"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"

STATUS_CHOICES = [
    (STATUS_PENDING, "Pending"),
    (STATUS_APPROVED, "Approved"),
    (STATUS_REJECTED, "Rejected"),
]

# --- Location (PROPOSAL: confirm the final list with the team on Day 1) ---
LOCATION_CHOICES = [
    ("kathmandu_valley", "Kathmandu Valley"),
    ("hills", "Hills"),
    ("mountains", "Mountains"),
    ("terai", "Terai"),
    ("international", "International"),
]

# --- Season (PROPOSAL: confirm the final list with the team on Day 1) ---
SEASON_CHOICES = [
    ("spring", "Spring"),
    ("summer", "Summer"),
    ("monsoon", "Monsoon"),
    ("autumn", "Autumn"),
    ("winter", "Winter"),
    ("all_year", "All year"),
]
