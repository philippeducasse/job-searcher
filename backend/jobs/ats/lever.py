from .base import Adapter, BoardNotFound, NormalizedJob, clean, fetch, parse_dt


class LeverAdapter(Adapter):
    name = "lever"
    # Lever hosts EU customers on a separate API host.
    HOSTS = ("https://api.lever.co", "https://api.eu.lever.co")

    def board_url(self, slug: str) -> str:
        return f"https://jobs.lever.co/{slug}"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        last: Exception | None = None
        for host in self.HOSTS:
            try:
                data = fetch(f"{host}/v0/postings/{slug}?mode=json").json()
            except BoardNotFound as exc:
                last = exc
                continue
            return [self.parse(j) for j in data]
        raise last or BoardNotFound(slug)

    @staticmethod
    def parse(j: dict) -> NormalizedJob:
        cats = j.get("categories") or {}
        locations = cats.get("allLocations") or [cats.get("location")]
        workplace = (j.get("workplaceType") or "").lower()
        return NormalizedJob(
            external_id=str(j["id"]),
            title=clean(j.get("text")),
            apply_url=j.get("hostedUrl") or j.get("applyUrl", ""),
            locations=[clean(l) for l in locations if l],
            countries=[j["country"]] if j.get("country") else [],
            remote=(workplace == "remote") if workplace and workplace != "unspecified" else None,
            department=clean(cats.get("team") or cats.get("department")),
            posted_at=parse_dt(j.get("createdAt")),
        )
