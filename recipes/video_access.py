"""Who may WATCH a recipe's video (Member 2). Prepared in Week 3 Day 3, wired into the detail view on Day 4.

Not used by any view yet. On Day 4 the detail view passes the result to the template as `can_watch_video`
(see docs/video-rule-change.md).

Proposed rule (confirm with Member 3 before Day 4):
  * a recipe without a video: nobody;
  * an approved recipe: everyone, including visitors and regular users, because browsing approved recipes
    is open to all roles and the premium benefits are uploading video and booking chefs;
  * a pending or rejected recipe: only its author and staff (other people cannot even open the page);
  * the author's premium status is NOT checked: existing videos stay visible after premium expires
    (decision log). Expiry only blocks NEW uploads, which `can_upload_video` handles.
"""
from accounts.permissions import is_owner

from .choices import STATUS_APPROVED


def can_watch_video(user, recipe):
    """True when `recipe` has a video and `user` (may be anonymous) is allowed to play it."""
    if not recipe.video:
        return False
    if recipe.status == STATUS_APPROVED:
        return True
    return bool(is_owner(user, recipe) or user.is_staff)
