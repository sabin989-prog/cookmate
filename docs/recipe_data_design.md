# Recipe Data Design (Member 2, Week 1 Day 1)

Paste this into `docs/decisions.md` after the team agrees. Field names below are the
contract: Member 3 builds templates on them and Member 1 calls them from helpers.

## Recipe (`recipes/models.py`)

| Field | Type | Notes |
|---|---|---|
| title | CharField(200) | required |
| slug | SlugField(220, unique) | auto-generated, `editable=False`, used in URLs |
| description | TextField | required |
| image | ImageField(upload_to="recipes/") | optional; JPG, PNG, WebP; max 2 MB; placeholder if empty |
| video | FileField(upload_to="recipes/videos/") | optional; MP4/WebM; max 50 MB; upload rule comes in Week 2 |
| cooking_time | PositiveIntegerField | minutes; must be greater than 0 |
| location | CharField(30, choices) | see `recipes/choices.py` |
| season | CharField(20, choices) | see `recipes/choices.py` |
| author | ForeignKey(User, related_name="recipes", on_delete=PROTECT) | set in the view from `request.user`; users are deactivated, never deleted |
| status | CharField(10, choices, default="pending") | pending, approved, rejected; set in the view, never from form data |
| rejection_reason | TextField(blank=True) | shown to the author when rejected |
| view_count | PositiveIntegerField(default=0) | +1 on each detail view; popularity tiebreaker |
| created_at | DateTimeField(auto_now_add=True) | |
| updated_at | DateTimeField(auto_now=True) | |

Meta: `ordering = ["-created_at"]`. `__str__` returns the title.
Rule: editing an approved recipe resets status to pending.

## RecipeIngredient

| Field | Type | Notes |
|---|---|---|
| recipe | ForeignKey(Recipe, related_name="ingredients", on_delete=CASCADE) | |
| name | CharField(120) | one row per ingredient |
| quantity | CharField(60) | free text, e.g. "2 cups", "1 tsp" |

## RecipeStep

| Field | Type | Notes |
|---|---|---|
| recipe | ForeignKey(Recipe, related_name="steps", on_delete=CASCADE) | |
| step_number | PositiveIntegerField | order of the step |
| instruction | TextField | |

Meta: `ordering = ["step_number"]`, `unique_together = ("recipe", "step_number")`.

## Slug rule

1. On first save only, build the slug with `slugify(title)`; if the result is empty, use `"recipe"`.
2. If that slug exists, append `-2`, `-3`, and so on until it is free.
3. Never change the slug when the title is edited, so existing links stay valid.
4. `unique=True` on the field is the database safety net.

## Choices

Status: pending, approved, rejected. Location and season lists are proposals in
`recipes/choices.py` and must be confirmed with the team on Day 1.

## Done when

- [ ] This field list matches `docs/decisions.md`
- [ ] Location and season values agreed with Member 3 (they build the filter dropdowns)
- [ ] `feature/recipes` branch created
