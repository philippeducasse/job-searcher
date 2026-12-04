from django.contrib import admin
from django.db.models import Count, Q

from .models import Company, Job, ScrapeRun


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "ats", "ats_slug", "active", "active_jobs", "last_scraped_at", "short_error")
    list_editable = ("active",)
    list_filter = ("ats", "active")
    search_fields = ("name", "ats_slug", "careers_url")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_active_jobs=Count("jobs", filter=Q(jobs__is_active=True)))

    @admin.display(ordering="_active_jobs", description="Active jobs")
    def active_jobs(self, obj):
        return obj._active_jobs

    @admin.display(description="Last error")
    def short_error(self, obj):
        return (obj.last_error or "")[:80]


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "role_category", "seniority", "is_berlin", "is_remote_de",
                    "is_active", "applied_at", "archived_at", "first_seen_at")
    list_filter = ("is_active", "role_category", "seniority", "is_berlin", "is_remote_de", "company__ats")
    search_fields = ("title", "company__name", "location_raw")
    list_select_related = ("company",)
    date_hierarchy = "first_seen_at"


@admin.register(ScrapeRun)
class ScrapeRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "finished_at", "status", "companies_done", "companies_total",
                    "jobs_found", "jobs_new", "jobs_closed")
    readonly_fields = [f.name for f in ScrapeRun._meta.fields]
