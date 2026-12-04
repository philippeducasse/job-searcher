from django.db import models


class ATS(models.TextChoices):
    GREENHOUSE = "greenhouse", "Greenhouse"
    LEVER = "lever", "Lever"
    ASHBY = "ashby", "Ashby"
    PERSONIO = "personio", "Personio"
    SMARTRECRUITERS = "smartrecruiters", "SmartRecruiters"
    RECRUITEE = "recruitee", "Recruitee"
    WORKABLE = "workable", "Workable"
    JSONLD = "jsonld", "Careers page (JSON-LD)"


class RoleCategory(models.TextChoices):
    BACKEND = "backend", "Backend"
    FRONTEND = "frontend", "Frontend"
    FULLSTACK = "fullstack", "Full-stack"
    MOBILE = "mobile", "Mobile"
    DEVOPS = "devops", "DevOps / SRE / Platform"
    DATA = "data", "Data / ML engineering"
    QA = "qa", "QA / Test automation"
    SECURITY = "security", "Security engineering"
    MANAGEMENT = "management", "Engineering management"
    SOLUTIONS = "solutions", "Solutions / DevRel engineering"
    SOFTWARE = "software", "Software engineering (general)"
    # TODO: add AI! / FDE


class Seniority(models.TextChoices):
    INTERN = "intern", "Intern / Working student"
    JUNIOR = "junior", "Junior"
    MID = "mid", "Mid"
    SENIOR = "senior", "Senior"
    STAFF = "staff", "Staff / Principal"
    LEAD = "lead", "Lead / Manager"


class Company(models.Model):
    name = models.CharField(max_length=200)
    ats = models.CharField(max_length=32, choices=ATS.choices)
    ats_slug = models.CharField(
        max_length=200,
        blank=True,
        help_text="Board identifier on the ATS (unused for JSON-LD companies).",
    )
    careers_url = models.URLField(max_length=500, blank=True)
    active = models.BooleanField(default=True)
    last_scraped_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["ats", "ats_slug"],
                name="unique_ats_board",
                condition=~models.Q(ats_slug=""),
            ),
        ]

    def __str__(self):
        return self.name


class Job(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="jobs")
    external_id = models.CharField(max_length=300)
    title = models.CharField(max_length=500)
    location_raw = models.CharField(max_length=500, blank=True)
    department = models.CharField(max_length=300, blank=True)
    is_berlin = models.BooleanField(default=False)
    is_remote_de = models.BooleanField(default=False)
    role_category = models.CharField(max_length=32, choices=RoleCategory.choices)
    seniority = models.CharField(max_length=16, choices=Seniority.choices, blank=True)
    apply_url = models.URLField(max_length=1000)
    posted_at = models.DateTimeField(null=True, blank=True)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    # Set when the user clicks "Apply" in the UI (or marks it by hand). Never touched by the scraper.
    applied_at = models.DateTimeField(null=True, blank=True)
    # Set when the user archives the job ("looked at it, not a fit"). Hidden from the list by default.
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-first_seen_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "external_id"], name="unique_company_job"
            ),
        ]
        indexes = [models.Index(fields=["is_active", "-first_seen_at"])]

    def __str__(self):
        return f"{self.title} @ {self.company}"


class ScrapeRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running"
        DONE = "done"
        FAILED = "failed"

    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.RUNNING
    )
    companies_total = models.PositiveIntegerField(default=0)
    companies_done = models.PositiveIntegerField(default=0)
    jobs_found = models.PositiveIntegerField(default=0)
    jobs_new = models.PositiveIntegerField(default=0)
    jobs_closed = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]
