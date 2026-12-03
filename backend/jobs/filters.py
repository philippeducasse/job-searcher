"""Pure functions that decide whether a scraped posting is relevant.

Two independent questions:
  * Is it a software-development (or adjacent) role?  -> classify_role()
  * Is it in Berlin, or remote with Germany allowed?   -> classify_location()
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Role classification
# ---------------------------------------------------------------------------

def _rx(*patterns: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


# A title must name an engineering *role* to be considered at all. This keeps
# e.g. "Marketing Manager, Mobile" or "Finance Lead (AI)" out, while team names
# like "Backend Engineer, Finance" are still fine.
ENGINEERING_NOUN = _rx(
    r"\bengineers?\b", r"\bdeveloper", r"entwickler", r"\bprogramm(er|ierer)\b", r"\binformatiker",
    r"\barchitect\b", r"\bscientist\b", r"\bsre\b", r"\bdev-?ops\b", r"\bdevsecops\b",
    r"\bmlops\b", r"\bsdet\b", r"\bqa\b", r"\btester\b", r"testautomat", r"\bsoftware",
    r"\bmember of technical staff\b", r"\btech(nical)? lead\b", r"\bdevrel\b", r"\bingenieur",
    r"\bcoder\b", r"architekt", r"\bsecurity researcher\b", r"\bpenetration test",
)

# Roles that are never development jobs even when they mention engineering
# words ("Engineering Recruiter", "Product Manager, Developer Platform").
EXCLUDE = _rx(
    r"\baccount (executive|manager|director)\b",
    r"\bsales (manager|director|representative|rep|development|lead|executive|associate|specialist|operations|consultant|agent)\b",
    r"\bhead of sales\b", r"\b(sdr|bdr)\b", r"\bbusiness develop(ment|er)\b",
    r"\bmarketing (manager|director|lead|specialist|associate)\b",
    r"\brecruit", r"\btalent (acquisition|partner|sourcer)\b", r"\bsourcer\b",
    r"\bpeople (partner|operations|business partner)\b", r"\bhr (manager|generalist|business partner)\b",
    r"\baccountant\b", r"\bcontroller\b", r"\bpayroll\b",
    r"\blawyer\b", r"\bparalegal\b", r"\bcounsel\b",
    r"\bcustomer success manager\b", r"\bsupport (agent|specialist|representative)\b",
    r"\btechnical marketing\b", r"\bit (support|administrator|helpdesk|technician)\b", r"\bhelp ?desk\b",
    r"\bcopywriter\b", r"\bcontent (writer|manager|strategist|creator)\b",
    r"\bdesigner\b", r"\bux researcher\b", r"\buser researcher\b",
    r"\bproduct (manager|owner|director|marketing)\b", r"\bhead of product\b", r"\bvp,? product\b",
    r"\b(program|project|delivery) manager\b", r"\bscrum master\b", r"\bagile coach\b",
    r"\b(data|business|financial|marketing|product|bi|reporting|operations|risk|fraud|credit|pricing) analyst\b",
    r"\b(mechanical|electrical|electronics|hardware|civil|chemical|structural|process|manufacturing|production|maintenance|hvac|field service|construction|automotive|validation|quality control|facility|facilities|lab|laboratory|test bench|commissioning|installation|solar|pv|energy systems) (engineer|ingenieur)",
    r"\b(category|procurement|purchasing|licen[cs]e|vendor|sourcing) manager\b", r"\bbuyer\b", r"\beink[aä]uf",
    r"\btechnician\b", r"\bmechatroni", r"\b(executive|personal|team) assistant\b",
)

# Ordered: first matching category wins.
ROLE_RULES: list[tuple[str, re.Pattern]] = [
    ("management", _rx(
        r"\bengineering manager\b", r"\bmanager,? (software )?engineering\b",
        r"\bhead of (engineering|software|development|technology|platform|infrastructure|data engineering|mobile|frontend|backend)\b",
        r"\b(vp|vice president),? (of )?(engineering|technology)\b",
        r"\bdirector,? (of )?(engineering|software|technology)\b", r"\bengineering director\b",
        r"\bcto\b", r"\bchief technology officer\b", r"\bentwicklungsleit",
    )),
    ("security", _rx(
        r"\bsecurity (engineer|architect|researcher|developer|specialist|analyst)\b",
        r"\b(appsec|devsecops|secops)\b", r"\bapplication security\b", r"\bcloud security\b",
        r"\bpenetration test", r"\boffensive security\b", r"\bdetection engineer",
    )),
    ("solutions", _rx(
        r"\bsolutions? (engineer|architect|consultant)\b", r"\bsales engineer\b",
        r"\bpre-?sales engineer\b", r"\bdeveloper (advoca|relations|evangel|experience)",
        r"\bdevrel\b", r"\bforward[- ]deployed\b", r"\bcustomer engineer\b",
        r"\b(integration|implementation|support|technical support|customer success|business value|value) engineer\b",
    )),
    ("devops", _rx(
        r"\bdev-?ops\b", r"\bsre\b", r"\bsite reliability\b", r"\breliability engineer",
        r"\bplatform engineer", r"\binfrastructure engineer", r"\bcloud (engineer|architect)\b",
        r"\bkubernetes\b", r"\b(build|release) engineer", r"\bsystems? engineer\b",
        r"\bdeveloper productivity\b", r"\bplatform\b.*\b(engineer|developer)\b",
        r"\binfrastructure\b.*\bengineer\b",
    )),
    ("mobile", _rx(
        r"\bios\b", r"\bandroid\b", r"\bmobile\b", r"\breact native\b", r"\bflutter\b",
    )),
    ("data", _rx(
        r"\bdata engineer", r"\banalytics engineer", r"\bmachine learning\b", r"\bml\b", r"\bmlops\b",
        r"\bai\b", r"\ba\.i\.\b", r"\bdata scien", r"\bdata platform\b", r"\bllm\b",
        r"\bdeep learning\b", r"\bcomputer vision\b", r"\bnlp\b", r"\bapplied scientist\b",
        r"\b(bi|business intelligence) (engineer|developer)\b", r"\bdata architect\b",
        r"\bresearch (engineer|scientist)\b",
    )),
    ("qa", _rx(
        r"\bqa\b", r"\bquality assurance\b", r"\bquality engineer", r"\btest (automation|engineer)",
        r"\bsdet\b", r"\bengineer in test\b", r"\btester\b", r"\btestautomat", r"\bsoftwaretest",
    )),
    ("fullstack", _rx(r"\bfull[- ]?stack")),
    ("frontend", _rx(
        r"\bfront[- ]?end", r"\bweb ?(developer|engineer|entwickler)", r"\bui engineer\b",
        r"\b(react|angular|vue(\.js)?|javascript|typescript)\b.*\b(engineer|developer|entwickler)\b",
        r"\bdesign engineer\b",
    )),
    ("backend", _rx(
        r"\bback[- ]?end",
        # The engineering-noun check already ran, so a language name is enough here.
        r"\b(java|golang|python|ruby|rails|php|node(\.js)?|scala|elixir|rust|kotlin|clojure|erlang)\b",
        r"\.net\b", r"\bc#", r"\bc\+\+", r"\bgo (engineer|developer|entwickler)\b", r"\(go\)",
        r"\bapi (engineer|developer)\b", r"\bdistributed systems\b",
    )),
    ("software", _rx(
        r"\bsoftware", r"\bdeveloper\b", r"entwickl", r"architekt", r"\bprogrammer\b", r"\bprogrammierer\b",
        r"\binformatiker", r"\bmember of technical staff\b", r"\btech(nical)? lead\b",
        r"\b(staff|principal|founding|product|senior|junior|lead) engineer\b",
        r"\bengineer\b", r"\bingenieur\b", r"\barchitect\b", r"\bcoder\b",
    )),
]

SENIORITY_RULES: list[tuple[str, re.Pattern]] = [
    ("intern", _rx(r"\bintern(ship)?\b", r"\bworking student\b", r"\bwerkstudent", r"\bpraktik",
                   r"\btrainee\b", r"\bausbildung\b", r"\bthesis\b", r"\bstudent\b", r"\bapprentice")),
    ("staff", _rx(r"\bstaff\b", r"\bprincipal\b", r"\bdistinguished\b", r"\barchitect\b")),
    ("lead", _rx(r"\blead\b", r"\bteam ?lead", r"\bhead of\b", r"\bmanager\b", r"\bdirector\b",
                 r"\bvp\b", r"\bvice president\b", r"\bcto\b", r"\bchief\b", r"\bleiter")),
    ("senior", _rx(r"\bsenior\b", r"\bsr\.?\b", r"\biii\b", r"\bexpert\b")),
    ("junior", _rx(r"\bjunior\b", r"\bjr\.?\b", r"\bgraduate\b", r"\bentry[- ]level\b", r"\bberufseinsteiger")),
    ("mid", _rx(r"\bmid(-level)?\b", r"\bii\b", r"\bintermediate\b", r"\bprofessional\b")),
]


@dataclass(frozen=True)
class RoleMatch:
    category: str
    seniority: str  # "" when unknown


def classify_role(title: str, department: str = "") -> RoleMatch | None:
    """Return the role category for an engineering title, or None if irrelevant.

    Only the title decides inclusion; the department is a tiebreaker for
    generic titles like "Senior Engineer" (e.g. department "Data Platform").
    """
    t = " ".join(title.split())
    if not t or EXCLUDE.search(t):
        return None
    if not (ENGINEERING_NOUN.search(t) or ROLE_RULES[0][1].search(t)):
        return None
    category = None
    for cat, rx in ROLE_RULES:
        if rx.search(t):
            category = cat
            break
    if category is None:
        return None
    if category == "software" and department:
        for cat, rx in ROLE_RULES[:-1]:
            if cat not in ("management", "solutions") and rx.search(department):
                category = cat
                break
    seniority = ""
    for level, rx in SENIORITY_RULES:
        if rx.search(t):
            seniority = level
            break
    return RoleMatch(category, seniority)


# ---------------------------------------------------------------------------
# Location classification
# ---------------------------------------------------------------------------

BERLIN = _rx(r"\bberlin\b")
REMOTE = _rx(r"\bremote\b", r"\bhome ?office\b", r"\bwork from home\b", r"\bwfh\b",
             r"\bdistributed\b", r"\banywhere\b", r"\bortsunabh[aä]ngig", r"\bmobiles arbeiten\b",
             r"\btelecommut", r"\bfully remote\b")
# Regions that include Germany.
GERMANY_OK = _rx(r"\bgermany\b", r"\bdeutschland\b", r"\bgerman\b", r"\bdach\b", r"\beurope\b",
                 r"\beuropean\b", r"\beu\b", r"\bemea\b", r"\bcet\b", r"\bcest\b", r"\bworldwide\b",
                 r"\bglobal(ly)?\b", r"\banywhere\b",
                 # German cities: "Remote - Munich" style strings still mean remote within DE.
                 r"\b(berlin|munich|m[uü]nchen|hamburg|cologne|k[oö]ln|frankfurt|stuttgart|"
                 r"d[uü]sseldorf|leipzig|dresden|hannover|nuremberg|n[uü]rnberg|karlsruhe)\b")
# Country code must be upper case: "de" is a common word in other languages.
GERMANY_CODE = re.compile(r"\b(DE|DEU)\b")
# Places that, when they are the only region given, rule Germany out.
OTHER_REGION = _rx(
    r"\b(usa?|u\.s\.a?\.?|united states|america|americas|north america|amer|namer|noram|na|latam|latin america|"
    r"canada|mexico|brazil|apj|anz|mena|gcc|"
    r"m[eé]xico|argentina|colombia|chile|uk|u\.k\.|united kingdom|great britain|england|scotland|ireland|"
    r"spain|portugal|france|italy|netherlands|belgium|luxembourg|switzerland|austria|poland|czech|czechia|"
    r"slovakia|hungary|romania|bulgaria|croatia|serbia|greece|turkey|t[uü]rkiye|ukraine|sweden|norway|denmark|"
    r"finland|estonia|latvia|lithuania|israel|india|pakistan|bangladesh|apac|asia|singapore|japan|china|"
    r"hong kong|korea|vietnam|philippines|indonesia|malaysia|thailand|australia|new zealand|south africa|"
    r"nigeria|kenya|egypt|morocco|uae|dubai|saudi|qatar|"
    r"london|dublin|madrid|barcelona|lisbon|porto|paris|amsterdam|rotterdam|warsaw|krakow|prague|vienna|"
    r"zurich|z[uü]rich|stockholm|copenhagen|oslo|helsinki|tallinn|riga|vilnius|tel aviv|bangalore|bengaluru|"
    r"new york|nyc|san francisco|sf|seattle|austin|boston|chicago|toronto|vancouver|montreal|sydney|"
    r"melbourne|tokyo|sao paulo|são paulo|buenos aires|cape town|lagos|nairobi|cairo|istanbul|bucharest|"
    r"sofia|budapest|athens|belgrade|kyiv|kiev|milan|rome|brussels)\b"
)

# "Pittsburgh, PA" style US locations (case-sensitive; DE is left out on purpose).
US_STATE = re.compile(
    r",\s*(AL|AK|AZ|AR|CA|CO|CT|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|"
    r"NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b"
)

GERMANY_CODES = {"de", "deu", "germany", "deutschland"}


@dataclass(frozen=True)
class LocationMatch:
    is_berlin: bool
    is_remote_de: bool

    @property
    def relevant(self) -> bool:
        return self.is_berlin or self.is_remote_de


def _is_germany(country: str) -> bool:
    """True for Germany itself or a region that includes it ("European Union", "EMEA")."""
    c = " ".join(country.split())
    return c.lower() in GERMANY_CODES or bool(GERMANY_OK.search(c))


def _region_kind(loc: str) -> str:
    """'de' if the string allows Germany, 'foreign' if it names only other places, else 'none'."""
    if GERMANY_OK.search(loc) or GERMANY_CODE.search(loc):
        return "de"
    if OTHER_REGION.search(loc) or US_STATE.search(loc):
        return "foreign"
    return "none"


def classify_location(
    locations: list[str],
    countries: list[str] | None = None,
    remote: bool | None = None,
) -> LocationMatch:
    """Decide whether a posting is in Berlin or remote-with-Germany-allowed.

    locations: free-text location strings from the posting.
    countries: structured country codes/names, if the ATS provides them.
    remote:    structured remote flag, if the ATS provides one.
    """
    locations = [" ".join(l.split()) for l in locations if l and l.strip()]
    countries = [c for c in (countries or []) if c and c.strip()]
    has_de_country = any(_is_germany(c) for c in countries)
    only_foreign_countries = bool(countries) and not has_de_country

    is_berlin = any(BERLIN.search(l) for l in locations)

    kinds = [_region_kind(l) for l in locations]
    # Other locations qualify a bare "Remote": "Remote · Seattle, WA" is US-remote,
    # "Remote · Hamburg" is remote in Germany.
    bare_remote_ok = not only_foreign_countries and not ("foreign" in kinds and "de" not in kinds)

    is_remote_de = bool(remote and has_de_country)
    for loc, kind in zip(locations, kinds):
        if is_remote_de:
            break
        if not (REMOTE.search(loc) or remote):
            continue
        if kind == "de":
            is_remote_de = True
        elif kind == "none" and bare_remote_ok:
            is_remote_de = True
    if not is_remote_de and remote and not locations and not only_foreign_countries:
        is_remote_de = True

    return LocationMatch(is_berlin=is_berlin, is_remote_de=is_remote_de)


_TITLE_SPLIT = re.compile(r"\s+[-–—|/]\s+|[(),\[\]]")


def title_location_hints(title: str) -> list[str]:
    """Location fragments from a title: "EMEA Remote" from "Senior Engineer - EMEA Remote",
    ["Canada", "Remote"] from "Engineer | Canada | Remote", ["UK"] from "Sales Engineer - UK".
    Some boards only put the remote region in the title."""
    parts = [p.strip() for p in _TITLE_SPLIT.split(title or "") if p and p.strip()]
    # A bare region like "EMEA" in a title often names the team's scope, so region-only
    # fragments may only rule Germany out ("Sales Engineer - UK"), never in.
    return [p for i, p in enumerate(parts)
            if (REMOTE.search(p) and len(p.split()) <= 4)
            or (i > 0 and len(p.split()) <= 4 and _region_kind(p) == "foreign")]
