from .base import Adapter, NormalizedJob, clean, fetch, parse_dt


class SmartRecruitersAdapter(Adapter):
    name = "smartrecruiters"
    API = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    PAGE = 100
    MAX_PAGES = 50

    def board_url(self, slug: str) -> str:
        return f"https://jobs.smartrecruiters.com/{slug}"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        jobs: list[NormalizedJob] = []
        offset = 0
        for _ in range(self.MAX_PAGES):
            data = fetch(self.API.format(slug=slug), params={"limit": self.PAGE, "offset": offset}).json()
            content = data.get("content") or []
            jobs += [self.parse(j, slug) for j in content]
            offset += len(content)
            if not content or offset >= data.get("totalFound", 0):
                break
        return jobs

    @staticmethod
    def parse(j: dict, slug: str) -> NormalizedJob:
        loc = j.get("location") or {}
        locations = [loc.get("fullLocation"), loc.get("city")]
        if loc.get("remote"):
            locations.append("Remote")
        dept = (j.get("department") or {}).get("label") or (j.get("function") or {}).get("label")
        return NormalizedJob(
            external_id=str(j["id"]),
            title=clean(j.get("name")),
            apply_url=f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
            locations=[clean(l).replace(", ,", ",") for l in locations if l],
            countries=[loc["country"].upper()] if loc.get("country") else [],
            remote=loc.get("remote"),
            department=clean(dept),
            posted_at=parse_dt(j.get("releasedDate")),
        )

