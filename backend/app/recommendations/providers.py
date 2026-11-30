"""Job providers: one class per legitimate public source (ADR-0013).

Every provider turns its source's JSON into `NormalizedJob`. Security rules:
- hosts are fixed in code; only query parameters vary;
- company board identifiers come from server configuration and must match a strict
  pattern (no user input ever reaches a URL path) → no SSRF;
- responses are size-limited and parsed defensively; HTML is reduced to plain text.

Attribution: `source_name` and the original `url`/`apply_url` are shown unchanged on every
card, as the sources' terms require.
"""

import html
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

USER_AGENT = "Intervo/2.0 (career practice platform; job recommendations)"
MAX_RESPONSE_BYTES = 15 * 1024 * 1024
BOARD_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"</?(p|div|li|br|h[1-6]|ul|ol|tr)[^>]*>", re.I)


@dataclass
class JobQuery:
    keywords: str
    location: str | None = None
    remote_only: bool = False
    page: int = 1


@dataclass
class NormalizedJob:
    provider: str
    external_id: str
    title: str
    company: str
    url: str
    source_name: str
    location: str = ""
    remote_type: str = "unknown"
    employment_type: str | None = None
    seniority: str | None = None
    description: str = ""
    tags: list[str] = field(default_factory=list)
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    posted_at: datetime | None = None
    expires_at: datetime | None = None
    apply_url: str | None = None


class ProviderError(Exception):
    pass


def html_to_text(value: str | None, limit: int = 20000) -> str:
    if not value:
        return ""
    text = _BLOCK.sub("\n", value)
    text = html.unescape(_TAG.sub(" ", text))
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()[:limit]


def _safe_url(value: Any) -> str | None:
    url = str(value or "").strip()
    return url if url.startswith(("https://", "http://")) and len(url) < 2000 else None


def _dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, int | float):
            seconds = value / 1000 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(seconds, tz=UTC)
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (ValueError, OSError, OverflowError):
        return None


def _num(value: Any) -> float | None:
    try:
        number = float(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def remote_type_from(*values: Any) -> str:
    text = " ".join(str(v or "") for v in values).lower()
    if "hybrid" in text:
        return "hybrid"
    if any(w in text for w in ("remote", "anywhere", "worldwide", "work from home")):
        return "remote"
    if any(w in text for w in ("on-site", "onsite", "in office", "in-office")):
        return "onsite"
    return "unknown"


def employment_type_from(value: Any) -> str | None:
    text = str(value or "").lower().replace("-", "").replace("_", "").replace(" ", "")
    for key, words in (
        ("full_time", ("fulltime", "permanent")),
        ("part_time", ("parttime",)),
        ("contract", ("contract", "contractor", "temporary", "freelance")),
        ("internship", ("intern",)),
    ):
        if any(w in text for w in words):
            return key
    return None


class JobProvider(Protocol):
    key: str
    source_name: str
    supports_query: bool  # False = a feed we fetch and filter locally
    min_interval_minutes: int

    def enabled(self, settings: Settings) -> bool: ...

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]: ...


def _get_json(client: httpx.Client, url: str, **kwargs: Any) -> Any:
    try:
        response = client.get(url, **kwargs)
    except httpx.HTTPError as exc:
        raise ProviderError(type(exc).__name__) from exc
    if response.status_code != 200:
        raise ProviderError(f"HTTP {response.status_code}")
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise ProviderError("response too large")
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError("invalid JSON") from exc


class Arbeitnow:
    key = "arbeitnow"
    source_name = "Arbeitnow"
    supports_query = False
    min_interval_minutes = 60

    def enabled(self, settings: Settings) -> bool:
        return True

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        data = _get_json(
            client, "https://www.arbeitnow.com/api/job-board-api", params={"page": query.page}
        )
        jobs = []
        for item in (data or {}).get("data", [])[:300]:
            url = _safe_url(item.get("url"))
            if not url or not item.get("title"):
                continue
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("slug") or url)[:200],
                    title=str(item["title"])[:300],
                    company=str(item.get("company_name") or "Unknown")[:200],
                    url=url,
                    apply_url=url,
                    source_name=self.source_name,
                    location=str(item.get("location") or "")[:300],
                    remote_type="remote"
                    if item.get("remote")
                    else remote_type_from(item.get("location")),
                    employment_type=employment_type_from(" ".join(item.get("job_types") or [])),
                    description=html_to_text(item.get("description")),
                    tags=[str(t)[:60] for t in (item.get("tags") or [])][:15],
                    posted_at=_dt(item.get("created_at")),
                )
            )
        return jobs


class Himalayas:
    key = "himalayas"
    source_name = "Himalayas"
    supports_query = True
    min_interval_minutes = 180

    def enabled(self, settings: Settings) -> bool:
        return True

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        data = _get_json(
            client,
            "https://himalayas.app/jobs/api/search",
            params={"q": query.keywords, "page": query.page},
        )
        jobs = []
        for item in (data or {}).get("jobs", [])[:100]:
            url = _safe_url(item.get("applicationLink"))
            if not url or not item.get("title"):
                continue
            seniority = (
                (item.get("seniority") or [None])[0]
                if isinstance(item.get("seniority"), list)
                else item.get("seniority")
            )
            locations = item.get("locationRestrictions") or []
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("guid") or url)[:200],
                    title=str(item["title"])[:300],
                    company=str(item.get("companyName") or "Unknown")[:200],
                    url=url,
                    apply_url=url,
                    source_name=self.source_name,
                    location=(", ".join(locations[:6]) + (" +" if len(locations) > 6 else ""))[:300]
                    if locations
                    else "Worldwide",
                    remote_type="remote",
                    employment_type=employment_type_from(item.get("employmentType")),
                    seniority=str(seniority).lower()[:20] if seniority else None,
                    description=html_to_text(item.get("description") or item.get("excerpt")),
                    tags=[str(c)[:60] for c in (item.get("categories") or [])][:15],
                    salary_min=_num(item.get("minSalary")),
                    salary_max=_num(item.get("maxSalary")),
                    salary_currency=(item.get("currency") or None),
                    salary_period=(item.get("salaryPeriod") or None),
                    posted_at=_dt(item.get("pubDate")),
                    expires_at=_dt(item.get("expiryDate")),
                )
            )
        return jobs


class Jobicy:
    key = "jobicy"
    source_name = "Jobicy"
    supports_query = True
    min_interval_minutes = 180

    def enabled(self, settings: Settings) -> bool:
        return True

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        data = _get_json(
            client,
            "https://jobicy.com/api/v2/remote-jobs",
            params={"count": 50, "tag": query.keywords},
        )
        jobs = []
        for item in (data or {}).get("jobs", [])[:100]:
            url = _safe_url(item.get("url"))
            if not url or not item.get("jobTitle"):
                continue
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("id") or url)[:200],
                    title=html.unescape(str(item["jobTitle"]))[:300],
                    company=str(item.get("companyName") or "Unknown")[:200],
                    url=url,
                    apply_url=url,
                    source_name=self.source_name,
                    location=str(item.get("jobGeo") or "Remote")[:300],
                    remote_type="remote",
                    employment_type=employment_type_from(
                        " ".join(item.get("jobType") or [])
                        if isinstance(item.get("jobType"), list)
                        else item.get("jobType")
                    ),
                    seniority=str(item.get("jobLevel") or "").lower()[:20] or None,
                    description=html_to_text(item.get("jobDescription") or item.get("jobExcerpt")),
                    tags=[str(t)[:60] for t in (item.get("jobIndustry") or [])][:15],
                    salary_min=_num(item.get("annualSalaryMin")),
                    salary_max=_num(item.get("annualSalaryMax")),
                    salary_currency=item.get("salaryCurrency") or None,
                    salary_period="year" if item.get("annualSalaryMin") else None,
                    posted_at=_dt(item.get("pubDate")),
                )
            )
        return jobs


class RemoteOK:
    key = "remoteok"
    source_name = "Remote OK"
    supports_query = True
    min_interval_minutes = 240

    def enabled(self, settings: Settings) -> bool:
        return True

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        tag = re.sub(r"[^a-z0-9]+", "-", query.keywords.lower()).strip("-").split("-")[0] or "dev"
        data = _get_json(client, "https://remoteok.com/api", params={"tag": tag})
        jobs = []
        for item in (data or [])[1:120]:  # the first element is the API's legal notice
            if not isinstance(item, dict):
                continue
            url = _safe_url(item.get("url"))
            if not url or not item.get("position"):
                continue
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("id") or url)[:200],
                    title=str(item["position"])[:300],
                    company=str(item.get("company") or "Unknown")[:200],
                    url=url,
                    apply_url=_safe_url(item.get("apply_url")) or url,
                    source_name=self.source_name,
                    location=str(item.get("location") or "Remote")[:300],
                    remote_type="remote",
                    description=html_to_text(item.get("description")),
                    tags=[str(t)[:60] for t in (item.get("tags") or [])][:15],
                    salary_min=_num(item.get("salary_min")),
                    salary_max=_num(item.get("salary_max")),
                    salary_currency="USD" if _num(item.get("salary_min")) else None,
                    salary_period="year" if _num(item.get("salary_min")) else None,
                    posted_at=_dt(item.get("date") or item.get("epoch")),
                )
            )
        return jobs


class Greenhouse:
    key = "greenhouse"
    source_name = "Greenhouse"
    supports_query = False
    min_interval_minutes = 360

    def enabled(self, settings: Settings) -> bool:
        return bool(self.boards(settings))

    @staticmethod
    def boards(settings: Settings) -> list[str]:
        return [b for b in settings.csv(settings.greenhouse_boards) if BOARD_ID.match(b)][:20]

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        jobs = []
        for board in self.boards(settings):
            try:
                data = _get_json(
                    client,
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                    params={"content": "true"},
                )
            except ProviderError as exc:
                logger.info(
                    "greenhouse board skipped",
                    extra={"fields": {"board": board, "error": str(exc)}},
                )
                continue
            for item in (data or {}).get("jobs", [])[:400]:
                url = _safe_url(item.get("absolute_url"))
                if not url or not item.get("title"):
                    continue
                location = str((item.get("location") or {}).get("name") or "")
                jobs.append(
                    NormalizedJob(
                        provider=self.key,
                        external_id=f"{board}:{item.get('id')}"[:200],
                        title=str(item["title"])[:300],
                        company=str(item.get("company_name") or board.title())[:200],
                        url=url,
                        apply_url=url,
                        source_name=f"{self.source_name} · {item.get('company_name') or board}",
                        location=location[:300],
                        remote_type=remote_type_from(location, item.get("title")),
                        description=html_to_text(html.unescape(item.get("content") or "")),
                        tags=[
                            str(d.get("name"))[:60]
                            for d in (item.get("departments") or [])
                            if d.get("name")
                        ][:5],
                        posted_at=_dt(item.get("first_published") or item.get("updated_at")),
                    )
                )
        return jobs


class Lever:
    key = "lever"
    source_name = "Lever"
    supports_query = False
    min_interval_minutes = 360

    def enabled(self, settings: Settings) -> bool:
        return bool(self.companies(settings))

    @staticmethod
    def companies(settings: Settings) -> list[str]:
        return [c for c in settings.csv(settings.lever_companies) if BOARD_ID.match(c)][:20]

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        jobs = []
        for company in self.companies(settings):
            try:
                data = _get_json(
                    client, f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"}
                )
            except ProviderError as exc:
                logger.info(
                    "lever company skipped",
                    extra={"fields": {"company": company, "error": str(exc)}},
                )
                continue
            for item in (data or [])[:400]:
                url = _safe_url(item.get("hostedUrl"))
                if not isinstance(item, dict) or not url or not item.get("text"):
                    continue
                categories = item.get("categories") or {}
                location = str(categories.get("location") or "")
                description = "\n\n".join(
                    filter(
                        None,
                        [
                            item.get("descriptionPlain"),
                            *[html_to_text(lst.get("content")) for lst in item.get("lists") or []],
                            item.get("additionalPlain"),
                        ],
                    )
                )
                jobs.append(
                    NormalizedJob(
                        provider=self.key,
                        external_id=f"{company}:{item.get('id')}"[:200],
                        title=str(item["text"])[:300],
                        company=company.replace("-", " ").title()[:200],
                        url=url,
                        apply_url=_safe_url(item.get("applyUrl")) or url,
                        source_name=f"{self.source_name} · {company}",
                        location=location[:300],
                        remote_type=remote_type_from(item.get("workplaceType"), location),
                        employment_type=employment_type_from(categories.get("commitment")),
                        description=description[:20000],
                        tags=[str(categories.get("team") or "")[:60]]
                        if categories.get("team")
                        else [],
                        posted_at=_dt(item.get("createdAt")),
                    )
                )
        return jobs


class Ashby:
    key = "ashby"
    source_name = "Ashby"
    supports_query = False
    min_interval_minutes = 360

    def enabled(self, settings: Settings) -> bool:
        return bool(self.boards(settings))

    @staticmethod
    def boards(settings: Settings) -> list[str]:
        return [b for b in settings.csv(settings.ashby_boards) if BOARD_ID.match(b)][:20]

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        jobs = []
        for board in self.boards(settings):
            try:
                data = _get_json(
                    client,
                    f"https://api.ashbyhq.com/posting-api/job-board/{board}",
                    params={"includeCompensation": "true"},
                )
            except ProviderError as exc:
                logger.info(
                    "ashby board skipped", extra={"fields": {"board": board, "error": str(exc)}}
                )
                continue
            for item in (data or {}).get("jobs", [])[:400]:
                url = _safe_url(item.get("jobUrl"))
                if not url or not item.get("title") or item.get("isListed") is False:
                    continue
                location = str(item.get("location") or "")
                jobs.append(
                    NormalizedJob(
                        provider=self.key,
                        external_id=f"{board}:{item.get('id')}"[:200],
                        title=str(item["title"]).strip()[:300],
                        company=board.replace("-", " ").title()[:200],
                        url=url,
                        apply_url=_safe_url(item.get("applyUrl")) or url,
                        source_name=f"{self.source_name} · {board}",
                        location=location[:300],
                        remote_type="remote"
                        if item.get("isRemote")
                        else remote_type_from(item.get("workplaceType"), location),
                        employment_type=employment_type_from(item.get("employmentType")),
                        description=(
                            item.get("descriptionPlain")
                            or html_to_text(item.get("descriptionHtml"))
                        )[:20000],
                        tags=[str(item.get("department") or "")[:60]]
                        if item.get("department")
                        else [],
                        posted_at=_dt(item.get("publishedAt")),
                    )
                )
        return jobs


class Adzuna:
    key = "adzuna"
    source_name = "Adzuna"
    supports_query = True
    min_interval_minutes = 120

    def enabled(self, settings: Settings) -> bool:
        return bool(
            settings.adzuna_app_id
            and settings.adzuna_app_key
            and re.match(r"^[a-z]{2}$", settings.adzuna_country)
        )

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        params: dict[str, Any] = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "what": query.keywords,
            "results_per_page": 50,
            "content-type": "application/json",
        }
        if query.location:
            params["where"] = query.location
        page = max(1, min(query.page, 10))
        url = f"https://api.adzuna.com/v1/api/jobs/{settings.adzuna_country}/search/{page}"
        data = _get_json(client, url, params=params)
        jobs = []
        for item in (data or {}).get("results", [])[:100]:
            link = _safe_url(item.get("redirect_url"))
            if not link or not item.get("title"):
                continue
            location = str((item.get("location") or {}).get("display_name") or "")
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("id") or link)[:200],
                    title=html_to_text(item["title"], 300),
                    company=str((item.get("company") or {}).get("display_name") or "Unknown")[:200],
                    url=link,
                    apply_url=link,
                    source_name=self.source_name,
                    location=location[:300],
                    remote_type=remote_type_from(item.get("title"), item.get("description")),
                    employment_type=employment_type_from(item.get("contract_time")),
                    description=html_to_text(item.get("description")),
                    salary_min=_num(item.get("salary_min")),
                    salary_max=_num(item.get("salary_max")),
                    salary_period="year" if _num(item.get("salary_min")) else None,
                    posted_at=_dt(item.get("created")),
                )
            )
        return jobs


class Jooble:
    key = "jooble"
    source_name = "Jooble"
    supports_query = True
    min_interval_minutes = 120

    def enabled(self, settings: Settings) -> bool:
        return bool(re.match(r"^[A-Za-z0-9-]{10,80}$", settings.jooble_api_key or ""))

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        try:
            response = client.post(
                f"https://jooble.org/api/{settings.jooble_api_key}",
                json={
                    "keywords": query.keywords,
                    "location": query.location or "",
                    "page": str(query.page),
                },
            )
        except httpx.HTTPError as exc:
            raise ProviderError(type(exc).__name__) from exc
        if response.status_code != 200:
            raise ProviderError(f"HTTP {response.status_code}")
        jobs = []
        for item in (response.json() or {}).get("jobs", [])[:100]:
            url = _safe_url(item.get("link"))
            if not url or not item.get("title"):
                continue
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("id") or url)[:200],
                    title=html_to_text(item["title"], 300),
                    company=str(item.get("company") or "Unknown")[:200],
                    url=url,
                    apply_url=url,
                    source_name=self.source_name,
                    location=str(item.get("location") or "")[:300],
                    remote_type=remote_type_from(
                        item.get("title"), item.get("location"), item.get("type")
                    ),
                    employment_type=employment_type_from(item.get("type")),
                    description=html_to_text(item.get("snippet")),
                    posted_at=_dt(item.get("updated")),
                )
            )
        return jobs


class Remotive:
    """Opt-in only: Remotive's terms forbid showing listings in exchange for sign-ups."""

    key = "remotive"
    source_name = "Remotive"
    supports_query = True
    min_interval_minutes = 360  # ≤ 4 requests a day per query, as their notice asks

    def enabled(self, settings: Settings) -> bool:
        return True

    def fetch(
        self, client: httpx.Client, query: JobQuery, settings: Settings
    ) -> list[NormalizedJob]:
        data = _get_json(
            client,
            "https://remotive.com/api/remote-jobs",
            params={"search": query.keywords, "limit": 100},
        )
        jobs = []
        for item in (data or {}).get("jobs", [])[:100]:
            url = _safe_url(item.get("url"))
            if not url or not item.get("title"):
                continue
            jobs.append(
                NormalizedJob(
                    provider=self.key,
                    external_id=str(item.get("id") or url)[:200],
                    title=str(item["title"])[:300],
                    company=str(item.get("company_name") or "Unknown")[:200],
                    url=url,
                    apply_url=url,
                    source_name=self.source_name,
                    location=str(item.get("candidate_required_location") or "Remote")[:300],
                    remote_type="remote",
                    employment_type=employment_type_from(item.get("job_type")),
                    description=html_to_text(item.get("description")),
                    tags=[str(t)[:60] for t in (item.get("tags") or [])][:15],
                    posted_at=_dt(item.get("publication_date")),
                )
            )
        return jobs


ALL_PROVIDERS: dict[str, JobProvider] = {
    p.key: p
    for p in (
        Arbeitnow(),
        Himalayas(),
        Jobicy(),
        RemoteOK(),
        Greenhouse(),
        Lever(),
        Ashby(),
        Adzuna(),
        Jooble(),
        Remotive(),
    )
}


def enabled_providers(settings: Settings) -> list[JobProvider]:
    wanted = settings.csv(settings.job_providers)
    return [
        ALL_PROVIDERS[k]
        for k in wanted
        if k in ALL_PROVIDERS and ALL_PROVIDERS[k].enabled(settings)
    ]
