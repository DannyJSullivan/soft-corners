"""The import pages: paste, label, check, review and publish. Each one calls a service or a query."""

from collections.abc import Mapping
from contextlib import contextmanager

from django import forms
from django.contrib import admin, messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views.decorators.http import require_POST

from catalog.models import SetKind
from catalog.queries import maker_names
from importing import queries, services
from importing.models import ImportBatch
from importing.services import Answer, ImportRefused, OldName
from people.queries import categories

# Each part of the review: what is decided there, and whether it already has an answer.
REVIEWS = {
    "teams": ("team", False),
    "names": ("name", False),
    "linked-teams": ("team", True),
    "linked-names": ("name", True),
}
# The boxes to type in beside a choice. Each is named after its choice's field, as in "team-7-typed".
BOXES = ("typed", "renamed", "old", "first", "last")


class PasteForm(forms.Form):
    category = forms.ChoiceField(label="Sport", choices=categories)
    source_name = forms.CharField(label="Where it is from", help_text="Such as the site’s name.")
    source_url = forms.URLField(label="Page address", required=False)
    text = forms.CharField(
        label="The page",
        required=False,
        strip=False,
        widget=forms.Textarea(attrs={"rows": 14}),
        help_text="Paste the page’s HTML, or select everything on the page and paste the text.",
    )
    file = forms.FileField(label="Or a saved page", required=False, help_text="An HTML or text file.")

    def clean(self):
        cleaned = super().clean()
        text, file = cleaned.get("text"), cleaned.get("file")
        if self.errors:
            return cleaned
        if bool(text) == bool(file):
            raise forms.ValidationError(f"Paste the page or choose a file{', not both' if text else ''}.")
        if file:
            try:
                cleaned["text"] = file.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                raise forms.ValidationError("The file is not UTF-8 text.") from None
        return cleaned


class PublishForm(forms.Form):
    maker = forms.CharField(
        help_text="The company, such as Topps.", widget=forms.TextInput(attrs={"list": "makers"})
    )
    brand = forms.CharField(help_text="The product line, such as Bowman or Topps Chrome.")
    released_on = forms.DateField(
        label="Release date",
        required=False,
        help_text="Leave it empty if you don’t know.",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


@admin.register(ImportBatch)
class ImportAdmin(admin.ModelAdmin):
    actions = None
    list_display = ("name", "source_name", "status", "to_decide", "created_at")
    list_filter = ("status",)
    ordering = ("-pk",)

    def get_queryset(self, request):
        return queries.import_list()

    def has_delete_permission(self, request, obj=None):
        return False  # an import is discarded instead, so the answers in it are kept

    @admin.display(description="Release")
    def name(self, batch):
        return queries.import_name(batch)

    @admin.display(description="Decisions left", ordering="to_decide")
    def to_decide(self, batch):
        return batch.to_decide

    def get_urls(self):
        pages = {
            "label": self.label_page,
            "check": self.check_page,
            "sheet": self.sheet_page,
            "match": self.match,
            "review/<str:part>": self.review_page,
            "publish": self.publish_page,
            "discard": self.discard,
        }
        own = [
            path(
                f"<int:batch_id>/{address}/",
                self.admin_site.admin_view(view),
                name=f"importing_{address.partition('/')[0]}",
            )
            for address, view in pages.items()
        ]
        return own + super().get_urls()

    # --- the pages ---------------------------------------------------------------------

    def change_view(self, request, object_id, form_url="", extra_context=None):
        """Opens an import at the step it waits on."""
        if not object_id.isdecimal():
            raise Http404
        batch = self._batch(object_id)
        step = queries.next_step(batch)
        if step == "review":
            return redirect("admin:importing_review", batch.pk, "teams" if batch.teams_left else "names")
        return redirect(f"admin:importing_{step}", batch.pk)

    def add_view(self, request, form_url="", extra_context=None):
        form = PasteForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            page = form.cleaned_data
            with self._explain(request):
                batch = services.save_page(
                    page["text"], page["source_name"], int(page["category"]), page["source_url"]
                )
                return redirect("admin:importing_label", batch.pk)
        return self._page(request, "paste", title="Import a release", form=form)

    def label_page(self, request, batch_id):
        batch = self._batch(batch_id)
        if request.method == "POST":
            with self._explain(request):
                services.label_page(batch_id, request.POST.get("answer", ""))
                return redirect("admin:importing_check", batch_id)
        return self._page(
            request,
            "label",
            batch,
            prompt=queries.label_prompt(batch_id),
            answer=request.POST.get("answer", ""),
        )

    def check_page(self, request, batch_id):
        batch = self._batch(batch_id)
        summary, notes = queries.batch_summary(batch_id), queries.page_notes(batch_id)
        kinds = dict(SetKind.choices)
        sets = [(s, kinds.get(s.kind, s.kind), notes.get(s.name, [])) for s in summary.sets]
        return self._page(request, "check", batch, summary=summary, sets=sets)

    def sheet_page(self, request, batch_id):
        batch = self._batch(batch_id)
        if request.method == "POST":
            with self._explain(request):
                services.replace_sheet(batch_id, request.POST.get("sheet", ""))
                self.message_user(request, "The sheet is saved and checked again.", messages.SUCCESS)
                return redirect("admin:importing_check", batch_id)
        return self._page(
            request,
            "sheet",
            batch,
            sheet=request.POST.get("sheet") or queries.sheet_text(batch_id),
            summary=queries.batch_summary(batch_id),
        )

    @method_decorator(require_POST)
    def match(self, request, batch_id):
        with self._explain(request):
            services.match_names(batch_id)
            return self._continue(batch_id)
        return redirect("admin:importing_check", batch_id)

    def review_page(self, request, batch_id, part):
        if part not in REVIEWS:
            raise Http404
        kind, decided = REVIEWS[part]
        if request.method == "POST":
            answers = _answers(request.POST, kind)
            with self._explain(request):
                saved = services.save_answers(
                    batch_id, names=answers if kind == "name" else {}, teams=answers if kind == "team" else {}
                )
                level = messages.SUCCESS if saved else messages.WARNING
                self.message_user(request, f"{saved or 'No'} answer{'' if saved == 1 else 's'} saved.", level)
                if decided:
                    return redirect("admin:importing_review", batch_id, part)
                return self._continue(batch_id)

        batch = self._batch(batch_id)
        if kind == "team":
            rows, choices = queries.review_teams(batch_id, decided), queries.team_choices(batch_id)
        else:
            rows, choices = (queries.decided_names if decided else queries.pending_names)(batch_id), []
        suggested = {f"name-{row.id}": str(row.suggested_id) for row in rows if kind == "name" and row.suggested_id}
        # What was picked stays on the page when an answer is refused.
        picked = request.POST or suggested
        fields = [(row, f"{kind}-{row.id}") for row in rows]
        rows = [
            (row, field, picked.get(field, ""), {box: picked.get(f"{field}-{box}", "") for box in BOXES})
            for row, field in fields
        ]
        return self._page(
            request,
            "review",
            batch,
            part=part,
            kind=kind,
            decided=decided,
            rows=rows,
            suggestions=len(suggested),
            team_choices=choices,
        )

    def publish_page(self, request, batch_id):
        form = PublishForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            with self._explain(request):
                release = services.publish_import(batch_id, **form.cleaned_data)
                self.message_user(request, f"{release.name} is in the catalog.", messages.SUCCESS)
                return self._continue(batch_id)
        batch = self._batch(batch_id)
        return self._page(
            request,
            "publish",
            batch,
            form=form,
            makers=maker_names(),
            blockers=[] if batch.is_finished else queries.publish_blockers(batch_id),
        )

    @method_decorator(require_POST)
    def discard(self, request, batch_id):
        with self._explain(request):
            services.discard_import(batch_id)
            self.message_user(request, f"Import {batch_id} is discarded.", messages.SUCCESS)
        return redirect("admin:importing_importbatch_changelist")

    # --- shared by the pages -----------------------------------------------------------

    def _batch(self, batch_id) -> ImportBatch:
        return get_object_or_404(queries.import_list(), pk=batch_id)

    def _continue(self, batch_id):
        return redirect("admin:importing_importbatch_change", batch_id)

    @contextmanager
    def _explain(self, request):
        """When a service refuses, the page says why instead of moving on."""
        try:
            yield
        except ImportRefused as error:
            message = str(error)
            if error.batch_id:
                # In a new tab, because what was typed is still on this page.
                other = reverse("admin:importing_importbatch_change", args=[error.batch_id])
                link = '{} <a href="{}" target="_blank">Open import {}</a>'
                message = format_html(link, message, other, error.batch_id)
            self.message_user(request, message, messages.ERROR)

    def _page(self, request, step, batch=None, **context):
        request.current_app = self.admin_site.name
        context = {
            **self.admin_site.each_context(request),
            "title": queries.import_name(batch) if batch else None,
            "opts": self.opts,
            "batch": batch,
            "step": step,
            "waits_on": queries.next_step(batch) if batch else "paste",
            **context,
        }
        return TemplateResponse(request, f"importing/{step}.html", context)


def _answers(post: Mapping[str, str], kind: str) -> dict[int, Answer]:
    """What was picked for each name or team. One that was left alone isn't in it."""
    answers = {}
    for field in post:
        name, _, rest = field.partition("-")
        row_id, _, box = rest.partition("-")
        if name != kind or not row_id.isdecimal() or box not in ("", *BOXES):
            continue
        typed, renamed, club, *years = (post.get(f"{kind}-{row_id}-{box}", "").strip() for box in BOXES)
        # Typing something without picking it counts too.
        picked = post.get(f"{kind}-{row_id}", "typed" if typed else "renamed" if renamed else "old")
        if picked == "new":
            answers[int(row_id)] = Answer(new=True)
        elif picked == "typed" and typed:
            answers[int(row_id)] = Answer(typed=typed)
        elif picked == "renamed" and renamed and kind == "team":
            answers[int(row_id)] = Answer(renamed=renamed)
        elif picked == "old" and (club or any(years)) and kind == "team":
            first, last = (int(year) if year.isdecimal() else None for year in years)
            answers[int(row_id)] = Answer(old=OldName(club, first, last))
        elif picked.isdecimal():
            answers[int(row_id)] = Answer(id=int(picked))
    return answers
