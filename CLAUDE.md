# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`pytools` (PyPI dist name `gamma-pytools`) is BCG GAMMA's library of general ML and visualisation utilities: API development tools, expression building/rendering, fitting, joblib-based parallelisation, a lean MVC framework for visualisations (matplotlib / HTML / text), and more. It supports Python >=3.12 and is a dependency of other Facet projects. Source is in `src/pytools/`, tests in `test/test/pytools/`.

## Commands

The project is managed with [uv](https://docs.astral.sh/uv/) (install it once, e.g. `brew install uv`); there is no conda environment, flit or tox. `uv` creates `.venv`, installs `pytools` in editable mode plus the `dev` dependency group (pytest, pytest-cov, pre-commit), and re-syncs automatically on `uv run`:

```sh
uv sync                  # create/update .venv with the dev group
uv run pre-commit install
uv sync --group docs     # additionally the docs build dependencies (or --group notebooks)
```

Tests (pytest config is in `pyproject.toml`; `testpaths = test/test/`):

```sh
uv run pytest                                              # all tests
uv run pytest test/test/pytools/test_api.py                # one file
uv run pytest test/test/pytools/test_api.py::test_name -s  # one test
uv run --python 3.12 --resolution lowest-direct --isolated pytest   # oldest supported dependencies
```

Lint / format / type check. **Run these through pre-commit**, which uses the pinned hook versions from `.pre-commit-config.yaml` and its own isolated environments; a ruff/mypy from elsewhere may differ from the pinned versions:

```sh
pre-commit run --all-files            # all hooks: ruff-check, ruff-format, file checks, mypy
pre-commit run mypy --all-files       # a single hook by id (ruff-check, ruff-format, mypy, ...)
pre-commit run --files path/a.py ...  # all hooks, only for the given files
```

The hooks wrap these tools; invoke them directly only if pre-commit is unavailable (config is in `pyproject.toml`):

```sh
ruff check src test       # lint (select = ALL, minus rules that conflict with other rules)
ruff format src test      # formatter, line length 88
mypy --config-file pyproject.toml src/ test/ sphinx/   # strict mode
```

Build and version check (`uv_build` backend):

```sh
uv build                                                        # wheel + sdist into dist/
uv run --no-project --with packaging python scripts/check_version.py --dist dist
```

Docs: `uv run --group docs python sphinx/make.py html` (delegates to `sphinx/base/make_base.py`).

`sphinx/base/` (`conf_base.py`, `make_base.py`, `_static`, `_templates`) is the shared docs build used by pytools, sklearndf and facet. pytools is the only source: `../sklearndf` and `../facet` download these files from GitHub at build time (their `sphinx/base/` is gitignored) from the pytools branch named by `BRANCH` in their `sphinx/make.py`, currently `3.0.x`, so a change merged there reaches them automatically at their next docs build. Keep `conf_base.py` valid for all three, e.g. facet has a `sphinx/source/_static` folder and the others do not. The docs build fails on Sphinx configuration errors, such as `intersphinx_mapping` entries that share a target URI.

## Architecture

### Public/private module pattern and `__all__`

This is the central convention of the codebase. Each subpackage (`api`, `data`, `expression`, `viz`, ...) implements everything in private underscore-prefixed modules (e.g. `_aliases.py`, `_matplot.py`). Each private module declares `__all__ = [...]` near the top, listing every public class, function and type alias it defines, and the package's `__init__.py` does `from ._x import *`. Helpers that are needed in the module but not exported get a leading underscore.

Nothing is checked at import time. Two helpers in `pytools.api` (`src/pytools/api/_all.py`) check the convention, and `test/test/pytools/test_all.py` runs them on the whole package:

- `validate__all__declarations(pytools)` reports, for every module at once, public definitions missing from `__all__`, names listed but not defined or listed twice, global constants (anything other than a class, function or `TypeAliasType`, including class instances, which therefore need not be listed either), plain type expressions such as `int | None` or `tuple[T, T]`, definitions imported from other modules, and type aliases exported under a name other than their own. Exceptions are granted by fully qualified name through the `allow_global_constants` / `allow_imported_definitions` keywords in the test call, never in the module. The helper fails on exceptions that are no longer needed.
- `validate_annotations(pytools)` runs `typing.get_type_hints` on every exported class (including its methods, properties and nested classes) and function, so annotations must resolve at runtime. This is why ruff's `TC003` is ignored and annotation-only imports stay out of `if TYPE_CHECKING:` blocks. The Sphinx docs build resolves forward references at the same point, through `UpdateForwardReferences`.

**Type aliases.** A type alias is declared with the `type` statement: `type Pair[T] = tuple[T, T]`, and recursive aliases need no quotes, `type JsonLike = str | list[JsonLike] | None`. Such an alias (a `typing.TypeAliasType`) belongs to its defining module, can be specialised (`Pair[int]`), is not expanded by `get_type_hints`, and is documented by `DocumentTypeAliases` and linked by `format_type_alias`, both of which find it by its `__module__` and `__name__` (`pytools.api.is_type_alias_type`, `get_public_alias_name`, `get_public_aliases`). A public name declared with `type` counts as a definition that must be listed in `__all__`, so a module-internal alias needs a leading underscore. pytools does not depend on `typing_extensions`; `is_type_alias_type` recognises `typing_extensions.TypeAliasType` aliases only if that package happens to be installed, for projects that still use it.

**Generics.** Generic classes and functions use type parameter lists (PEP 695): `class Matrix[T_Number: np.number[Any]](HasExpressionRepr)`, `def as_tuple[T](...)`, `def fit(self, ...) -> Self`; there are no module-level `TypeVar`s in `src`. Ruff (`UP040`, `UP046`, `UP047`) enforces this. A class's type parameters are neither globals nor class attributes, so `get_type_hints` cannot resolve them in the string annotations of its methods (modules with `from __future__ import annotations`); `validate_annotations` and `update_forward_references` add `__type_params__` to the local namespace for this (`_class_namespace`, `_with_type_params` in `api/_aliases.py`). `test_typing.py` and `test_sphinx.py` deliberately keep classic `TypeVar`/`Generic` declarations (with declared variance, which type parameter lists infer instead), as dependent projects still use them; they are exempt from `UP046`/`UP047`. `make.py` and `sphinx/**` are linted with ruff target `py311`, since sklearndf and facet also run them and still support Python 3.11; do not use 3.12-only features there.

**Import style.** `__init__.py` files contain only star imports from private modules or packages in the same folder (`from ._x import *`), and star imports are used nowhere else. Other files may use relative imports for modules in the same folder (`from ._x import y`, `from .x import y`); imports of parent packages and of other packages are absolute (`from pytools.api import inheritdoc`). Ruff's `TID252` bans the parent-relative imports; `test/test/pytools/test_import_style.py` enforces the rest.

### Subpackages

- `api` — decorators (`@subsdoc`, `@inheritdoc`, `@appenddoc`, ...), runtime validation helpers, the `__all__` and annotation validators, type alias lookup, and the docstring validator.
- `expression` — composable expression objects (atomic/composite/operator) with pluggable formatters (`formatter/`) and `repr/`.
- `viz` — MVC framework: drawers/styles render the same model as matplotlib, HTML, notebook or plain text; `viz/dendrogram` builds on it.
- `data` — linkage trees, matrices, simulated classification/regression data, taxonomy.
- `fit`, `parallelization`, `asyncio`, `http`, `meta`, `repr`, `text`, `typing`, `sphinx` — smaller utility modules; `sphinx` holds the Sphinx extensions/callbacks used for docs builds across Facet projects.

### Dependencies and build

Package metadata, runtime dependency ranges (`dependencies`) and the dev/test/docs dependency groups (`[dependency-groups]`) are in the `[project]` table of `pyproject.toml` (PEP 621); the build backend is `uv_build` (module `pytools` in `src/`). The lower bound of every runtime dependency must be the oldest release that supports Python 3.12 and works with the others, because CI installs exactly those lower bounds (`--resolution lowest-direct`); the newest releases the bounds allow are tested with `--resolution highest`. `uv.lock` is deliberately not committed (gitignored), so that CI always tests the newest allowed dependencies. `typing_inspect` is being phased out in favour of the `typing` stdlib (`get_origin`, `get_args`) as part of Python 3.14 support.

**Version.** The version is declared twice: `version` in `pyproject.toml` (the only one `uv_build` reads) and the string literal `__version__` in `src/pytools/__init__.py` (read at runtime and by `sphinx/base`). They must be equal and `__version__` must stay a plain string literal. `scripts/check_version.py` compares both, optionally also with the metadata of the built wheel and sdist (`--dist`) and with the version in a `dev/` or `release/` branch name (`--branch`); `test/test/test_version.py` runs the same check in the unit tests, and the pipeline runs it after `uv build`, before the release and before publishing. Bump both together.

**`make.py` and `condabuild`.** pytools no longer builds conda packages, and `make.py` (with its `FACET_V_*` environment variable machinery) is no longer used to build pytools; `condabuild/`, `tox.ini`, `environment.yml` and `dev-setup.sh` are gone. `make.py` remains in the repository only because the sklearndf and facet pipelines check out pytools and import it (`from make import run_make`, `ToxBuilder`); do not change its interface for them, and remove it once they no longer need it.

### CI and releasing

`azure-pipelines.yml` runs on pushes to `3.1.x` and `release/*`, on PRs targeting either, and nightly on `3.1.x`; a push to a `dev/*` branch alone does not trigger it. Every run executes the stages `code_quality_checks` (pre-commit), `test_and_build` (a matrix of Python 3.12 with the lowest dependencies and Python 3.13 and 3.14 with the highest dependencies: `uv run pytest`, then `uv build`, `scripts/check_version.py --dist dist` and a smoke import of the wheel; the 3.14 job publishes the coverage and the `dist` artifact), and, on `dev/*` and `release/*` branches, `check_release` (`scripts/check_version.py --branch`) and `Release`. uv is installed with `pip install uv`.

Publishing (PyPI via `uv publish` with the `pypi_pytools_uploads` token, GitHub release, docs to github-pages) happens only for builds of a `release/*` branch, i.e. after the `dev/<version>` PR is merged, never during the PR build itself. The only branch prefixes the pipeline recognises are `dev/` and `release/`; the `develop` branch is legacy.

Release process (full description in `sphinx/source/contribution_guide.rst`; releases 3.0.0 to 3.0.2 followed it):

1. Bump `__version__` in `src/pytools/__init__.py` and `version` in `pyproject.toml` (the tests and the pipeline check that they agree) and add the release notes to `RELEASE_NOTES.rst` on the baseline branch (`3.1.x`).
2. Create `dev/<version>` from the baseline branch, and `release/<version>` from the **tag of the previous release** (e.g. `release/3.0.3` from tag `3.0.2`). The pipeline checks that the package version matches the `dev/` or `release/` branch suffix; a pipeline run on the freshly created `release/<version>` fails this check until the dev PR is merged.
3. Open a PR `dev/<version>` -> `release/<version>` (not into the baseline branch) and wait for the full pipeline. Optionally test-upload the pip package to TestPyPI first, since PyPI versions are immutable.
4. Merge the PR with a **merge commit**, never a squash. This triggers the release stage: tag, GitHub release with artifacts, and upload to PyPI. This is irreversible; always confirm before merging.
5. Merge `release/<version>` back into the baseline branch via a PR, which is **squash-merged** because `3.0.x` allows no other merge method (see below), then bump the version there towards the next release.

`3.1.x` is a protected branch: merging requires an approval (or admin override).

**Merging PRs.** PRs into the baseline branch are **squash-merged**, so the PR title and description become the commit message: write the description as a self-contained summary of the change, not as a guide to the individual commits. The only exception is the release: the `dev/<version>` -> `release/<version>` PR is merged with a merge commit (step 4 above). Merged PR branches are deleted automatically.

Branch rules (GitHub rulesets, repo settings > Rules) for `3.0.x` and other `*.*.x` branches (and the legacy `develop`):

- `*.*.x [all]` applies to everyone, admins included, with no bypass: changes only via PR, **squash-merge only**, required check `BCG-Gamma.pytools`, **all review threads resolved** (this includes Copilot's comments; resolve or fix each one before merging, admins cannot skip this), no force-push or deletion, plus CodeQL, secret scanning and Copilot review. License compliance is not enforced by a repo ruleset; it is to be managed at the organization level (target policy: only licenses not stricter than Apache-2.0, e.g. MIT and BSD but no GPL/LGPL/MPL). Nobody pushes directly to `3.0.x`.
- `*.*.x [admin exceptions]` adds only 1 approving review and linear history (no code-owner review; resolved review threads are required by `*.*.x [all]`, not here). The repository Admin role is exempt from this ruleset (bypass mode "exempt", so the merge button works without a separate bypass step), so repo admins can merge without approval; maintainers and non-admin org owners are not exempt. `*.*.x [all]` still applies to admins, so merges remain PR-only and squash-only.
- `release/*` branches have separate rulesets (no force-push for anyone, no approvals required, merge commits allowed), which is why step 4 can use a merge commit.

**Catching up from a previous minor or major version.** Fixes land on the older baseline branch first (e.g. `3.0.x`) and must then be carried forward into the newer one (e.g. `3.1.x`). Do this with a real **merge commit**, not a squash or cherry-picks: a squash merge records no link to the older branch, so the same commits show up as missing again at the next catch-up and the conflict resolutions are repeated. Squash-only rules make this a repo-admin task, because a merge commit is blocked by the rulesets above. Procedure (done for `3.0.x` -> `3.1.x`, PR #397):

1. Create a branch from the newer baseline, merge the older one into it, resolve conflicts, run the tests, push, and open a PR into the newer baseline: `git fetch origin`, `git switch -c merge/3.0.x-into-3.1.x origin/3.1.x`, `git merge origin/3.0.x`. Wait until all required checks pass.
2. Back up both `*.*.x` rulesets (`gh api repos/BCG-X-Official/pytools/rulesets/<id>`; ids from `gh api repos/BCG-X-Official/pytools/rulesets`), so that they can be restored exactly.
3. Temporarily relax **both** rulesets: add `merge` to `allowed_merge_methods` of the `pull_request` rule in `*.*.x [all]` and in `*.*.x [admin exceptions]`, and remove the `required_linear_history` rule from `*.*.x [admin exceptions]`. This combination is the one that worked; with the allowed methods relaxed but linear history still required, GitHub rejects the merge with "Merge commits are not allowed on this repository", and a bypass actor on `*.*.x [all]` does not help (the changes were not tested individually beyond that, so keep all three). No bypass actor is needed.
4. Merge as a repo admin with a merge commit: `gh pr merge <PR> --merge --admin`.
5. **Restore both rulesets immediately** from the backup (`gh api -X PUT .../rulesets/<id> --input <file>`, with only `name`, `target`, `enforcement`, `conditions`, `rules` and `bypass_actors` in the file) and check with `gh api repos/BCG-X-Official/pytools/rules/branches/<branch>` that the rules are back to squash-only with linear history. While the rules are relaxed, nobody should merge anything else into a `*.*.x` branch.
6. Check that the older branch is now an ancestor of the newer one. Fetch first, because `origin/*` are local remote-tracking refs and the server-side PR merge does not refresh them, so without it the check compares the pre-merge tips and fails: `git fetch origin`, then `git merge-base --is-ancestor origin/3.0.x origin/3.1.x`. The PR branch is deleted automatically.

Take the route above only for catch-up merges. Ordinary PRs into any baseline branch stay squash-merged.

## Conventions

- Docstrings use Sphinx/reST (`:param x:`, `:return:`), and cross-reference via `:class:`/`:func:` roles; the API docs are generated from them.
- Release notes are in `RELEASE_NOTES.rst`.
- Issues are managed on GitHub (`BCG-X-Official/pytools`), not in Jira: create and refer to issues there, e.g. with `gh issue create --repo BCG-X-Official/pytools --body-file ...`. Use `--body-file` and avoid writing `#<number>` for anything that is not a real issue or PR of the repository, since GitHub turns it into a link.
