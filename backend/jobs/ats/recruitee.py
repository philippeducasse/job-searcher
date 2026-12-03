from .base import Adapter, NormalizedJob, clean, fetch, parse_dt


class RecruiteeAdapter(Adapter):
    name = "recruitee"
    API = "https://{slug}.recruitee.com/api/offers/"

    def board_url(self, slug: str) -> str:
        return f"https://{slug}.recruitee.com"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        data = fetch(self.API.format(slug=slug)).json()
        return [self.parse(o, slug) for o in data.get("offers", [])]

    @staticmethod
    def parse(o: dict, slug: str) -> NormalizedJob:
        locations = [o.get("location")]
        countries = [o.get("country_code")]
        for loc in o.get("locations") or []:
            locations.append(", ".join(x for x in (loc.get("city"), loc.get("country")) if x))
            countries.append(loc.get("country_code"))
        return NormalizedJob(
            external_id=str(o.get("id") or o.get("guid") or o["slug"]),
            title=clean(o.get("title")),
            apply_url=o.get("careers_url") or o.get("careers_apply_url")
            or f"https://{slug}.recruitee.com/o/{o.get('slug')}",
            locations=[clean(l) for l in locations if l],
            countries=sorted({c for c in countries if c}),
            remote=o.get("remote"),
            department=clean(o.get("department")),
            posted_at=parse_dt(o.get("published_at") or o.get("created_at")),
        )
