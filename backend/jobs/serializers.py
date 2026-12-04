from rest_framework import serializers

from .models import Company, Job, ScrapeRun


class CompanyRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "careers_url"]


class JobSerializer(serializers.ModelSerializer):
    company = CompanyRefSerializer(read_only=True)
    role_category_label = serializers.CharField(source="get_role_category_display", read_only=True)
    seniority_label = serializers.CharField(source="get_seniority_display", read_only=True)

    class Meta:
        model = Job
        fields = ["id", "title", "company", "location_raw", "department", "is_berlin", "is_remote_de",
                  "role_category", "role_category_label", "seniority", "seniority_label", "apply_url",
                  "posted_at", "first_seen_at", "last_seen_at", "is_active", "applied_at", "archived_at"]
        read_only_fields = fields


class CompanySerializer(serializers.ModelSerializer):
    active_jobs = serializers.IntegerField(read_only=True, default=0)
    ats_label = serializers.CharField(source="get_ats_display", read_only=True)

    class Meta:
        model = Company
        fields = ["id", "name", "ats", "ats_label", "ats_slug", "careers_url", "active", "last_scraped_at",
                  "last_error", "active_jobs", "created_at"]
        read_only_fields = ["ats", "ats_slug", "last_scraped_at", "last_error", "created_at"]


class CompanyCreateSerializer(serializers.Serializer):
    careers_url = serializers.CharField(max_length=500)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)


class ScrapeRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScrapeRun
        fields = ["id", "started_at", "finished_at", "status", "companies_total", "companies_done",
                  "jobs_found", "jobs_new", "jobs_closed", "errors"]
