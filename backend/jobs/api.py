"""REST API for the React frontend.

Filtering is done by hand (not django-filter) so that /api/facets/ can reuse it
and compute each facet's counts with every *other* filter applied.
"""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import urlparse

from django.db import IntegrityError
from django.db.models import Count, Q, QuerySet
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .ats import ADAPTERS
from .ats.detect import DetectionError, detect
from .models import Company, Job, RoleCategory, ScrapeRun, Seniority
from .scraper import fetch_company, start_background_scrape, sync_company_jobs
from .serializers import (CompanyCreateSerializer, CompanySerializer, JobSerializer,
                          ScrapeRunSerializer)

ORDERINGS = {
    "applied": ("-applied_at", "-first_seen_at"),
    "archived": ("-archived_at", "-first_seen_at"),
    "newest": ("-first_seen_at", "-id"),
    "oldest": ("first_seen_at", "id"),
    "posted": ("-posted_at", "-first_seen_at"),
    "title": ("title",),
    "company": ("company__name", "title"),
}
FACETS = ("role_category", "seniority", "location", "company", "applied", "archived")
YES = ("yes", "true", "1")


def _multi(params, key: str) -> list[str]:
    """Values from ?key=a&key=b and/or ?key=a,b."""
    out = []
    for v in params.getlist(key):
        out += [x.strip() for x in v.split(",") if x.strip()]
    return out


def _with(params, **overrides):
    """Copy of the query params with some values replaced ("" removes the key)."""
    q = params.copy()
    for k, v in overrides.items():
        q.pop(k, None)
        if v:
            q[k] = v
    return q


def filter_jobs(params, skip: str | None = None) -> QuerySet:
    qs = Job.objects.filter(company__active=True)

    # Your applications and archived jobs stay visible after the posting closes, unless asked otherwise.
    own_list = params.get("applied", "").lower() in YES or params.get("archived", "").lower() in YES
    default_active = "all" if own_list else "true"
    active = params.get("active", default_active).lower()
    if active in ("true", "1", "yes"):
        qs = qs.filter(is_active=True)
    elif active in ("false", "0", "no"):
        qs = qs.filter(is_active=False)

    for word in params.get("q", "").split():
        qs = qs.filter(Q(title__icontains=word) | Q(company__name__icontains=word)
                       | Q(department__icontains=word))

    if skip != "role_category" and (cats := _multi(params, "role_category")):
        qs = qs.filter(role_category__in=cats)
    if skip != "seniority" and (levels := _multi(params, "seniority")):
        # "none" selects jobs without a detected seniority.
        qs = qs.filter(Q(seniority__in=levels) | (Q(seniority="") if "none" in levels else Q()))
    if skip != "company" and (companies := _multi(params, "company")):
        try:
            qs = qs.filter(company_id__in=[int(c) for c in companies])
        except ValueError:
            raise ValidationError({"company": "Expected company ids."})
    if skip != "location":
        location = params.get("location", "").lower()
        if location == "berlin":
            qs = qs.filter(is_berlin=True)
        elif location == "remote":
            qs = qs.filter(is_remote_de=True)

    if skip != "applied":
        applied = params.get("applied", "").lower()
        if applied in YES:
            qs = qs.filter(applied_at__isnull=False)
        elif applied in ("no", "false", "0"):
            qs = qs.filter(applied_at__isnull=True)

    if skip != "archived":
        # Archived jobs are hidden by default; ?archived=yes lists only them, ?archived=all shows everything.
        # The Applied view shows your applications whether or not you archived them.
        default_archived = "all" if params.get("applied", "").lower() in YES else "no"
        archived = params.get("archived", default_archived).lower()
        if archived in YES:
            qs = qs.filter(archived_at__isnull=False)
        elif archived in ("no", "false", "0"):
            qs = qs.filter(archived_at__isnull=True)

    if since := params.get("since_days"):
        try:
            qs = qs.filter(first_seen_at__gte=timezone.now() - timedelta(days=float(since)))
        except ValueError:
            raise ValidationError({"since_days": "Expected a number."})
    return qs


class JobViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = JobSerializer

    def get_queryset(self):
        if self.action in ("retrieve", "applied", "archived"):
            return Job.objects.select_related("company")
        ordering = ORDERINGS.get(self.request.query_params.get("ordering", "newest"), ORDERINGS["newest"])
        return filter_jobs(self.request.query_params).select_related("company").order_by(*ordering)

    def _toggle_timestamp(self, request, field: str):
        """POST sets the timestamp (keeps the first one); DELETE clears it."""
        job = self.get_object()
        value = (getattr(job, field) or timezone.now()) if request.method == "POST" else None
        if value != getattr(job, field):
            setattr(job, field, value)
            job.save(update_fields=[field])
        return Response(self.get_serializer(job).data)

    @action(detail=True, methods=["post", "delete"])
    def applied(self, request, pk=None):
        return self._toggle_timestamp(request, "applied_at")

    @action(detail=True, methods=["post", "delete"])
    def archived(self, request, pk=None):
        return self._toggle_timestamp(request, "archived_at")


@api_view(["GET"])
def facets(request):
    p = request.query_params
    cat_labels = dict(RoleCategory.choices)
    sen_labels = dict(Seniority.choices)

    def counts(field, skip):
        return {r[field]: r["n"] for r in filter_jobs(p, skip).values(field).annotate(n=Count("id"))}

    cats = counts("role_category", "role_category")
    levels = counts("seniority", "seniority")
    loc_qs = filter_jobs(p, "location")
    company_rows = (filter_jobs(p, "company").values("company_id", "company__name")
                    .annotate(n=Count("id")).order_by("company__name"))
    return Response({
        "total": filter_jobs(p).count(),
        "role_category": [{"value": v, "label": l, "count": cats.get(v, 0)} for v, l in RoleCategory.choices],
        "seniority": [{"value": v, "label": l, "count": levels.get(v, 0)} for v, l in Seniority.choices]
        + [{"value": "none", "label": "Not specified", "count": levels.get("", 0)}],
        "location": [
            {"value": "", "label": "Berlin or remote", "count": loc_qs.count()},
            {"value": "berlin", "label": "Berlin", "count": loc_qs.filter(is_berlin=True).count()},
            {"value": "remote", "label": "Remote (Germany)", "count": loc_qs.filter(is_remote_de=True).count()},
        ],
        # Each count matches what selecting that option shows (the Applied view includes closed postings).
        "applied": [
            {"value": v, "label": label, "count": filter_jobs(_with(p, applied=v)).count()}
            for v, label in (("", "All"), ("no", "Not applied"), ("yes", "Applied"))
        ],
        "archived": [
            {"value": v, "label": label, "count": filter_jobs(_with(p, archived=v)).count()}
            for v, label in (("no", "Hide"), ("all", "Show"), ("yes", "Only archived"))
        ],
        "company": [{"value": r["company_id"], "label": r["company__name"], "count": r["n"]} for r in company_rows],
        "labels": {"role_category": cat_labels, "seniority": sen_labels},
    })


def _default_name(ats: str, slug: str, url: str) -> str:
    if slug:
        return slug.replace("-", " ").replace("_", " ").title()
    host = urlparse(url if "://" in url else f"https://{url}").hostname or url
    parts = [p for p in host.split(".") if p not in ("www", "careers", "jobs", "karriere")]
    return (parts[0] if parts else host).title()


class CompanyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = CompanySerializer
    pagination_class = None

    def get_queryset(self):
        return Company.objects.annotate(active_jobs=Count("jobs", filter=Q(jobs__is_active=True)))

    def create(self, request):
        data = CompanyCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        url = data.validated_data["careers_url"].strip()
        try:
            found = detect(url)
        except DetectionError as exc:
            raise ValidationError({"careers_url": str(exc)})
        if found.slug and (existing := Company.objects.filter(ats=found.ats, ats_slug__iexact=found.slug).first()):
            raise ValidationError({"careers_url": f"Already tracked as {existing.name} ({found.ats}/{found.slug})."})
        careers_url = ADAPTERS[found.ats].board_url(found.slug) or url
        try:
            company = Company.objects.create(
                name=data.validated_data.get("name") or _default_name(found.ats, found.slug, url),
                ats=found.ats, ats_slug=found.slug, careers_url=careers_url,
            )
        except IntegrityError:
            raise ValidationError({"careers_url": "This board is already tracked."})
        # Scrape the new board right away so the user sees whether it works.
        try:
            sync_company_jobs(company, fetch_company(company))
        except Exception as exc:  # noqa: BLE001 - keep the company, report the error
            company.last_error = f"{type(exc).__name__}: {exc}"[:1000]
            company.last_scraped_at = timezone.now()
            company.save(update_fields=["last_error", "last_scraped_at"])
        return Response(self.get_serializer(self.get_queryset().get(pk=company.pk)).data,
                        status=status.HTTP_201_CREATED)


@api_view(["POST"])
def scrape(request):
    run, started = start_background_scrape()
    return Response(ScrapeRunSerializer(run).data,
                    status=status.HTTP_202_ACCEPTED if started else status.HTTP_409_CONFLICT)


@api_view(["GET"])
def scrape_latest(request):
    run = ScrapeRun.objects.first()
    if run is None:
        return Response(status=status.HTTP_204_NO_CONTENT)
    return Response(ScrapeRunSerializer(run).data)

