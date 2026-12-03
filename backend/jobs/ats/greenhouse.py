from .base import Adapter, NormalizedJob, clean, fetch, parse_dt


class GreenhouseAdapter(Adapter):
    name = "greenhouse"
    API = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"

    def board_url(self, slug: str) -> str:
        return f"https://job-boards.greenhouse.io/{slug}"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        data = fetch(self.API.format(slug=slug)).json()
        return [self.parse(j) for j in data.get("jobs", [])]

    @staticmethod
    def parse(j: dict) -> NormalizedJob:
        locations = [clean((j.get("location") or {}).get("name"))]
        for office in j.get("offices") or []:
            locations.append(clean(office.get("location") or office.get("name")))
        departments = [d.get("name", "") for d in j.get("departments") or []]
        return NormalizedJob(
            external_id=str(j["id"]),
            title=clean(j.get("title")),
            apply_url=j.get("absolute_url", ""),
            locations=[l for l in locations if l],
            department=clean(departments[0]) if departments else "",
            posted_at=parse_dt(j.get("first_published") or j.get("updated_at")),
        )
