"""A new set waits here until it is checked and published."""

from django.db import models
from django.db.models import Q

from catalog.models import Card, Release
from people.models import Category, Person, Team


class BatchStatus(models.TextChoices):
    PASTED = "pasted"  # only the page, with no sheet yet
    PARSED = "parsed"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"
    DISCARDED = "discarded"


class ImportBatch(models.Model):
    category = models.ForeignKey(Category, models.PROTECT, db_index=False)
    # Empty until the batch is published, because only publishing writes to the catalog.
    release = models.ForeignKey(Release, models.PROTECT, null=True, blank=True, db_index=False)
    source_name = models.CharField()
    source_url = models.CharField(null=True, blank=True)
    # The page or PDF text as copied, never edited. "" = only the sheet was given.
    source_text = models.TextField(default="", blank=True)
    label_answer = models.TextField(default="", blank=True)  # what the AI said each section is, as pasted
    # The set sheet made from both: what gets checked and published. "" = the page isn't labeled yet.
    sheet = models.TextField(default="", blank=True)
    sheet_sha256 = models.CharField(null=True, blank=True)
    problems = models.JSONField(default=list, blank=True)  # the ones that aren't about one line
    status = models.CharField(choices=BatchStatus, default=BatchStatus.PARSED)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_finished(self) -> bool:
        """Whether nothing about it can change any more."""
        return self.status in (BatchStatus.PUBLISHED, BatchStatus.DISCARDED)

    class Meta:
        db_table = "import_batch"
        verbose_name = "import"
        constraints = [
            # The same sheet cannot be loaded twice, unless the first one was discarded.
            models.UniqueConstraint(
                fields=["sheet_sha256"], condition=~Q(status=BatchStatus.DISCARDED), name="import_batch_key"
            ),
            models.CheckConstraint(condition=Q(status__in=BatchStatus.values), name="import_batch_status_check"),
            models.CheckConstraint(
                condition=~Q(status=BatchStatus.PUBLISHED) | Q(release__isnull=False),
                name="import_batch_published_has_release",
            ),
            models.CheckConstraint(
                condition=Q(status__in=(BatchStatus.PASTED, BatchStatus.DISCARDED)) | Q(sheet_sha256__isnull=False),
                name="import_batch_checked_has_sheet",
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


class ImportTeam(models.Model):
    """One row per distinct team in the file. It is decided before the names, because it is their evidence."""

    batch = models.ForeignKey(ImportBatch, models.CASCADE, db_index=False)
    printed_team = models.CharField()
    candidates = models.JSONField(default=list, blank=True)  # team ids, best first
    team = models.ForeignKey(Team, models.PROTECT, null=True, blank=True)
    decision = models.CharField(choices=Decision, default=Decision.PENDING)

    class Meta:
        db_table = "import_team"
        constraints = [
            models.UniqueConstraint(fields=["batch", "printed_team"], name="import_team_key"),
            models.CheckConstraint(condition=Q(decision__in=Decision.values), name="import_team_decision_check"),
            models.CheckConstraint(
                condition=Q(decision=Decision.PENDING, team__isnull=True)
                | (~Q(decision=Decision.PENDING) & Q(team__isnull=False)),
                name="import_team_decided_has_team",
            ),
        ]
