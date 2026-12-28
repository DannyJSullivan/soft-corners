"""A new set waits here until it is checked and published."""

from django.db import models
from django.db.models import Q

from catalog.models import Card, Release
from people.models import Person


class BatchStatus(models.TextChoices):
    PARSED = "parsed"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"
    DISCARDED = "discarded"


class ImportBatch(models.Model):
    # Empty until the batch is published, because only publishing writes to the catalog.
    release = models.ForeignKey(Release, models.PROTECT, null=True, blank=True, db_index=False)
    source_name = models.CharField()
    source_url = models.CharField(null=True, blank=True)
    # The page or PDF text as copied, never edited. "" = only the sheet was given.
    source_text = models.TextField(default="", blank=True)
    sheet = models.TextField()  # the set sheet made from it: what gets checked and published
    sheet_sha256 = models.CharField()
    problems = models.JSONField(default=list, blank=True)  # the ones that aren't about one line
    status = models.CharField(choices=BatchStatus, default=BatchStatus.PARSED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "import_batch"
        verbose_name_plural = "import batches"
        constraints = [
            # The same sheet cannot be loaded twice.
            models.UniqueConstraint(fields=["sheet_sha256"], name="import_batch_key"),
            models.CheckConstraint(condition=Q(status__in=BatchStatus.values), name="import_batch_status_check"),
            models.CheckConstraint(
                condition=~Q(status=BatchStatus.PUBLISHED) | Q(release__isnull=False),
                name="import_batch_published_has_release",
            ),
        ]


class ImportRow(models.Model):
    """One line of the sheet that isn't blank."""

    batch = models.ForeignKey(ImportBatch, models.CASCADE, db_index=False)
    line_no = models.IntegerField()
    raw = models.TextField()  # never edited, so parsing can be redone
    parsed = models.JSONField(null=True, blank=True)  # Line in rules/sheet.py; null = can't be read
    problem = models.TextField(null=True, blank=True)
    card = models.ForeignKey(Card, models.PROTECT, null=True, blank=True)  # filled in when published

    class Meta:
        db_table = "import_row"
        constraints = [models.UniqueConstraint(fields=["batch", "line_no"], name="import_row_key")]


class Decision(models.TextChoices):
    PENDING = "pending"
    AUTO = "auto"
    CONFIRMED = "confirmed"
    CREATED = "created"


class ImportName(models.Model):
    """One row per distinct name and team in the file, not per card."""

    batch = models.ForeignKey(ImportBatch, models.CASCADE, db_index=False)
    printed_name = models.CharField()
    printed_team = models.CharField(default="", blank=True)
    candidates = models.JSONField(default=list, blank=True)  # Candidate in people/rules.py, best first
    person = models.ForeignKey(Person, models.PROTECT, null=True, blank=True)
    decision = models.CharField(choices=Decision, default=Decision.PENDING)

    class Meta:
        db_table = "import_name"
        constraints = [
            models.UniqueConstraint(fields=["batch", "printed_name", "printed_team"], name="import_name_key"),
            models.CheckConstraint(condition=Q(decision__in=Decision.values), name="import_name_decision_check"),
            models.CheckConstraint(
                condition=Q(decision=Decision.PENDING, person__isnull=True)
                | (~Q(decision=Decision.PENDING) & Q(person__isnull=False)),
                name="import_name_decided_has_person",
            ),
        ]
