# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`pytools` (PyPI/conda dist name `gamma-pytools`) is BCG GAMMA's library of general ML and visualisation utilities: API development tools, expression building/rendering, fitting, joblib-based parallelisation, a lean MVC framework for visualisations (matplotlib / HTML / text), and more. It supports Python >=3.12 and is a dependency of other Facet projects. Source is in `src/pytools/`, tests in `test/test/pytools/`.

## Commands

Set up the dev environment (conda env `pytools-develop` + pre-commit hooks):

```sh
./dev-setup.sh        # conda env create -f environment.yml; pre-commit install
```

Tests (pytest config lives in `tox.ini`; `testpaths = test/test/`):

```sh
pytest                                              # all tests
pytest test/test/pytools/test_api.py                # one file
pytest test/test/pytools/test_api.py::test_name -s  # one test
```

Lint / format / type check. **Run these through pre-commit**, which uses the pinned hook versions from `.pre-commit-config.yaml` and its own isolated environments; the `pytools-develop` conda env does not necessarily contain `mypy`, and a ruff/mypy from elsewhere may differ from the pinned versions:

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

Build (wrapper around rattler-build / tox that exports the `pyproject.toml` dependency matrices as `FACET_V_*` env vars):

```sh
./make.py pytools conda default      # build-system: conda|tox; dependencies: default|min|max
```

Docs: `sphinx/make.py` (delegates to `sphinx/base/make_base.py`).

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

Runtime dependency ranges are in `pyproject.toml` (`[tool.flit.metadata]`); `[build.matrix.min|max]` define the oldest/newest supported dependency sets used by `make.py` for CI matrix builds. Build backend is flit. `typing_inspect` is being phased out in favour of the `typing` stdlib (`get_origin`, `get_args`) as part of Python 3.14 support.

**Dependency versions and `FACET_V_*` variables.** `make.py` is shared by pytools, sklearndf and facet (the others delegate to this file through a sibling `../pytools` checkout). It reads the run dependencies from `requires` (the `default` build) and from `[build.matrix.min]` / `[build.matrix.max]`, and exports each package as environment variable `FACET_V_<PACKAGE>`: the package name is upper-cased and every non-word character becomes `_` (`typing_inspect` -> `FACET_V_TYPING_INSPECT`, `matplotlib` -> `FACET_V_MATPLOTLIB`; `python` comes from `requires-python`). `condabuild/recipe.yaml` (rattler-build; `condabuild/meta.yaml` is deprecated) and `tox.ini` take every runtime dependency version from these variables (`${{ env.get('FACET_V_...') }}` in the recipe) and never hard-code one; only build tools (flit, pip) and test tools (pytest) are literals, and optional packages are guarded with `env.exists(...)`. Rules enforced by `make.py`: `requires` lists each package once as `name specifier` with no environment markers (an entry such as `pkg >=1; python_version >= '3.14'` fails every build with "invalid version spec"), must not contain `python`, and every `requires` entry needs a value in both the min and the max matrix. To add or change a runtime dependency, update `requires`, both matrices, `environment.yml` and the `run` section of `condabuild/recipe.yaml` together; a dependency missing from the recipe is silently missing from the conda package.

### CI and releasing

`azure-pipelines.yml` runs on pushes to `3.1.x` and `release/*`, on PRs targeting either, and nightly on `3.1.x`; a push to a `dev/*` branch alone does not trigger it. The full build matrix (min/default/max dependencies on Python 3.12/3.13/3.14, conda and tox) runs for PRs from `dev/*` or `release/*` branches and for the nightly build, so config problems can first show up on a `dev/*` PR. Other PRs run only a three-job essential subset, and only if build config files (`pyproject.toml`, `tox.ini`, `make.py`, ...) changed. The build tool versions installed by the tox jobs (`tox`, `flit`) must work on the newest Python in the matrix. Whenever the `flit` command line is installed with pip, also pin `flit_core>=2,<4` (as in `[build-system]` of `pyproject.toml`): `flit` itself does not limit `flit_core`, and flit_core 4 rejects the `[tool.flit.metadata]` table, so `flit install` and `flit publish` fail.

Publishing (anaconda.org, PyPI, GitHub release, docs to github-pages) happens only for builds of a `release/*` branch, i.e. after the `dev/<version>` PR is merged, never during the PR build itself. The only branch prefixes the pipeline recognises are `dev/` and `release/`; the `develop` branch is legacy.

Release process (full description in `sphinx/source/contribution_guide.rst`; releases 3.0.0 to 3.0.2 followed it):

1. Bump `__version__` in `src/pytools/__init__.py` and add the release notes to `RELEASE_NOTES.rst` on the baseline branch (`3.1.x`).
2. Create `dev/<version>` from the baseline branch, and `release/<version>` from the **tag of the previous release** (e.g. `release/3.0.3` from tag `3.0.2`). The pipeline checks that the package version matches the `dev/` or `release/` branch suffix; a pipeline run on the freshly created `release/<version>` fails this check until the dev PR is merged.
3. Open a PR `dev/<version>` -> `release/<version>` (not into the baseline branch) and wait for the full pipeline. Optionally test-upload the pip package to TestPyPI first, since PyPI versions are immutable.
4. Merge the PR with a **merge commit**, never a squash. This triggers the release stage: tag, GitHub release with artifacts, and upload to anaconda.org (`bcgx`) and PyPI. This is irreversible; always confirm before merging.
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
