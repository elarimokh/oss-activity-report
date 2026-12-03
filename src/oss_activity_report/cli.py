"""Command-line interface for OSS Activity Report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


API_ROOT = "https://api.github.com"
USER_AGENT = "oss-activity-report/0.1.0"
MAX_SEARCH_PAGES = 10
PAGE_SIZE = 100


class ReportError(Exception):
    """An expected error that can be shown without a traceback."""


class GitHubClient:
    """Read public repository data from GitHub's REST API."""

    def __init__(self, token: str | None = None) -> None:
        self.token = token

    def get(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        url = f"{API_ROOT}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"

        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=20) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 404:
                raise ReportError("Repository or API resource not found.") from error
            try:
                payload = json.load(error)
                message = payload.get("message", "unknown API error")
            except (ValueError, AttributeError):
                message = str(error.reason)
            if error.code == 429 or "rate limit" in message.casefold():
                reset = error.headers.get("X-RateLimit-Reset")
                detail = "GitHub API rate limit reached."
                if reset:
                    detail += f" Try again after Unix time {reset}."
                detail += " Set GITHUB_TOKEN for a higher limit."
                raise ReportError(detail) from error
            raise ReportError(f"GitHub API returned HTTP {error.code}: {message}") from error
        except (URLError, TimeoutError) as error:
            raise ReportError(f"Could not reach GitHub: {error}") from error
        except json.JSONDecodeError as error:
            raise ReportError("GitHub returned an unreadable response.") from error


def parse_repository(value: str) -> tuple[str, str]:
    pieces = value.strip("/").split("/")
    if len(pieces) != 2 or not all(pieces):
        raise argparse.ArgumentTypeError("repository must be written as owner/name")
    return pieces[0], pieces[1]


def fetch_recent_merged_prs(
    client: GitHubClient,
    owner: str,
    repository: str,
    since: str,
) -> dict[str, Any]:
    qualifier = f"repo:{owner}/{repository} type:pr is:merged merged:>={since}"
    base_params = {"q": qualifier, "per_page": PAGE_SIZE}
    first_page = client.get("/search/issues", {**base_params, "page": 1})
    total_count = int(first_page.get("total_count", 0))
    fetched_items = list(first_page.get("items", []))
    pages_needed = min((total_count + PAGE_SIZE - 1) // PAGE_SIZE, MAX_SEARCH_PAGES)

    for page in range(2, pages_needed + 1):
        result = client.get("/search/issues", {**base_params, "page": page})
        fetched_items.extend(result.get("items", []))

    owner_login = owner.casefold()
    non_owner_authors: set[str] = set()
    for item in fetched_items:
        user = item.get("user")
        login = user.get("login") if isinstance(user, dict) else None
        if login and login.casefold() != owner_login:
            non_owner_authors.add(login.casefold())

    return {
        "total_merged_pull_requests": total_count,
        "unique_non_owner_pr_authors_in_fetched_results": len(non_owner_authors),
        "fetched_pull_requests": len(fetched_items),
        "search_result_at_cap": total_count >= MAX_SEARCH_PAGES * PAGE_SIZE,
        "author_count_note": (
            "Non-owner PR authors are a proxy, not a verified count of external contributors."
        ),
    }


def build_report(client: GitHubClient, owner: str, repository: str) -> dict[str, Any]:
    encoded_owner = quote(owner, safe="")
    encoded_repository = quote(repository, safe="")
    metadata = client.get(f"/repos/{encoded_owner}/{encoded_repository}")

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=365)
    pr_activity = fetch_recent_merged_prs(
        client, owner, repository, start_date.isoformat()
    )

    license_data = metadata.get("license") or {}
    return {
        "report_date_utc": today.isoformat(),
        "repository": metadata.get("full_name", f"{owner}/{repository}"),
        "description": metadata.get("description"),
        "html_url": metadata.get("html_url"),
        "created_at": metadata.get("created_at"),
        "license_spdx_id": license_data.get("spdx_id"),
        "stars": metadata.get("stargazers_count"),
        "forks": metadata.get("forks_count"),
        "open_issues_and_pull_requests": metadata.get("open_issues_count"),
        "last_push_at": metadata.get("pushed_at"),
        "merged_pull_requests_last_365_days": pr_activity,
        "sources": [
            f"{API_ROOT}/repos/{owner}/{repository}",
            f"{API_ROOT}/search/issues?{urlencode({'q': f'repo:{owner}/{repository} type:pr is:merged merged:>={start_date.isoformat()}'})}",
        ],
        "limitations": [
            "A GitHub snapshot does not measure package downloads or dependent projects.",
            "Non-owner PR authors are not necessarily external contributors.",
            "GitHub Search caps matching results at 1,000 items; a result at the cap may be truncated.",
            "Counts change over time and should be checked against their source.",
        ],
    }


def markdown_report(report: dict[str, Any]) -> str:
    pr = report["merged_pull_requests_last_365_days"]
    description = report.get("description") or "No description provided."
    license_id = report.get("license_spdx_id") or "Not detected"
    url = report.get("html_url") or ""
    cap_note = (
        " (search result is at GitHub's 1,000-item cap and may be truncated)"
        if pr["search_result_at_cap"]
        else ""
    )

    lines = [
        f"# Activity snapshot: {report['repository']}",
        "",
        f"- Report date (UTC): {report['report_date_utc']}",
        f"- Repository: {url}",
        f"- Description: {description}",
        f"- Created: {report.get('created_at') or 'Unknown'}",
        f"- License reported by GitHub: {license_id}",
        f"- Stars: {report.get('stars', 0)}",
        f"- Forks: {report.get('forks', 0)}",
        f"- Open issues and pull requests: {report.get('open_issues_and_pull_requests', 0)}",
        f"- Last push: {report.get('last_push_at') or 'Unknown'}",
        f"- Merged pull requests in the previous 365 days: {pr['total_merged_pull_requests']}{cap_note}",
        "- Unique non-owner PR authors in fetched results: "
        f"{pr['unique_non_owner_pr_authors_in_fetched_results']}",
        "",
        "## Notes",
        "",
        "Non-owner PR authors are only a proxy for outside contributors; GitHub's public API "
        "does not establish whether each author is an external contributor or maintainer.",
        "This snapshot excludes package downloads and dependent-project counts. Verify any "
        "figures against the linked sources before using them in an application.",
        "",
        "Sources:",
        *[f"- {source}" for source in report["sources"]],
        "",
    ]
    return "\n".join(lines)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oss-activity-report",
        description="Create a transparent snapshot of public GitHub repository activity.",
    )
    parser.add_argument("repository", help="GitHub repository in owner/name form")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="report format (default: markdown)",
    )
    parser.add_argument("--output", type=Path, help="write the report to this path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        owner, repository = parse_repository(args.repository)
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))

    client = GitHubClient(os.environ.get("GITHUB_TOKEN"))
    try:
        report = build_report(client, owner, repository)
    except ReportError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    content = (
        json.dumps(report, indent=2, ensure_ascii=False)
        if args.format == "json"
        else markdown_report(report)
    )
    if args.output:
        try:
            args.output.write_text(
                content + ("\n" if not content.endswith("\n") else ""),
                encoding="utf-8",
            )
        except OSError as error:
            print(f"error: could not write {args.output}: {error}", file=sys.stderr)
            return 1
    else:
        print(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
