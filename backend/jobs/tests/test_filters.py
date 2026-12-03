from django.test import SimpleTestCase

from jobs.filters import classify_location, classify_role, title_location_hints


class RoleTests(SimpleTestCase):
    def assertRole(self, title, category, seniority=None, department=""):
        m = classify_role(title, department)
        self.assertIsNotNone(m, f"{title!r} should match")
        self.assertEqual(m.category, category, title)
        if seniority is not None:
            self.assertEqual(m.seniority, seniority, title)

    def assertNotRole(self, title):
        self.assertIsNone(classify_role(title), f"{title!r} should not match")

    def test_engineering_titles(self):
        self.assertRole("Senior Backend Engineer (Go)", "backend", "senior")
        self.assertRole("Frontend Developer (m/w/d)", "frontend")
        self.assertRole("Full Stack Engineer", "fullstack")
        self.assertRole("Fullstack-Entwickler (m/w/d)", "fullstack")
        self.assertRole("iOS Engineer", "mobile")
        self.assertRole("Senior Android Developer", "mobile", "senior")
        self.assertRole("Site Reliability Engineer", "devops")
        self.assertRole("Staff Platform Engineer", "devops", "staff")
        self.assertRole("DevOps Engineer", "devops")
        self.assertRole("Data Engineer", "data")
        self.assertRole("Machine Learning Engineer", "data")
        self.assertRole("Senior Data Scientist", "data", "senior")
        self.assertRole("QA Automation Engineer", "qa")
        self.assertRole("Application Security Engineer", "security")
        self.assertRole("Engineering Manager, Payments", "management", "lead")
        self.assertRole("Head of Engineering", "management", "lead")
        self.assertRole("Solutions Engineer", "solutions")
        self.assertRole("Developer Advocate", "solutions")
        self.assertRole("Manager, Developer Advocacy, EMEA", "solutions", "lead")
        self.assertRole("Software Engineer", "software")
        self.assertRole("Softwareentwickler Java (m/w/d)", "backend")
        self.assertRole("Senior Python Developer", "backend", "senior")
        self.assertRole("Working Student Software Engineering", "software", "intern")
        self.assertRole("Werkstudent Softwareentwicklung", "software", "intern")
        self.assertRole("Junior Software Engineer", "software", "junior")
        self.assertRole("Senior Backend Engineer, Finance", "backend", "senior")
        self.assertRole("Software Engineer - Marketing Technology", "software")
        self.assertRole("Senior Android Engineer - AI Product", "mobile", "senior")

    def test_department_refines_generic_title(self):
        self.assertRole("Senior Software Engineer", "data", department="Data Engineering")
        self.assertRole("Senior Software Engineer", "software", department="Engineering")

    def test_non_engineering_titles(self):
        for t in [
            "Account Executive DACH", "Engineering Recruiter", "Talent Acquisition Partner (Tech)",
            "Product Manager, Developer Platform", "Senior Product Designer", "Data Analyst",
            "Marketing Manager Mobile", "Finance Lead (AI)", "Customer Success Manager",
            "Technical Program Manager", "Mechanical Engineer", "Hardware Engineer",
            "Sales Development Representative", "Office Manager", "Head of Sales",
            "Content Writer", "Legal Counsel", "Warehouse Associate",
            "(Senior) Category Manager IT & Software (m/f/d)", "Lab Engineer (m/f/d)",
            "Software License Manager", "Principal Technical Marketing Engineer", "IT Support Engineer",
            "Business Developer Germany - Account Growth Germany (m/w/d)",
        ]:
            self.assertNotRole(t)


class LocationTests(SimpleTestCase):
    def test_berlin(self):
        m = classify_location(["Berlin, Germany"])
        self.assertTrue(m.is_berlin)
        self.assertFalse(m.is_remote_de)
        self.assertTrue(classify_location(["London", "Berlin"]).is_berlin)
        self.assertTrue(classify_location(["Hybrid - Berlin"]).is_berlin)

    def test_other_german_city_onsite_is_irrelevant(self):
        self.assertFalse(classify_location(["Munich, Germany"]).relevant)
        self.assertFalse(classify_location(["Hamburg"], ["DE"]).relevant)

    def test_remote_germany(self):
        for locs in (["Remote - Germany"], ["Remote (DE)"], ["Remote, Europe"], ["Remote - EMEA"],
                     ["Germany (Remote)"], ["Remote (CET +/- 2h)"], ["Homeoffice Deutschland"],
                     ["Remote"], ["Remote - UK or Germany"], ["Remote - Munich"]):
            self.assertTrue(classify_location(locs).is_remote_de, locs)

    def test_remote_elsewhere(self):
        for locs in (["Remote - US"], ["Remote, UK"], ["Remote (Spain)"], ["Remote - Americas"],
                     ["Remote - Ciudad de México"], ["Remote - London"], ["Remote, India"]):
            self.assertFalse(classify_location(locs).is_remote_de, locs)

    def test_structured_fields(self):
        self.assertTrue(classify_location(["Munich"], ["DE"], remote=True).is_remote_de)
        self.assertTrue(classify_location([], ["de"], remote=True).is_remote_de)
        self.assertFalse(classify_location(["Remote"], ["United States"], remote=True).is_remote_de)
        self.assertFalse(classify_location(["Lisbon"], ["PT"], remote=True).is_remote_de)
        self.assertFalse(classify_location(["Munich"], ["DE"], remote=False).relevant)
        self.assertTrue(classify_location([], [], remote=True).is_remote_de)

    def test_region_countries_include_germany(self):
        # Ashby reports addressCountry "European Union" for EU-wide remote roles.
        self.assertTrue(classify_location(["Remote"], ["European Union"], remote=True).is_remote_de)
        self.assertTrue(classify_location(["Remote"], ["Europe"]).is_remote_de)
        self.assertTrue(classify_location([], ["EMEA"], remote=True).is_remote_de)
        self.assertFalse(classify_location(["Remote"], ["North America"], remote=True).is_remote_de)

    def test_bare_remote_qualified_by_other_locations(self):
        self.assertFalse(classify_location(["Distributed", "Seattle, WA"]).is_remote_de)
        self.assertFalse(classify_location(["Distributed", "Pittsburgh, PA"]).is_remote_de)
        self.assertFalse(classify_location(["Remote", "US"]).is_remote_de)
        self.assertFalse(classify_location(["Remote, AMER"]).is_remote_de)
        self.assertFalse(classify_location(["Sydney, Australia", "Distributed, APJ"]).is_remote_de)
        self.assertTrue(classify_location(["Distributed", "München, Bayern, Germany"]).is_remote_de)
        self.assertTrue(classify_location(["Remote", "Hamburg", "Berlin"]).is_remote_de)
        self.assertTrue(classify_location(["Remote", "Riederich"]).is_remote_de)
        self.assertTrue(classify_location(["Spain", "Distributed, Global"]).is_remote_de)

    def test_mixed(self):
        m = classify_location(["Berlin", "Remote - US"])
        self.assertTrue(m.is_berlin)
        self.assertFalse(m.is_remote_de)


class TitleHintTests(SimpleTestCase):
    def test_hints(self):
        self.assertEqual(title_location_hints("Senior Engineer, Bot Detection - EMEA Remote"), ["EMEA Remote"])
        self.assertEqual(title_location_hints("Backend Engineer (Remote, Germany)"), ["Remote"])
        self.assertEqual(title_location_hints("Backend Engineer"), [])
        self.assertEqual(title_location_hints("Senior Sales Engineer - UK"), ["UK"])
        self.assertEqual(title_location_hints("Software Engineer - Payments"), [])
        self.assertEqual(title_location_hints("Manager, Developer Advocacy, EMEA"), [])
        self.assertFalse(classify_location(["Remote"] + title_location_hints("Sales Engineer - UK")).is_remote_de)
        hints = title_location_hints("Software Engineer - US Remote")
        self.assertFalse(classify_location(hints, ["US"], remote=True).is_remote_de)
        hints = title_location_hints("Software Engineer - EMEA Remote")
        self.assertTrue(classify_location(["France"] + hints, ["FR"], remote=True).is_remote_de)
        hints = title_location_hints("Staff Mobile Engineer - Session Replay | Canada | Remote")
        self.assertEqual(hints, ["Canada", "Remote"])
        self.assertFalse(classify_location(["Canada (Remote)", "USA (Remote)"] + hints).is_remote_de)
