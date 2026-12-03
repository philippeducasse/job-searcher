from .base import Adapter, NormalizedJob, clean, fetch, parse_dt


def _country(entry: dict) -> str:
    return (((entry.get("address") or {}).get("postalAddress") or {}).get("addressCountry")) or ""


class AshbyAdapter(Adapter):
    name = "ashby"
    API = "https://api.ashbyhq.com/posting-api/job-board/{slug}"

    def board_url(self, slug: str) -> str:
        return f"https://jobs.ashbyhq.com/{slug}"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        data = fetch(self.API.format(slug=slug)).json()
        return [self.parse(j) for j in data.get("jobs", []) if j.get("isListed", True)]

    @staticmethod
    def parse(j: dict) -> NormalizedJob:
        locations = [j.get("location")]
        countries = [_country(j)]
        for sec in j.get("secondaryLocations") or []:
            locations.append(sec.get("location"))
            countries.append(_country(sec))
        workplace = (j.get("workplaceType") or "").lower()
        remote = j.get("isRemote")
        if workplace:
            remote = workplace == "remote" or bool(remote)
        return NormalizedJob(
            external_id=str(j["id"]),
            title=clean(j.get("title")),
            apply_url=j.get("jobUrl") or j.get("applyUrl", ""),
            locations=[clean(l) for l in locations if l],
            countries=[c for c in countries if c],
            remote=remote,
            department=clean(j.get("team") or j.get("department")),
            posted_at=parse_dt(j.get("publishedAt")),
        )
