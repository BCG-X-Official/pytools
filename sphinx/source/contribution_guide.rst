.. _contribution-guide:

Development Guidelines
======================

Setup
-----

Python environment
~~~~~~~~~~~~~~~~~~
*pytools* uses `uv <https://docs.astral.sh/uv/>`__ to manage the environment, the
dependencies and the package build. Install uv, then run the following command in the
repository root to create the ``.venv`` environment with *pytools* installed in editable
mode, together with the development dependencies (pytest, pre-commit):

.. code-block:: sh

  uv sync

Run commands in this environment with ``uv run``, e.g., ``uv run pytest``. To also
install the dependencies of the documentation build or of the notebooks, add
``--group docs`` or ``--group notebooks``. The dependency groups are defined in
``pyproject.toml``.


Pre-commit hooks
~~~~~~~~~~~~~~~~
This project uses a number of pre-commit hooks such as ruff (linting, import sorting and
formatting) and mypy to enforce uniform coding standards in all commits. Before
committing code, please run

.. code-block:: sh

  uv run pre-commit install

You can use ``pre-commit run`` to manually run the pre-commit hooks from the command
line.


Pytest
~~~~~~
Run ``pytest tests/`` from the pytools root folder or use the PyCharm test runner. To
measure coverage, use ``pytest --cov=src/pytools tests/``. Note that the code coverage
reports are also generated in the Azure Pipelines (see CI/CD section).

Note that you will need to set the PYTHONPATH to the ``src/`` directory by
running ``export PYTHONPATH=./src/`` from the repository root.


Git Guidelines
--------------

For commits to GitHub, phrase commit comments as the completion of the sentence *This
commit will …*, e.g.

.. code-block:: RST

  add method foo to class Bar

but not

.. code-block:: RST

  added method foo to class Bar


Documentation
-------------

This section provides a general guide to the documentation of *pytools*, including
docstrings, Sphinx, the README and tutorial notebooks.

Docstrings
~~~~~~~~~~

The API documentation is generated from docstrings in the source code. Before writing
your own, take some time to study the existing code documentation and emulate the same
style. Describe not only what the code does, but also why, including the rationale for
any design choices that may not be obvious. Provide examples wherever this helps
explain usage patterns.

- A docstring is mandatory for all of the following entities in the source code,
  except when they are protected/private (i.e. the name starts with a leading `_`
  character):

  - modules

  - classes

  - functions/methods

  - properties

  - attributes

- Docstrings are not necessary for non-public methods, but you should have a comment
  that describes what the method does.

- Docstrings must use *reStructuredText* syntax, the default syntax for Sphinx.

- Write docstrings for functions and methods in the imperative style, e.g.,

  .. code-block:: python

      def fit():
      """Fit the model."""

  but not

  .. code-block:: python

      def fit():
      """This is a function that fits the model."""

  which is too wordy and not imperative.


- Write docstrings for modules, classes, modules, and attributes starting with a
  descriptive phrase (as you would expect in a dictionary entry). Be concise and avoid
  unnecessary or redundant phrases.
  For example:

  .. code-block:: python

      class Inspector:
          """
          Explains the inner workings of a predictive model using the SHAP approach.

          The inspector offers the following analyses:

          - ...
          - ...

  but not

  .. code-block:: python

      class Inspector:
          """
          This is a class that provides the functionality to inspect models
          ...

  as this is too verbose, and explains the class in terms of its name which does not add
  any information.

- Properties should be documented as if they were attributes, not as methods, e.g.,

  .. code-block:: python

      @property
      def children(self) -> Foo:
          """The child nodes of the tree."""
          pass

  but not

  .. code-block:: python

      @property
      def foo(self) -> Foo:
          """:return: the foo object"""
          pass

- Start full sentences and phrases with a capitalised word and end each sentence with
  punctuation, e.g.,

  .. code-block:: python

    """Fit the model."""

  but not

  .. code-block:: python

    """fit the model"""


- For multi-line docstrings, insert a line break after the leading triple quote and before
  the trailing triple quote, e.g.,

  .. code-block:: python

    def fit():
        """
        Fit the model.

        Use the underlying estimator's ``fit`` method
        to fit the model using the given training sample.

        :param sample: training sample
        """

  but not

  .. code-block:: python

    def fit():
        """Fit the model.

        Use the underlying estimator's ``fit`` method
        to fit the model using the given training sample.

        :param sample: training sample"""

- For method arguments, return value, and class parameters, one must hint the type using
  the typing module. Do not specify the parameter types in the docstrings, e.g.,

  .. code-block:: python

    def f(x: int) -> float:
      """
      Do something.

      :param x: input value
      :return: output value
      """

  but not

  .. code-block:: python

    def f(x: int) -> float:
      """
      Do something.

      :param int x: input value
      :return float: output value
      """


Sphinx Build
~~~~~~~~~~~~

Documentation for *pytools* is built using `sphinx <https://www.sphinx-doc.org/en/master/>`_.
The documentation build has a number of key dependencies, which are defined in the
``docs`` dependency group of ``pyproject.toml``, specifically:

- ``sphinx``
- ``pydata-sphinx-theme``
- ``nbsphinx``
- ``sphinx-autodoc-typehints``

To generate the Sphinx documentation locally, run in the repository root

.. code-block:: sh

    uv run --group docs python sphinx/make.py html

By default this will clean any previous build. The generated Sphinx
documentation for *pytools* can then be found at ``sphinx/build/html``.

Documentation versioning is managed via the release process - see the section on
building and releasing *pytools* below.

The ``sphinx`` folder in the root directory contains the following:

- a ``make.py`` script for executing the documentation build via python

- a ``source`` directory containing predefined .rst files for the documentation build
  and other required elements (see below for more details)

- a ``base`` folder which contains

  * the ``make_base.py`` and ``conf_base.py`` scripts with nearly all configuration for
    ``make.py`` and ``conf.py``
  * ``_static`` directory, containing logos, icons, javascript and css used for
    *pytools* and other packages documentation builds
  * ``_templates`` directory, containing *autodoc* templates used in generating and
    formatting the modules and classes for the API documentation


The ``sphinx/source`` folder contains:

- a ``conf.py`` script that is the
  `build configuration file <https://www.sphinx-doc.org/en/master/usage/configuration.html>`_
  needed to customize the input and output behavior of the Sphinx documentation build
  (see below for further details)

- the essential ``.rst`` files used for the documentation build, which are:

  * ``index.rst``: definition of the high-level documentation structure which mainly
    references the other ``.rst`` files in this directory

  * ``contribution_guide.rst``: detailed information on building and releasing
    *pytools*.

  * ``faqs.rst``: contains guidance on bug reports/feature requests, how to contribute
    and answers to frequently asked questions including small code snippets

  * ``api_landing.rst``: for placing any API landing page preamble for documentation
    as needed. This information will appear on the API landing page in the
    documentation build after the short description in ``src/pytools/__init__.py``. This file
    is included in the documentation build via the ``custom-module-template.rst``

- ``_static`` contains additional material used in the documentation build, in this
  case, logos and icons


The two key scripts are ``make.py`` and ``conf.py``. The base configuration for the
these scripts can be found in `pytools/sphinx <https://github.com/BCG-X-Official/pytools/tree/3.1.x/sphinx/base>`_.
The reason for this is to minimise code given the standardization of the documentation
build across multiple packages

**make.py**: All base configuration comes from ``pytools/sphinx/base/make_base.py`` and
this script includes defined commands for key steps in the documentation build. Briefly,
the key steps for the documentation build are:

- **Clean**: remove the existing documentation build

- **FetchPkgVersions**: fetch the available package versions with documentation

- **ApiDoc**: generate API documentation from sources

- **Html**: run Sphinx build to generate HTMl documentation

The two other commands are **Help** and **PrepareDocsDeployment**, the latter of which
is covered below under *Building and releasing pytools*.

**conf.py**: All base configuration comes from ``pytools/sphinx/base/conf_base.py``. This
`build configuration file <https://www.sphinx-doc.org/en/master/usage/configuration.html>`_
is a requirement of Sphinx and is needed to customize the input and output behavior of
the documentation build. In particular, this file highlights key extensions needed in
the build process, of which some key ones are as follows:

- `intersphinx <https://www.sphinx-doc.org/en/master/usage/extensions/intersphinx.html>`_
  (external links to other documentations built with Sphinx: matplotlib, numpy, ...)

- `viewcode <https://www.sphinx-doc.org/en/master/usage/extensions/viewcode.html>`_
  to include source code in the documentation, and links to the source code from the objects documentation

- `imgmath <https://www.sphinx-doc.org/en/master/usage/extensions/math.html>`_
  to render math expressions in doc strings. Note that a local latex installation is
  required (e.g., `MiKTeX <https://miktex.org/>`_ for Windows)


README
~~~~~~

The README file for the repo is .rst format instead of the perhaps more traditional
markdown format. The reason for this is the ``README.rst`` is included as the quick start
guide in the documentation build. This helped minimize code duplication. However,
there are a few key points to be aware of:

The README has links to logos and icons located in the ``sphinx/source/_static`` folder.
To ensure these links are correct when the documentation is built, they are altered and then the
contents of the ``README.rst`` is incorporated into the ``getting_started.rst`` which is generated
during the build and can be found in ``sphinx/source/getting_started``.


Package builds
--------------

*pytools* is built and published with `uv <https://docs.astral.sh/uv/>`__, using the
``uv_build`` build backend. All package metadata, dependencies and tool configuration
is in ``pyproject.toml``. *pytools* is published to PyPI only; there are no conda
packages.

To test with the oldest and the newest dependency versions that ``pyproject.toml``
allows, as the CI pipeline does:

.. code-block:: sh

    uv run --python 3.12 --resolution lowest-direct --isolated pytest
    uv run --python 3.14 --resolution highest --isolated pytest

Versioning
~~~~~~~~~~

*pytools* version numbering follows the `semantic versioning <https://semver.org/>`_
approach, with the pattern ``MAJOR.MINOR.PATCH``.
The version is declared in two places, which must be equal: ``version`` in
``pyproject.toml``, which is what the build backend uses, and the ``__version__``
string in ``src/pytools/__init__.py``, which is available at runtime. Always bump both.
The script ``scripts/check_version.py``, the unit tests and the pipeline verify that
they agree, and also check the built distributions and the name of the release tag:

.. code-block:: sh

    uv run --no-project --with packaging python scripts/check_version.py --dist dist


Publishing to PyPI
~~~~~~~~~~~~~~~~~~

The CI pipeline builds and publishes the package as part of the release process (see
below). To build and publish manually, use the following commands:

.. code-block:: sh

    uv build
    uv run --no-project --with packaging python scripts/check_version.py --dist dist
    uv publish

Please note the following:

*   Because the PyPI package index is immutable, it is recommended to do a test
    upload to `PyPI test <https://test.pypi.org/>`__ first. Ensure all metadata presents
    correctly before proceeding to proper publishing. The command to publish to test is

    .. code-block:: sh

        uv publish --publish-url https://test.pypi.org/legacy/

*   ``uv publish`` needs a PyPI API token, given by the ``UV_PUBLISH_TOKEN``
    environment variable.
*   The short description displayed in the top gray band on the PyPI page for the
    package is the ``description`` in ``pyproject.toml``.
*   Build output will be stored in the ``dist/`` directory.

Azure DevOps CI/CD
------------------

This project uses `Azure DevOps <https://dev.azure.com/>`_ for CI/CD pipelines.
The pipelines are defined in the ``azure-pipelines.yml`` file. They run on pushes to
the baseline branch (e.g., ``3.1.x``), on pull requests targeting it, nightly on the
baseline branch, and when a release tag is pushed (see below).
The pipeline is divided into the following stages:

* **code_quality_checks**: run all pre-commit hooks (ruff, mypy, etc.) on the entire
  code base.
* **test_and_build**: run the unit tests with Python 3.12 and the lowest allowed
  dependency versions, and with Python 3.13 and 3.14 and the highest allowed versions;
  then build the wheel and the sdist, check that all versions agree, and smoke-test
  the wheel. For a release tag, it first checks that the tag matches the version.
* **release**: for release tags only, publish the release, see the release process
  below for more detail.
* **docs**: for release tags (and manual runs), build the documentation and, for
  release tags, publish it to GitHub Pages.

Release process
~~~~~~~~~~~~~~~

Releases are made by pushing a *release tag* on the baseline branch (e.g., ``3.1.x``).
The tag is named exactly like the version, without a prefix, e.g., ``3.1.0`` or
``3.1rc0``. There are no ``dev/`` or ``release/`` branches. Only repository admins can
create release tags.

The release process has the following key steps:

- Open a pull request into the baseline branch which sets the version number in both
  ``pyproject.toml`` and ``src/pytools/__init__.py``, with a format that conforms to
  semantic versioning, and which completes ``RELEASE_NOTES.rst``. The pipeline runs
  all tests and build checks on the PR but does not publish anything; the build
  artifacts (the wheel and sdist) are only attached to the pipeline run. At this stage,
  it is recommended that the package build is checked using
  `PyPI test <https://test.pypi.org/>`__ to ensure all metadata presents correctly.
  This is important as package versions in PyPI proper are immutable. Once everything
  passes and looks okay, squash-merge the PR.
- An admin tags the merge commit on the baseline branch and pushes the tag:

  .. code-block:: sh

      git tag <version> <commit>
      git push origin <version>

  Push only the tag; do not create a GitHub release in the web UI, because the pipeline
  creates it. This triggers the release pipeline, which

  * checks that the tag equals the version in ``pyproject.toml`` and
    ``src/pytools/__init__.py``, and that the tagged commit is on the baseline branch
  * runs all tests and builds the wheel and sdist from the tagged commit
  * waits for approval, if approvers are configured for the ``pytools-release``
    environment in Azure DevOps
  * uploads the wheel and the sdist to PyPI using ``uv publish``
  * creates a release on GitHub for the new version, with the wheel and sdist
    attached; please check the `documentation
    <https://docs.github.com/en/free-pro-team@latest/github/administering-a-repository/releasing-projects-on-github>`__
    for details. The release title and description can be edited afterwards
  * publishes the documentation to GitHub Pages

- If the pipeline fails before the upload to PyPI, an admin can delete the tag, the
  problem can be fixed in a PR, and the fixed commit tagged again. If it fails after
  the upload, the version cannot be reused: fix the problem in a PR and release a new
  version.
- Remove any test versions from PyPI test.

There is no post-release version bump and no back-merge; the baseline branch keeps the
released version until the next release PR changes it.

The ``3.0.x`` branch and older branches still use the previous process with
``dev/<version>`` and ``release/<version>`` branches.
