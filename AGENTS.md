# Repository guide for coding agents

## Layout
- `Solved/` contains accepted solutions.
- `Not_Solved_Backlog/` contains backlog attempts and unsolved work.
- `scripts/kattis_sync.py` is the generator used by CI checks.
- `data/problems.json`, `README.md`, `docs/*.md`, and `assets/telemetry-*.svg` are generated artifacts.
- `dashboard/` has dashboard assets and UI files.
- `docs/` has generated documentation pages.
- `assets/` has generated SVG telemetry files.
- `templates/` has starter templates for solutions.

## Generated files
- Do not hand-edit `README.md`, `docs/*.md`, `assets/telemetry-*.svg`, or `data/problems.json`.
- Regenerate them with `python3 scripts/kattis_sync.py --offline`.

## Verification
- Run `python3 -m unittest discover -s tests -v`.
- Run `python3 scripts/kattis_sync.py --check --offline`.

## Branch and PR workflow
- Branch from `origin/master`.
- Commit to your feature branch and open a PR to `master`.
- Do not push to `master` and do not merge directly from local work.

## Legacy note
- `build.py` is a legacy generator that needs Kattis credentials.
- `build.py` is not part of CI for this repository.
