from unittest import mock

import httpx
from django.test import SimpleTestCase

from jobs.ats.detect import Detected, DetectionError, detect, detect_from_html, detect_from_url


class DetectUrlTests(SimpleTestCase):
    CASES = [
        ("https://boards.greenhouse.io/contentful", "greenhouse", "contentful"),
        ("https://job-boards.greenhouse.io/contentful/jobs/8393390", "greenhouse", "contentful"),
        ("https://job-boards.eu.greenhouse.io/acme", "greenhouse", "acme"),
        ("https://boards.greenhouse.io/embed/job_board?for=n26", "greenhouse", "n26"),
        ("https://jobs.lever.co/spotify", "lever", "spotify"),
        ("https://jobs.eu.lever.co/acme/123-abc", "lever", "acme"),
        ("https://jobs.ashbyhq.com/linear", "ashby", "linear"),
        ("https://jobs.ashbyhq.com/linear/d3bc1ced", "ashby", "linear"),
        ("https://1komma5grad.jobs.personio.de/", "personio", "1komma5grad"),
        ("https://personio-de.jobs.personio.com/job/1", "personio", "personio-de"),
        ("https://jobs.smartrecruiters.com/DeliveryHero", "smartrecruiters", "DeliveryHero"),
        ("https://careers.smartrecruiters.com/deliveryhero/tech", "smartrecruiters", "deliveryhero"),
        ("https://bunq.recruitee.com/o/security-engineer", "recruitee", "bunq"),
        ("https://apply.workable.com/huggingface/", "workable", "huggingface"),
        ("https://apply.workable.com/huggingface/j/2F83B48969/", "workable", "huggingface"),
    ]

    def test_cases(self):
        for url, ats, slug in self.CASES:
            self.assertEqual(detect_from_url(url), Detected(ats, slug), url)

    def test_unknown(self):
        self.assertIsNone(detect_from_url("https://www.example.com/careers"))


class DetectHtmlTests(SimpleTestCase):
    def test_embed_script(self):
        html = '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>'
        self.assertEqual(detect_from_html(html), Detected("greenhouse", "acme"))

    def test_most_common_link_wins(self):
        html = ('<a href="https://jobs.lever.co/acme/1">a</a><a href="https://jobs.lever.co/acme/2">b</a>'
                '<a href="https://apply.workable.com/partner/">p</a>')
        self.assertEqual(detect_from_html(html), Detected("lever", "acme"))


def _page(html, url="https://acme.de/careers"):
    return httpx.Response(200, text=html, request=httpx.Request("GET", url))


class DetectFetchTests(SimpleTestCase):
    def test_direct_url_needs_no_fetch(self):
        with mock.patch("jobs.ats.detect.fetch") as f:
            self.assertEqual(detect("jobs.ashbyhq.com/linear"), Detected("ashby", "linear"))
            f.assert_not_called()

    def test_page_with_embed(self):
        with mock.patch("jobs.ats.detect.fetch", return_value=_page('<iframe src="https://acme.jobs.personio.de/?display=en">')):
            self.assertEqual(detect("https://acme.de/careers"), Detected("personio", "acme"))

    def test_page_with_jsonld(self):
        html = '<script type="application/ld+json">{"@type":"JobPosting","title":"Dev"}</script>'
        with mock.patch("jobs.ats.detect.fetch", return_value=_page(html)):
            self.assertEqual(detect("https://acme.de/careers"), Detected("jsonld", ""))

    def test_nothing_found(self):
        with mock.patch("jobs.ats.detect.fetch", return_value=_page("<html>We are hiring!</html>")):
            with self.assertRaises(DetectionError):
                detect("https://acme.de/careers")

    def test_fetch_error(self):
        with mock.patch("jobs.ats.detect.fetch", side_effect=httpx.ConnectError("boom")):
            with self.assertRaises(DetectionError):
                detect("https://acme.de/careers")
