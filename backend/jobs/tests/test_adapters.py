"""Adapter tests: parse the real sample responses in tests/samples/ with HTTP mocked."""
import json
from pathlib import Path
from unittest import mock

import httpx
from django.test import SimpleTestCase

from jobs.ats import ADAPTERS, BoardNotFound
from jobs.ats.base import parse_dt
from jobs.ats.jsonld import JsonLdAdapter

SAMPLES = Path(__file__).parent / "samples"


def _resp(url, *, content: bytes = b"", status=200, method="GET", json_data=None):
    req = httpx.Request(method, url)
    if json_data is not None:
        return httpx.Response(status, json=json_data, request=req)
    return httpx.Response(status, content=content, request=req)


class FakeFetch:
    """Replacement for jobs.ats.base.fetch: routes URLs to canned responses."""

    def __init__(self, routes):
        self.routes = routes  # list of (substring, callable(url, kwargs) -> Response | Exception)
        self.calls = []

    def __call__(self, url, *, method="GET", retries=2, **kwargs):
        self.calls.append((method, url, kwargs))
        for needle, handler in self.routes:
            if needle in url:
                result = handler(url, kwargs)
                if isinstance(result, Exception):
                    raise result
                return result
        raise BoardNotFound(url)


def patch_fetch(module, routes):
    fake = FakeFetch(routes)
    return mock.patch(f"jobs.ats.{module}.fetch", fake), fake


def sample_json(name):
    return json.loads((SAMPLES / name).read_text())


class GreenhouseTests(SimpleTestCase):
    def test_parse_sample(self):
        p, fake = patch_fetch("greenhouse", [("boards-api.greenhouse.io/v1/boards/contentful/jobs",
                                              lambda u, k: _resp(u, json_data=sample_json("gh.json")))])
        with p:
            jobs = ADAPTERS["greenhouse"].fetch_jobs("contentful")
        self.assertEqual(len(jobs), len(sample_json("gh.json")["jobs"]))
        j = next(j for j in jobs if j.external_id == "8393390")
        self.assertEqual(j.title, "Customer Success Manager")
        self.assertEqual(j.apply_url, "https://job-boards.greenhouse.io/contentful/jobs/8393390")
        self.assertIn("New York, New York, United States", j.locations)
        self.assertIn("Denver, Colorado, United States", j.locations)
        self.assertEqual(j.department, "Customer Experience")
        self.assertEqual(j.posted_at, parse_dt("2026-11-16T12:05:24-05:00"))
        self.assertTrue(any("Berlin" in " ".join(j.locations) for j in jobs))


class LeverTests(SimpleTestCase):
    def test_parse_sample(self):
        p, _ = patch_fetch("lever", [("api.lever.co/v0/postings/spotify",
                                      lambda u, k: _resp(u, json_data=sample_json("lever.json")))])
        with p:
            jobs = ADAPTERS["lever"].fetch_jobs("spotify")
        self.assertEqual(len(jobs), len(sample_json("lever.json")))
        j = jobs[0]
        self.assertEqual(j.external_id, "2a55d6c9-c564-443a-be3e-a3851db5a93b")
        self.assertEqual(j.title, "Account Executive - Commercial, Spotify Technology")
        self.assertEqual(j.apply_url, "https://jobs.lever.co/spotify/2a55d6c9-c564-443a-be3e-a3851db5a93b")
        self.assertEqual(j.locations, ["New York, NY"])
        self.assertEqual(j.countries, ["US"])
        self.assertFalse(j.remote)
        self.assertEqual(j.department, "Platform")
        self.assertEqual(j.posted_at.year, 2026)

    def test_falls_back_to_eu_host(self):
        p, fake = patch_fetch("lever", [("api.eu.lever.co", lambda u, k: _resp(u, json_data=[]))])
        with p:
            self.assertEqual(ADAPTERS["lever"].fetch_jobs("acme"), [])
        self.assertEqual(len(fake.calls), 2)

    def test_not_found_anywhere(self):
        p, _ = patch_fetch("lever", [])
        with p, self.assertRaises(BoardNotFound):
            ADAPTERS["lever"].fetch_jobs("nope")


class AshbyTests(SimpleTestCase):
    def test_parse_sample(self):
        p, _ = patch_fetch("ashby", [("posting-api/job-board/linear",
                                      lambda u, k: _resp(u, json_data=sample_json("ashby.json")))])
        with p:
            jobs = ADAPTERS["ashby"].fetch_jobs("linear")
        j = next(j for j in jobs if j.external_id == "d3bc1ced-3ce4-4086-a050-555055dbb1ff")
        self.assertEqual(j.title, "Senior / Staff Fullstack Engineer")
        self.assertEqual(j.locations, ["Europe"])
        self.assertEqual(j.countries, ["European Union"])
        self.assertTrue(j.remote)
        self.assertEqual(j.department, "Engineering")
        self.assertEqual(j.apply_url, "https://jobs.ashbyhq.com/linear/d3bc1ced-3ce4-4086-a050-555055dbb1ff")

    def test_unlisted_jobs_skipped(self):
        data = {"jobs": [{"id": "1", "title": "x", "isListed": False}]}
        p, _ = patch_fetch("ashby", [("job-board/x", lambda u, k: _resp(u, json_data=data))])
        with p:
            self.assertEqual(ADAPTERS["ashby"].fetch_jobs("x"), [])


class PersonioTests(SimpleTestCase):
    def test_parse_sample(self):
        xml = (SAMPLES / "personio.xml").read_bytes()
        p, _ = patch_fetch("personio", [("1komma5grad.jobs.personio.de", lambda u, k: _resp(u, content=xml))])
        with p:
            jobs = ADAPTERS["personio"].fetch_jobs("1komma5grad")
        self.assertGreater(len(jobs), 10)
        j = next(j for j in jobs if j.external_id == "2800938")
        self.assertEqual(j.title, "(Junior) SEO & AI Marketing Manager (m/w/d)")
        self.assertEqual(j.locations, ["Berlin", "Berlin (Remote)"])
        self.assertEqual(j.department, "Marketing")
        self.assertEqual(j.apply_url, "https://1komma5grad.jobs.personio.de/job/2800938")
        self.assertEqual(j.posted_at, parse_dt("2026-09-17T07:57:12+00:00"))

    def test_falls_back_to_com(self):
        xml = b'<?xml version="1.0"?><workzag-jobs><position><id>7</id><name>Dev</name><office>Berlin</office></position></workzag-jobs>'
        p, _ = patch_fetch("personio", [("acme.jobs.personio.com", lambda u, k: _resp(u, content=xml))])
        with p:
            jobs = ADAPTERS["personio"].fetch_jobs("acme")
        self.assertEqual(jobs[0].apply_url, "https://acme.jobs.personio.com/job/7")

    def test_html_redirect_is_not_found(self):
        p, _ = patch_fetch("personio", [("jobs.personio", lambda u, k: _resp(u, content=b"<html>hi</html>"))])
        with p, self.assertRaises(BoardNotFound):
            ADAPTERS["personio"].fetch_jobs("ghost")


class SmartRecruitersTests(SimpleTestCase):
    def test_paginates(self):
        page = sample_json("sr.json")
        total = 250

        def handler(url, kwargs):
            offset = kwargs["params"]["offset"]
            content = page["content"][:100] if offset < 200 else page["content"][:50]
            return _resp(url, json_data={"offset": offset, "limit": 100, "totalFound": total, "content": content})

        p, fake = patch_fetch("smartrecruiters", [("companies/deliveryhero/postings", handler)])
        with p:
            jobs = ADAPTERS["smartrecruiters"].fetch_jobs("deliveryhero")
        self.assertEqual(len(fake.calls), 3)
        self.assertEqual(len(jobs), 250)
        j = jobs[0]
        self.assertEqual(j.external_id, "744000165050564")
        self.assertEqual(j.title, "Sr Finance Analyst Spain")
        self.assertEqual(j.apply_url, "https://jobs.smartrecruiters.com/deliveryhero/744000165050564")
        self.assertEqual(j.countries, ["ES"])
        self.assertIn("Madrid, Spain", j.locations)
        self.assertFalse(j.remote)
        self.assertEqual(j.department, "Finance")


class RecruiteeTests(SimpleTestCase):
    def test_parse_sample(self):
        p, _ = patch_fetch("recruitee", [("bunq.recruitee.com/api/offers",
                                          lambda u, k: _resp(u, json_data=sample_json("recruitee.json")))])
        with p:
            jobs = ADAPTERS["recruitee"].fetch_jobs("bunq")
        self.assertEqual(len(jobs), 15)
        j = next(j for j in jobs if j.title == "Branch Manager France & Italy")
        self.assertIn("Paris, Île-de-France, France", j.locations)
        self.assertEqual(j.countries, ["FR"])
        self.assertFalse(j.remote)
        self.assertEqual(j.department, "Support & Operations")
        self.assertTrue(j.apply_url.startswith("https://"))
        self.assertEqual(j.posted_at, parse_dt("2026-11-27T15:40:24+00:00"))


class WorkableTests(SimpleTestCase):
    def test_parse_sample_and_follow_next_page(self):
        data = sample_json("workable.json")
        pages = [dict(data, nextPage="tok"), {"results": data["results"][:1], "total": 9}]

        def handler(url, kwargs):
            return _resp(url, method="POST", json_data=pages.pop(0))

        p, fake = patch_fetch("workable", [("accounts/huggingface/jobs", handler)])
        with p:
            jobs = ADAPTERS["workable"].fetch_jobs("huggingface")
        self.assertEqual(fake.calls[0][0], "POST")
        self.assertEqual(fake.calls[1][2]["json"], {"query": "", "token": "tok"})
        self.assertEqual(len(jobs), len(data["results"]) + 1)
        j = jobs[0]
        self.assertEqual(j.external_id, "2F83B48969")
        self.assertEqual(j.apply_url, "https://apply.workable.com/huggingface/j/2F83B48969/")
        self.assertEqual(j.countries, ["FR"])
        self.assertTrue(j.remote)
        self.assertEqual(j.department, "Product")


class JsonLdTests(SimpleTestCase):
    HTML = """<html><head>
    <script type="application/ld+json">{"@context":"https://schema.org","@graph":[
      {"@type":"Organization","name":"Acme"},
      {"@type":"JobPosting","title":"Backend Engineer","url":"https://acme.de/jobs/1",
       "identifier":{"@type":"PropertyValue","value":"J-1"},"datePosted":"2026-11-01",
       "jobLocation":{"@type":"Place","address":{"addressLocality":"Berlin","addressCountry":"DE"}}},
      {"@type":"JobPosting","title":"Frontend Engineer","jobLocationType":"TELECOMMUTE",
       "applicantLocationRequirements":{"@type":"Country","name":"Germany"}}
    ]}</script>
    <script type="application/ld+json">not json</script></head></html>"""

    def test_parse(self):
        jobs = JsonLdAdapter.parse_html(self.HTML, "https://acme.de/careers")
        self.assertEqual(len(jobs), 2)
        a, b = jobs
        self.assertEqual((a.external_id, a.title, a.apply_url), ("J-1", "Backend Engineer", "https://acme.de/jobs/1"))
        self.assertEqual(a.locations, ["Berlin, DE"])
        self.assertEqual(a.countries, ["DE"])
        self.assertTrue(b.remote)
        self.assertIn("Remote - Germany", b.locations)
        self.assertEqual(b.apply_url, "https://acme.de/careers")
        self.assertTrue(b.external_id)  # stable hash fallback

    def test_fetch_requires_url(self):
        with self.assertRaises(ValueError):
            JsonLdAdapter().fetch_jobs("")
