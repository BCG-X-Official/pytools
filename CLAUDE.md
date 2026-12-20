# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`pytools` (PyPI dist name `gamma-pytools`) is BCG GAMMA's library of general ML and visualisation utilities: API development tools, expression building/rendering, fitting, joblib-based parallelisation, a lean MVC framework for visualisations (matplotlib / HTML / text), and more. It supports Python >=3.12 and is a dependency of other Facet projects. Source is in `src/pytools/`, tests in `test/test/` (`test/test/pytools/` for the library, plus `test_version.py`, `test_docs.py` (the `DocValidator`), `test_doc_links.py` (an offline, nitpicky Sphinx build of all public docstrings, in which every cross-reference must resolve) and `test_doc_raises.py` (every exception raised explicitly by a public function or method needs a `:raises:` field; `AssertionError` and `NotImplementedError` are exempt)), and build helper scripts in `scripts/`. Sphinx is in the `test` dependency group for these tests.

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
ruff check src test scripts       # lint (select = ALL, minus rules that conflict with other rules)
ruff format src test scripts      # formatter, line length 88
mypy --config-file pyproject.toml src/ test/ sphinx/ scripts/   # strict mode
```

mypy checks against the real types of the third-party dependencies: the mypy hook installs them through `additional_dependencies` in `.pre-commit-config.yaml`, with the same ranges as `pyproject.toml` (keep both in step), plus `sphinx`, `ipython` and the stub packages `pandas-stubs`, `scipy-stubs` and `types-docutils`, since pandas, scipy and docutils ship no inline types. `ignore_missing_imports` in `[[tool.mypy.overrides]]` is only for packages with no types at all (`joblib`, `google.colab`), so a dependency missing from the hook fails the check instead of silently becoming `Any`. A mypy run outside pre-commit only gives the same result in an environment with all of these installed.

Build and version check (`uv_build` backend):

```sh
uv build                                                        # wheel + sdist into dist/
uv run --no-project --with packaging python scripts/check_version.py --dist dist
```

Docs: `uv run --group docs python sphinx/make.py html` (delegates to `sphinx/base/make_base.py`).

`sphinx/base/` (`conf_base.py`, `make_base.py`, `_static`, `_templates`) is the shared docs build used by pytools, sklearndf and facet. pytools is the only source: `../sklearndf` and `../facet` download these files from GitHub at build time (their `sphinx/base/` is gitignored) from the pytools branch named by `BRANCH` in their `sphinx/make.py`, so a change merged to that branch reaches them at their next docs build. Their current release lines (sklearndf 2.4, facet 2.2) set `BRANCH = "2.1.x"`, so changes merged to `3.1.x` do not reach them yet; `sphinx/base` on `3.1.x` requires pytools >= 3.1 (`_check_pytools_version` in `conf_base.py`), so they switch `BRANCH` to `3.1.x` only in the releases that support pytools 3.1 (sklearndf 2.5, facet 2.3; check their `sphinx/make.py` for the current value). Keep `conf_base.py` valid for all three, e.g. facet has a `sphinx/source/_static` folder and the others do not. The docs build fails on Sphinx configuration errors, such as `intersphinx_mapping` entries that share a target URI.

## Architecture

### Public/private module pattern and `__all__`

This is the central convention of the codebase. Each subpackage (`api`, `data`, `expression`, `viz`, ...) implements everything in private underscore-prefixed modules (e.g. `_aliases.py`, `_matplot.py`). Each private module declares `__all__ = [...]` near the top, listing every public class, function and type alias it defines, and the package's `__init__.py` does `from ._x import *`. Helpers that are needed in the module but not exported get a leading underscore.

Nothing is checked at import time. `validate__all__declarations` in `pytools.api` (`src/pytools/api/_all.py`) checks the convention, and `test/test/pytools/test_all.py` runs it on the whole package:

- `validate__all__declarations(pytools)` reports, for every module at once, public definitions missing from `__all__`, names listed but not defined or listed twice, global constants (anything other than a class, function or `TypeAliasType`, including class instances, which therefore need not be listed either), plain type expressions such as `int | None` or `tuple[T, T]`, definitions imported from other modules, and type aliases exported under a name other than their own. Exceptions are granted by fully qualified name through the `allow_global_constants` / `allow_imported_definitions` keywords in the test call, never in the module. The helper fails on exceptions that are no longer needed.

**Annotations in the docs.** Annotation-only imports (ruff `TC003`) are declared in `if TYPE_CHECKING:` blocks, so annotations only resolve at runtime if those blocks were executed when the module was imported. `pytools._type_checking.install_type_checking_hook(*packages)` is an import hook that compiles the modules of the given packages from source with the test of every `if TYPE_CHECKING:` statement replaced by `True` (setting `typing.TYPE_CHECKING` globally breaks third-party packages, e.g. pandas; the hook never touches it, nor the loaders of other packages, and bypasses the bytecode cache); it must be installed before the first import of those modules. **Rule for pytools and every project that uses the hook:** import the flag only as `from typing import TYPE_CHECKING` (no alias, not from `typing_extensions`, never `typing.TYPE_CHECKING`) and use it only as `if TYPE_CHECKING:` (bare name, at any level, no `elif`, no `not`, no other expression); an `else:` branch is allowed (e.g. a runtime fallback for an optional package) and does not run under the hook, as for a type checker; the hook rejects any other use in a hooked module with a `SyntaxError` listing all violations when the module is imported. `ResolveTypeVariables` fails if annotations of pytools, a hooked package or the package of the documented class cannot be resolved: for a hooked package with the original error (e.g. a `NameError`), and for pytools or the documented package, if the hook is installed only for other packages, with a `TypeError` naming the hook; if no hook is installed at all (e.g. a `conf_base.py` from 3.0.x), it only logs a warning once per package and leaves the annotations as they are. `sphinx/base/conf_base.py` installs it for pytools and the documented project, so the docs build resolves all annotations itself. There is no separate annotation validator: the docs build runs with `-W --keep-going` (`sphinx/base/make_base.py`) and `nitpicky = True` (`sphinx/base/conf_base.py`), so any annotation that Sphinx or `ResolveTypeVariables` cannot resolve, and any cross-reference in a docstring or `.rst` page that does not resolve, fails CI. Refer to removed APIs and to packages outside the intersphinx mapping as ``` ``literals`` ```, e.g. in the release notes. Once sklearndf and facet download the shared base from `3.1.x` (see above), they must therefore build without Sphinx warnings.

**Type aliases.** A type alias is declared with the `type` statement: `type Pair[T] = tuple[T, T]`, and recursive aliases need no quotes, `type JsonLike = str | list[JsonLike] | None`. Such an alias (a `typing.TypeAliasType`) belongs to its defining module, can be specialised (`Pair[int]`), is not expanded by `get_type_hints`, and is documented by `DocumentTypeAliases` (as a `py:type` entry that shows the type parameters) and linked natively by sphinx-autodoc-typehints; both find it by its `__module__` and `__name__` (`pytools.api.is_type_alias_type`, `get_public_alias_name`, `get_public_aliases`). A public name declared with `type` counts as a definition that must be listed in `__all__`, so a module-internal alias needs a leading underscore. Type aliases must be declared with the `type` statement, in pytools and in dependent projects: `is_type_alias_type` recognises only `typing.TypeAliasType` (the `type` statement or a direct call), not third-party implementations of `TypeAliasType`.

**Generics.** Generic classes and functions use type parameter lists (PEP 695): `class Matrix[T_Number: np.number[Any]](HasExpressionRepr)`, `def as_tuple[T](...)`, `def fit(self, ...) -> Self`; there are no module-level `TypeVar`s in `src`. Ruff (`UP040`, `UP046`, `UP047`) enforces this. A class's type parameters are neither globals nor class attributes, so `get_type_hints` cannot resolve them in the string annotations of its methods (modules with `from __future__ import annotations`); `ResolveTypeVariables` adds `__type_params__` (with the class body names) to the local namespace for this (`_get_original_signature` in `sphinx/util/_util.py`). `test_typing.py` (variance tests) and `test_sphinx.py` (one test) deliberately keep a few classic `TypeVar`/`Generic` declarations (with declared variance, which type parameter lists infer instead), as dependent projects still use them; they carry `noqa: UP046`.

**Import style.** `__init__.py` files contain only star imports from private modules or packages in the same folder (`from ._x import *`), and star imports are used nowhere else. Other files may use relative imports for modules in the same folder (`from ._x import y`, `from .x import y`); imports of parent packages and of other packages are absolute (`from pytools.api import inheritdoc`). Ruff's `TID252` bans the parent-relative imports; `test/test/pytools/test_import_style.py` enforces the rest.

### Subpackages

- `api` — decorators (`@subsdoc`, `@inheritdoc`, `@appenddoc`, ...), runtime validation helpers, the `__all__` and annotation validators, type alias lookup, and the docstring validator.
- `expression` — composable expression objects (atomic/composite/operator) with pluggable formatters (`formatter/`) and `repr/`.
- `viz` — MVC framework: drawers/styles render the same model as matplotlib, HTML, notebook or plain text; `viz/dendrogram` builds on it.
- `data` — linkage trees, matrices, simulated classification/regression data, taxonomy.
- `fit`, `parallelization`, `asyncio`, `http`, `meta`, `repr`, `text`, `typing`, `sphinx` — smaller utility modules; `sphinx` holds the Sphinx extensions/callbacks used for docs builds across Facet projects.

### Dependencies and build

Package metadata, runtime dependency ranges (`dependencies`) and the dev/test/docs dependency groups (`[dependency-groups]`) are in the `[project]` table of `pyproject.toml` (PEP 621); the build backend is `uv_build` (module `pytools` in `src/`). The lower bound of every runtime dependency must be the oldest release that supports Python 3.12 and works with the others, because CI installs exactly those lower bounds (`--resolution lowest-direct`); the newest releases the bounds allow are tested with `--resolution highest`. `uv.lock` is deliberately not committed (gitignored), so that CI always tests the newest allowed dependencies. pytools introspects types with the `typing` stdlib only (`get_origin`, `get_args`, `__parameters__`, `__orig_bases__`); the private helpers shared by `pytools.typing` and the Sphinx extensions are in `pytools.typing._introspection`.

**Version.** The version is declared twice: `version` in `pyproject.toml` (the only one `uv_build` reads) and the string literal `__version__` in `src/pytools/__init__.py` (read at runtime and by `sphinx/base`). They must be equal and `__version__` must stay a plain string literal. `scripts/check_version.py` compares both, optionally also with the metadata of the built wheel and sdist (`--dist`) and with a release tag name (`--tag`); `test/test/test_version.py` runs the same check in the unit tests, and the CI workflow runs it after `uv build` and in `release-check`. Bump both together.

**No conda, tox or `make.py`.** pytools does not build conda packages, and `condabuild/`, `tox.ini`, `environment.yml`, `dev-setup.sh` and the former `make.py` (with its `FACET_V_*` environment variables) are gone; everything is configured in `pyproject.toml` and run through uv.

### CI and releasing

CI/CD runs on **GitHub Actions** (it replaced Azure Pipelines for the 3.1 line; `3.0.x` and older still build on Azure from their own `azure-pipelines.yml`). `.github/workflows/facet-ci.yml` is a reusable workflow (`on: workflow_call`) for pytools, sklearndf and facet; `.github/workflows/ci.yml` is pytools' caller. It runs on pushes to `3.1.x`, on PRs targeting it, on pushes of release tags (`3.[1-9]*`, `[4-9]*`), nightly and manually (the last two only from the default branch, which must be `3.1.x`). Jobs: `pre-commit`, `test` (matrix: Python 3.12 with the lowest dependencies, 3.13 and 3.14 with the highest; `uv run pytest`, `uv build`, `scripts/check_version.py --dist dist`, smoke import of the wheel; for tags also `--tag`), `docs` (build merged with the `github-pages` history), `release-check` (version checks and `uv publish --dry-run`), the aggregate `ci-passed`, and, for release tags only, `publish` and `deploy-docs`. Only the last two have `contents: write`. The branch ruleset requires the single check `ci / ci-passed`. The specification, including the inputs, the requirements for a calling repository and the repository settings, is the "GitHub Actions CI/CD" section of `sphinx/source/contribution_guide.rst`; keep the two in sync. Changes to `facet-ci.yml` affect sklearndf and facet once they call it, so keep its inputs backward compatible. `scripts/check_version.py` takes the package from `[tool.uv.build-backend] module-name`, so the other projects use an identical copy. All actions are pinned to commit SHAs (with the version in a comment), which Dependabot updates (`.github/dependabot.yml`, read from the default branch only); uv itself is pinned by `UV_VERSION`. The tag trigger in `ci.yml` (`3.[1-9]*`, `[4-9]*`) must match the admin-only tag ruleset. The PyPI token is a secret of the `pypi` environment only, never a repository secret, and `ci.yml` passes no secrets. `deploy-docs` merges the docs with `github-pages` at deploy time. For a release tag, docs are only deployed after `publish`, i.e. with the `publish` input true; they are never deployed for an unpublished release. The one exception is a manual run of the baseline branch with the `redeploy-docs` option (`gh workflow run ci.yml --ref 3.1.x -f redeploy-docs=true`): the `redeploy-check` job re-deploys the docs of the current release after fixes outside the package (`sphinx/source`, `sphinx/base`, release notes, notebooks, the `docs` dependency group), and refuses if the version has no release tag or GitHub release, or if `src/` or the `[project]`, `[build-system]` or `[tool.uv]` tables of `pyproject.toml` changed since the tag. Docstring fixes change the package and wait for the next release.

**Releases are made by tags.** A release tag is named exactly like the version, with no prefix (e.g. `3.1.0`, `3.1rc0`) and is created on a commit of `3.1.x`. Pushing the tag triggers the workflow; the `publish` job (in the GitHub environment `pypi`, which holds the secret `PYPI_API_TOKEN` and may require a reviewer's approval) uploads the wheel and sdist, which `test` built from the tagged commit, to PyPI via `uv publish`, and creates the GitHub release with the artifacts; `deploy-docs` then pushes the docs to `github-pages`. `release-check` refuses tags whose commit is not an ancestor of `3.1.x`. Nothing is published by branch or PR builds. **Only repository admins can create release tags:** the GitHub tag ruleset `release tags 3.1+ [admins only]` (repo settings > Rules) restricts creating, moving and deleting tags `3.1*` and newer to the Admin role. It deliberately does not cover older tags, because the `3.0.x` pipeline still creates its tags itself through the `github-release` service connection.

Release process (full description in `sphinx/source/contribution_guide.rst`):

1. Open a PR into `3.1.x` that bumps `__version__` in `src/pytools/__init__.py` and `version` in `pyproject.toml` (the tests and the workflow check that they agree) and completes `RELEASE_NOTES.rst`. Wait for the workflow to pass. Optionally test-upload the built package to TestPyPI first, since PyPI versions are immutable. Squash-merge the PR.
2. An admin creates the tag on the merge commit on `3.1.x` and pushes it: `git tag <version> <commit> && git push origin <version>`. **Push only the tag; do not create a GitHub release in the web UI**, because the workflow creates the release, with generated release notes. Publishing is irreversible; always confirm before tagging.
3. Watch the workflow run of the tag, and approve the `publish` job if the `pypi` environment requires a reviewer. If the run fails before the PyPI upload, an admin can delete the tag, fix the problem in a PR and tag again; if it fails after the upload, re-run the failed jobs: `publish` skips the files already on PyPI and only attaches the artifacts to an existing GitHub release. A version whose PyPI upload is broken is burnt (PyPI versions are immutable); the fix then needs a new version.

`3.1.x` carries the released version until the next release PR changes it.

On `3.0.x` and older branches, releases are made with their own Azure pipeline and its `dev/<version>` -> `release/<version>` procedure (see the `CLAUDE.md` of those branches).

`3.1.x` is a protected branch: merging requires an approval (or admin override).

**Merging PRs.** PRs into the baseline branch are **squash-merged**, so the PR title and description become the commit message: write the description as a self-contained summary of the change, not as a guide to the individual commits. Merged PR branches are deleted automatically.

Branch rules (GitHub rulesets, repo settings > Rules) for the `*.*.x` baseline branches (and the legacy `develop`). The rules for everyone are split in two rulesets that differ only in the required status check:

- `>= 3.1.x [all]` (all `*.*.x` except `3.0.x`, `2.*.x`, `1.*.x`, i.e. `3.1.x` and later) and `< 3.1.x [all]` (`develop`, `1.*.x`, `2.*.x`, `3.0.x`) apply to everyone, admins included, with no bypass: changes only via PR, **squash-merge only**, required check `ci / ci-passed` (GitHub Actions) or `BCG-Gamma.pytools` (Azure) respectively, **all review threads resolved** (this includes Copilot's comments; resolve or fix each one before merging, admins cannot skip this), no force-push or deletion, plus CodeQL, secret scanning and Copilot review. License compliance is not enforced by a repo ruleset; it is to be managed at the organization level (target policy: only licenses not stricter than Apache-2.0, e.g. MIT and BSD but no GPL/LGPL/MPL). Nobody pushes directly to `3.0.x`.
- `*.*.x [admin exceptions]` adds only 1 approving review and linear history (no code-owner review; resolved review threads are required by the `[all]` rulesets, not here). The repository Admin role is exempt from this ruleset (bypass mode "exempt", so the merge button works without a separate bypass step), so repo admins can merge without approval; maintainers and non-admin org owners are not exempt. the `[all]` rulesets still apply to admins, so merges remain PR-only and squash-only.
- `< 3.1.x [all]` exists only so that the older branches can keep building on Azure; remove it once they get no more builds.
- `release/*` branches have separate rulesets (no force-push for anyone, no approvals required, merge commits allowed). Only the `3.0.x` line and older still use release branches.
- `release tags 3.1+ [admins only]` is a tag ruleset: only the Admin role may create, move or delete tags `3.1*` to `9*` (see above).

**Catching up from a previous minor or major version.** Fixes land on the older baseline branch first (e.g. `3.0.x`) and must then be carried forward into the newer one (e.g. `3.1.x`). Do this with a real **merge commit**, not a squash or cherry-picks: a squash merge records no link to the older branch, so the same commits show up as missing again at the next catch-up and the conflict resolutions are repeated. Squash-only rules make this a repo-admin task, because a merge commit is blocked by the rulesets above. Procedure (done for `3.0.x` -> `3.1.x`, PR #397):

1. Create a branch from the newer baseline, merge the older one into it, resolve conflicts, run the tests, push, and open a PR into the newer baseline: `git fetch origin`, `git switch -c merge/3.0.x-into-3.1.x origin/3.1.x`, `git merge origin/3.0.x`. Delete `.github/workflows/placeholder.yml` if the merge brings it in: it exists on `3.0.x` only, so that CodeQL's default setup has a workflow to scan there. Wait until all required checks pass.
2. Back up the two rulesets that apply to the newer baseline, `>= 3.1.x [all]` and `*.*.x [admin exceptions]` (`gh api repos/BCG-X-Official/pytools/rulesets/<id>`; ids from `gh api repos/BCG-X-Official/pytools/rulesets`), so that they can be restored exactly.
3. Temporarily relax **both** rulesets: add `merge` to `allowed_merge_methods` of the `pull_request` rule in `>= 3.1.x [all]` and in `*.*.x [admin exceptions]`, and remove the `required_linear_history` rule from `*.*.x [admin exceptions]`. This combination is the one that worked; with the allowed methods relaxed but linear history still required, GitHub rejects the merge with "Merge commits are not allowed on this repository", and a bypass actor on the `[all]` ruleset does not help (that was `*.*.x [all]`, before it was split) (the changes were not tested individually beyond that, so keep all three). No bypass actor is needed.
4. Merge as a repo admin with a merge commit: `gh pr merge <PR> --merge --admin`.
5. **Restore both rulesets immediately** from the backup (`gh api -X PUT .../rulesets/<id> --input <file>`, with only `name`, `target`, `enforcement`, `conditions`, `rules` and `bypass_actors` in the file) and check with `gh api repos/BCG-X-Official/pytools/rules/branches/<branch>` that the rules are back to squash-only with linear history. While the rules are relaxed, nobody should merge anything else into a `*.*.x` branch.
6. Check that the older branch is now an ancestor of the newer one. Fetch first, because `origin/*` are local remote-tracking refs and the server-side PR merge does not refresh them, so without it the check compares the pre-merge tips and fails: `git fetch origin`, then `git merge-base --is-ancestor origin/3.0.x origin/3.1.x`. The PR branch is deleted automatically.

Take the route above only for catch-up merges. Ordinary PRs into any baseline branch stay squash-merged.

## Conventions

- Docstrings use Sphinx/reST (`:param x:`, `:return:`), and cross-reference via `:class:`/`:func:` roles; the API docs are generated from them.
- Release notes are in `RELEASE_NOTES.rst`.
- Issues are managed on GitHub (`BCG-X-Official/pytools`), not in Jira: create and refer to issues there, e.g. with `gh issue create --repo BCG-X-Official/pytools --body-file ...`. Use `--body-file` and avoid writing `#<number>` for anything that is not a real issue or PR of the repository, since GitHub turns it into a link.
