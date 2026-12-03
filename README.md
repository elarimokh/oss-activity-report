# OSS Activity Report

`oss-activity-report` creates a dated snapshot of public GitHub activity for a
repository. It is a small, dependency-free Python CLI for maintainers who want
to review and document the public signals they can verify.

The report includes repository metadata and merged pull-request activity in
the 365 days before the report date. It does not decide whether a project or
maintainer qualifies for any program.

## Project status

This is a new project. It has no established download, adoption, or contributor
history yet.

## Requirements

- Python 3.10 or newer
- Optional: a GitHub personal access token in `GITHUB_TOKEN` for higher API
  rate limits

The token is read from the environment and sent only to `api.github.com`. The
tool does not write to GitHub, store credentials, or send report data anywhere.

## Install

From a checkout of this repository:

```sh
python -m pip install .
```

Or run it without installing:

```sh
python -m oss_activity_report owner/repository
```

## Usage

```sh
oss-activity-report pallets/click
oss-activity-report pallets/click --format json --output click-report.json
```

The default Markdown report prints to the terminal. Pass `--output` to save a
report to a file. The JSON format is intended for further analysis.

Set a token before running if you hit the unauthenticated GitHub API limit:

```sh
# macOS or Linux
export GITHUB_TOKEN="your-token"

# PowerShell
$env:GITHUB_TOKEN = "your-token"
```

Use a fine-grained token with public repository read access only. The tool
does not need write permissions.

## What the counts mean

- **Stars, forks, open issues, and last push** come from the repository metadata
  returned by GitHub's public REST API.
- **Merged pull requests in the last 365 days** is GitHub's search result count
  for merged pull requests in that date window. GitHub search caps a result set
  at 1,000 items; the report flags results at that cap because they may be
  truncated.
- **Unique non-owner pull-request authors** counts distinct PR author accounts
  other than the repository owner's account among the fetched matching PRs.
  This is only a proxy: it cannot determine whether an author is an outside
  contributor, a maintainer, or a collaborator.

These figures are snapshots, not independent audit results. They can change,
and they do not include package downloads, dependent repositories, private
usage, or all forms of contribution. Verify important figures against their
underlying source before using them in an application or report.

## Contributing

Issues and pull requests are welcome. Please include the repository and the
report date when reporting a discrepancy. Keep changes focused on accurate,
clearly attributed public data.

## License

MIT. See [LICENSE](LICENSE).
