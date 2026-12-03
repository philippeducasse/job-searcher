from .base import Adapter, NormalizedJob, clean, fetch, parse_dt


class WorkableAdapter(Adapter):
    name = "workable"
    API = "https://apply.workable.com/api/v3/accounts/{slug}/jobs"
    MAX_PAGES = 30

    def board_url(self, slug: str) -> str:
        return f"https://apply.workable.com/{slug}/"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        jobs: list[NormalizedJob] = []
        body: dict = {"query": ""}
        for _ in range(self.MAX_PAGES):
            data = fetch(self.API.format(slug=slug), method="POST", json=body).json()
            jobs += [self.parse(j, slug) for j in data.get("results", [])]
            token = data.get("nextPage")
            if not token:
                break
            body = {"query": "", "token": token}
        return jobs

    @staticmethod
    def parse(j: dict, slug: str) -> NormalizedJob:
        locs = j.get("locations") or ([j["location"]] if j.get("location") else [])
        locations, countries = [], []
        for loc in locs:
            locations.append(", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x))
            countries.append(loc.get("countryCode") or loc.get("country"))
        if j.get("remote"):
            locations.append("Remote")
        dept = j.get("department") or []
        if isinstance(dept, str):
            dept = [dept]
        return NormalizedJob(
            external_id=str(j.get("shortcode") or j["id"]),
            title=clean(j.get("title")),
            apply_url=f"https://apply.workable.com/{slug}/j/{j.get('shortcode')}/",
            locations=[clean(l) for l in locations if l],
            countries=[c for c in countries if c],
            remote=j.get("remote"),
            department=clean(dept[0]) if dept else "",
            posted_at=parse_dt(j.get("published")),
        )
