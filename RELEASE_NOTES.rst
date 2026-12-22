Release Notes
=============

.. |mypy| replace:: :external+mypy:doc:`mypy <index>`
.. |nbsp| unicode:: 0xA0
   :trim:

*pytools* 3.1
-------------

*pytools* 3.1 requires Python |nbsp| 3.12 or later and drops support for
Python |nbsp| 3.10 and 3.11. It uses the type system of current Python versions:
generic classes and functions are declared with type parameter lists (:pep:`695`),
and exported type aliases are declared with the ``type`` statement, so that they can
be specialised and are documented under their own names. *pytools* no longer depends
on ``typing_extensions`` or ``typing_inspect``.

Some API changes break existing calls: boolean flags, and all parameters of
:func:`.sim_data` except ``n``, are now keyword-only; several functions raise a
:class:`TypeError` instead of a :class:`ValueError` for arguments of the wrong type;
and class ``AllTracker`` is removed in favour of the extended
:func:`.validate__all__declarations`. The Sphinx extensions in :mod:`pytools.sphinx`,
which *sklearndf* and *facet* also use, now resolve all annotations, and the
documentation build fails on any cross-reference that does not resolve.

*pytools* is now released on PyPI only, no longer as a conda package, and is built
with `uv <https://docs.astral.sh/uv/>`__ and GitHub Actions.

*pytools* 3.1.0
~~~~~~~~~~~~~~~

- API: drop support for Python 3.10 and 3.11; *pytools* now requires Python |nbsp| 3.12
  or later
- BUILD: the minimum dependency build now uses Python |nbsp| 3.12
- BUILD: enable ruff rule ``TC003``: imports used only in annotations are now declared
  in ``if TYPE_CHECKING:`` blocks. The Sphinx build (``sphinx/base/conf_base.py``)
  still resolves all type hints at runtime, by executing
  these blocks for *pytools* only (import hook in ``pytools._type_checking``), not for
  third-party packages
- BUILD: *pytools* is no longer released as a conda package, only on PyPI; the
  ``make.py`` build script, which wrapped conda and tox builds, is removed
- BUILD: replace flit, tox, conda and ``environment.yml`` with
  `uv <https://docs.astral.sh/uv/>`__: the package metadata moves to the ``[project]``
  table of ``pyproject.toml`` (PEP |nbsp| 621) and the build backend is ``uv_build``.
  Set up the development environment with ``uv sync``, run the tests with
  ``uv run pytest``, build with ``uv build`` and publish with ``uv publish``. The
  CI pipeline tests the lowest and the highest dependency versions that
  ``pyproject.toml`` allows using ``uv``'s ``lowest-direct`` and ``highest``
  resolutions, instead of the ``[build.matrix.min|max]`` tables, which are removed
- BUILD: raise the declared lower bounds of :mod:`pandas` to |nbsp| 2.1.1 and of
  :mod:`scipy` to |nbsp| 1.11.2 (the first releases with Python |nbsp| 3.12 wheels), which
  the minimum dependency build already used
- BUILD: add ``scripts/check_version.py`` and a unit test, which verify that
  ``__version__`` in ``src/pytools/__init__.py`` matches the version in
  ``pyproject.toml``, the built distributions and the name of the release tag
- BUILD: the version selector of the documentation, which is shared with *sklearndf*
  and *facet*, works again with current releases of Sphinx and of
  *pydata-sphinx-theme*: the script that adds it no longer requires jQuery, which
  Sphinx no longer loads, and also finds the header of *pydata-sphinx-theme*
  |nbsp| 0.13 and later. External links open in a new tab again. From a page below
  the documentation root, the selector now opens the selected version's start page
  instead of a path relative to the current page
- BUILD: releases are now made by pushing a tag named after the version (e.g.,
  ``3.1.0``) on the ``3.1.x`` branch, which only repository admins can create. This
  replaces the ``dev/<version>`` and ``release/<version>`` branches, the merge into
  ``release/<version>`` and the back-merge; see the contribution guide
- BUILD: move the CI/CD from Azure Pipelines to GitHub Actions, as a reusable workflow
  that *sklearndf* and *facet* can share, specified in the contribution guide; it also
  publishes releases (to PyPI, as GitHub releases and to GitHub Pages)
- BUILD: the ``docs`` job of the reusable CI workflow installs a pinned release of
  pandoc, which ``nbsphinx`` needs to convert the Markdown cells of the notebooks in
  the documentation of *sklearndf* and *facet*; the PyPI packages and the GitHub
  runner image do not provide it
- BUILD: the documentation of the current release can be re-deployed to GitHub Pages
  by a manual run of the CI workflow with the option ``redeploy-docs``, after fixes
  that leave the package unchanged (e.g., to the documentation pages or the shared
  Sphinx build); the workflow refuses if the package sources or metadata changed since
  the release tag, so that the documentation always matches the released package
- BUILD: require the first releases of the run dependencies that support Python
  |nbsp| 3.12: :mod:`joblib` |nbsp| 1.3 (earlier versions import :mod:`!distutils`,
  which Python |nbsp| 3.12 removed), :mod:`matplotlib` |nbsp| 3.8, :mod:`numpy`
  |nbsp| 1.26, :mod:`pandas` |nbsp| 2.1 and :mod:`scipy` |nbsp| 1.11
- BUILD: *pytools* no longer depends on ``typing_extensions``; it uses
  :func:`typing.override` and the ``type`` statement of Python |nbsp| 3.12 instead.
  Aliases created with ``typing_extensions.TypeAliasType`` are no longer
  recognised as type aliases by :func:`.is_type_alias_type` and the other functions
  that look up type aliases, even if ``typing_extensions`` is installed; declare
  type aliases with the ``type`` statement instead
- API: the generic classes and functions of *pytools* are now declared with type
  parameter lists (:pep:`695`), e.g., ``class Matrix[T_Number: np.number[Any]]``,
  instead of module-level :class:`~typing.TypeVar` objects and
  :class:`~typing.Generic`; the type variables are no longer attributes of the
  private modules that declared them
- BUILD: the shared Sphinx configuration ``sphinx/base/conf_base.py``, which is also
  used to build the documentation of *sklearndf* and *facet*, now requires
  *pytools* |nbsp| 3.1 or later to be installed, and stops with an error otherwise
- BUILD: the shared Sphinx configuration now links to the documentation of the latest
  Python |nbsp| 3 release instead of Python |nbsp| 3.7, so that references to newer
  standard library objects such as :func:`typing.override` resolve
- API: the Sphinx extensions now follow :pep:`695`. The "Generic types" section
  generated by :class:`.AddInheritance` lists type parameters in the syntax of type
  parameter lists, e.g., ``T: int``, ``T: (int, str)``, ``*Ts``, ``**P``, including
  defaults (Python |nbsp| 3.13 and later), and no longer shows the variance prefix
  (``~T``); it lists the type parameters of classes declared with a type parameter
  list as well as those declared using :class:`~typing.Generic`
- API: :class:`.AddInheritance` renders unions in the type arguments of base classes
  using the pipe operator, e.g., ``int | None`` instead of ``Union [int, NoneType]``,
  identically on all supported Python versions, whether the union was declared using
  ``|``, :obj:`~typing.Union` or :obj:`~typing.Optional`
- BUILD: the docs dependencies are updated to the latest releases: *sphinx*
  |nbsp| 9.2, *sphinx-autodoc-typehints* |nbsp| 3.17, *nbsphinx* |nbsp| 0.9 and
  *pydata-sphinx-theme* |nbsp| 0.25. *sphinx-autodoc-typehints* 3 renders :pep:`695`
  type aliases and type parameters, links the documented aliases, and formats unions
  using the pipe operator on its own. The shared Sphinx build files (``sphinx/base``)
  now require Sphinx |nbsp| 9.1 or later and Python |nbsp| 3.12 or later
- API: remove the Sphinx extensions ``pytools.sphinx.util.UpdateForwardReferences`` and
  ``pytools.sphinx.util.SkipIndirectImports``, and stop connecting them in the shared
  Sphinx configuration. Sphinx and *sphinx-autodoc-typehints* |nbsp| 3 resolve forward
  references on their own, and ``SkipIndirectImports`` never had an effect: it only
  confirmed members that autodoc had already decided to document. Remove their
  ``connect`` calls from the Sphinx configuration of projects that still call them
- API: remove the Sphinx extensions ``pytools.sphinx.util.CollapseModulePathsInSignature``
  and ``pytools.sphinx.util.CollapseModulePathsInXRef``, and stop connecting them in the
  shared Sphinx configuration. They no longer had an effect: *sphinx-autodoc-typehints*
  |nbsp| 3 renders types with public module paths, and the shared configuration now
  preserves the default values as written in the source code, so signatures and
  cross-references contain no private module paths left to collapse.
  :class:`.CollapseModulePathsInDocstring` remains. Remove the ``connect`` calls from the
  Sphinx configuration of projects that still call them
- BUILD: the shared Sphinx configuration now sets ``autodoc_preserve_defaults = True``,
  so that the documentation shows the default values of parameters as written in the
  source code, e.g., ``NotFittedError`` or ``np.int64``, instead of
  ``<class 'pytools.fit._fit.NotFittedError'>`` or ``<class 'numpy.int64'>``
- API: remove function ``pytools.api.update_forward_references``, which resolved the
  forward references in the annotations of a class or function. Nothing in *pytools*
  needs it any more: forward references are no longer resolved at import time
  (``AllTracker`` is gone), and the documentation build resolves annotations itself.
  Use :func:`typing.get_type_hints` instead, which resolves annotations on demand
- API: :func:`.get_common_generic_subclass` now returns :data:`~typing.Any` if it is
  given no classes, instead of raising a :class:`TypeError`. :data:`~typing.Any` is the
  neutral element of the common subclass, so collections of classes that may be empty
  no longer need special treatment; code that catches the :class:`TypeError` for an
  empty iterable must check for :data:`~typing.Any` instead
- BUILD: the shared Sphinx build (``sphinx/base/make_base.py``) now runs
  ``sphinx-build`` with ``-W --keep-going``: all warnings are reported, and any warning
  fails the build. Projects that download ``sphinx/base`` must be free of Sphinx
  warnings (e.g., undefined labels, notebooks outside any toctree, malformed tables)
- BUILD: the shared Sphinx configuration drops the "Cannot resolve forward reference"
  warnings that *sphinx-autodoc-typehints* logs for third-party modules, whose
  ``TYPE_CHECKING`` blocks are deliberately not executed
- FIX: :class:`.AddInheritance` escapes ``*`` in the base class lists, so that
  variadic type parameters (``*Ts``, ``**P``) no longer raise docutils warnings
- FIX: the Sphinx extensions, :func:`.get_public_alias_name` and
  :func:`.get_public_aliases` no longer fail when a name cannot be looked up in a 3rd
  party module, e.g., an experimental *scikit-learn* estimator such as
  ``sklearn.impute.IterativeImputer``, for which the module raises an
  :class:`ImportError` until it is enabled. Any error raised by the lookup now means
  that the module does not export the name, as an :class:`AttributeError` did before
- FIX: :class:`.ResolveTypeVariables` now also updates the signature that Sphinx stores
  in ``__signature__`` when it preserves default values, which
  *sphinx-autodoc-typehints* reads instead of the annotations of the function.
  Without this, the resolved type arguments of inherited methods were lost
- FIX: :class:`.ResolveTypeVariables` now resolves the annotations of a method in the
  namespace of the class that defines it, so that string annotations naming a class
  defined in the class body, e.g., a nested class, no longer fail with a
  :class:`NameError`, which dropped the signature of the method from the
  documentation
- FIX: :class:`.ResolveTypeVariables` no longer fails with a :class:`RuntimeError` on
  the methods of a class that follow a nested class. :class:`.TrackCurrentClass` now
  keeps track of enclosing classes, and the new method
  :meth:`.TrackCurrentClass.restore_enclosing_class` returns to the enclosing class
- FIX: :class:`.ResolveTypeVariables` leaves the annotations of inherited methods from
  3rd party packages unchanged if these cannot be resolved, e.g., because they refer
  to names that are only imported when type checking, instead of failing with a
  warning; errors in the documented packages are still reported
- FIX: :class:`.ResolveTypeVariables` no longer silently drops the annotations of a
  method of the documented packages if they cannot be resolved because the
  type-checking import hook was not installed for its package; it now fails with a
  :class:`TypeError` that explains how to install the hook. A method counts as
  documented if it belongs to *pytools*, to a package the hook is installed for, or to
  the package of the class being documented. If the hook is not installed at all,
  e.g., by a Sphinx configuration of an earlier version, it leaves the annotations as
  they are, as before, and logs a warning once per package that names the call to
  :func:`!install_type_checking_hook` to add
- BUILD: the type-checking import hook (``pytools._type_checking``) no longer changes
  the process-wide :data:`typing.TYPE_CHECKING`: it compiles the modules of the hooked
  packages from source with the test of every ``if TYPE_CHECKING:`` statement replaced
  by ``True``, and leaves the loaders of all other modules untouched. Modules of hooked
  packages that are loaded from source files keep a
  :class:`~importlib.machinery.SourceFileLoader`; their modified code is not written
  to the bytecode cache. Modules of hooked packages must follow a strict convention:
  ``TYPE_CHECKING`` is imported with ``from typing import TYPE_CHECKING`` and only
  used as the test of ``if TYPE_CHECKING:`` statements without ``elif`` branches. An
  ``else:`` branch is allowed, and is not executed under the hook, as for a type
  checker. Any other use, e.g., ``not TYPE_CHECKING``, ``typing.TYPE_CHECKING``,
  ``elif TYPE_CHECKING:`` or an import under another name, makes the import of the module fail with a
  :class:`SyntaxError` that lists all violations of the module
- BUILD: *pytools* no longer depends on ``typing_inspect``: :mod:`pytools.typing`
  and the Sphinx extensions use only the :mod:`typing` standard library, i.e.,
  :func:`typing.get_origin` and the attributes of generic classes and type variables.
  The functions of :mod:`pytools.typing` return the same results as before.
  ``typing_inspect`` and its dependencies ``typing_extensions`` and
  ``mypy_extensions`` are no longer installed with *pytools*; projects that use them
  must declare them as their own dependencies
- FIX: :class:`.ResolveTypeVariables` no longer drops all but the first two members of
  unions of three or more types, e.g., ``int | str | None``
- FIX: the Sphinx extension no longer logs an error when it documents a function that
  is defined inside another function, such as an accessor of a property that
  :mod:`matplotlib` creates with a decorator; it previously tried to evaluate the
  function's qualified name, including ``<locals>``, as a Python expression
- FIX: :func:`.async_flatten` no longer stops early when a nested iterator yields the
  string ``"End"``, which it used internally to mark the end of processing
- FIX: :func:`.async_flatten` now cancels the nested iterators if the consumer abandons
  the returned iterator early or is cancelled, instead of leaving them running
- API: :func:`.async_flatten` now lets each nested iterator run at most one element
  ahead of the consumer, and suspends it until the consumer requests that element, so
  that fast nested iterators with a slow consumer no longer buffer all their elements
  in memory; the nested iterators still run concurrently. The new keyword-only
  parameter ``max_ahead`` sets the limit per nested iterator (default |nbsp| 1);
  ``max_ahead=0`` restores the previous behaviour without a limit
- FIX: :func:`.arun` now closes the event loop it creates when called from a running
  event loop, e.g., in a Jupyter notebook, instead of leaking one event loop and its
  file descriptors per call
- FIX: :func:`.arun` now also unpacks a :class:`BaseExceptionGroup` with a single
  atomic exception, e.g., a :class:`KeyboardInterrupt`, not just an
  :class:`ExceptionGroup`; :func:`.unpack_exception_group` accepts
  :class:`BaseExceptionGroup` as well
- FIX: ``MatrixMatplotStyle`` no longer raises a numerical overflow warning when a
  matrix contains infinite values, including in float32 data; they are now drawn with
  the colors at the ends of the color range
- FIX: :meth:`.FittedText.set` returns the values of the setters, like
  :meth:`matplotlib.artist.Artist.set`, and :class:`.FittedText` draws text outside
  of axes instead of failing, since its maximum size is in data coordinates
- BUILD: |mypy| now checks *pytools* against the real types of its third-party
  dependencies (:mod:`matplotlib`, :mod:`numpy`, *Sphinx*, ``IPython``, and
  the stub packages of :mod:`pandas`, :mod:`scipy` and ``docutils``), which the
  pre-commit hook now installs; previously all of them except :mod:`numpy` were
  treated as untyped
- BUILD: replace *black*, *isort*, *flake8* and *pyupgrade* with *ruff* for linting,
  import sorting and formatting, and run all pre-commit hooks in the CI code quality
  stage
- BUILD: the Sphinx build scripts shared with *sklearndf* and *facet*
  (``sphinx/base``) now use :mod:`pathlib` instead of :mod:`os.path`, and ruff's
  ``PTH`` rules apply to them; the custom CSS and JavaScript files are now referenced
  with forward slashes on all platforms, also on Windows
- FIX: the Sphinx extension no longer mistakes the first annotated parameter of a
  method for ``self`` if ``self`` has no annotation; type variables in such
  signatures are now resolved against the class hierarchy instead of being replaced
  by the class being documented
- FIX: the Sphinx extension now renders the parameter list of a callable type, such
  as the ``[int]`` in ``Callable[[int], str]``, as a list of classes instead of as a
  single mangled class reference
- FIX: the Sphinx extension now restores the original names of private (``__x``)
  method arguments in classes whose names start with an underscore
- FIX: :func:`.issubclass_generic` and :func:`.isinstance_generic` now compare the
  type arguments of built-in containers (``list``, ``tuple``, ``set``, ``frozenset``,
  ``dict``) with those of the abstract base classes in :mod:`collections.abc`.
  Previously, the type arguments were ignored, so ``list[int]`` was accepted as a
  subclass of ``Iterable[str]``; such checks now return ``False``.
  Likewise, :func:`.get_generic_instance` now returns the generic instances of these
  abstract bases for built-in containers, e.g., ``Iterable[int]`` for ``list[int]``
  instead of an empty list.
  Note that built-in containers without type arguments count as containers of ``Any``,
  so ``issubclass_generic(list, Iterable[int])`` is now ``False``, consistent with
  user-defined generic classes
- FIX: :func:`.issubclass_generic`, :func:`.isinstance_generic` and
  :func:`.get_generic_instance` now treat :class:`str`, :class:`bytes`,
  :class:`bytearray` and :class:`range` as sequences of their element types
  (:class:`str`, :class:`int`, :class:`int` and :class:`int`, respectively).
  Previously, their element types were ignored, so ``issubclass_generic(str,
  Sequence[int])`` returned ``True``; it now returns ``False``
- FIX: the Python expression formatter now renders a tuple with a single element with
  a trailing comma, e.g., ``(1,)`` instead of ``(1)``, so that the output is a tuple
  rather than a parenthesized expression; this also affects ``make_expression((1,))``
  and :class:`.TupleWithExpressionRepr`
- FIX: :class:`.MatrixMatplotStyle` now scales the colors to the range of the matrix
  finite values if no ``colormap_normalize`` is specified; matrices with non-numeric
  values, e.g., mixed or nullable data, have no value range and can still be rendered
  as text reports; previously, the limits of the
  default ``Normalize`` object were set to 0 and 1 by the color bar, so all values
  above 1 were drawn in the same color; a specified ``colormap_normalize`` is used as
  it is
- API: :meth:`.MatrixStyle.start_drawing` accepts a new optional argument
  ``value_range``, which :class:`.MatrixDrawer` sets to the minimum and maximum of the
  defined matrix values
- API: invalid arguments and invalid object states now raise descriptive exceptions
  instead of failing an ``assert`` statement, so they are also detected when Python
  runs with optimizations enabled (``-O``):

  - :class:`.XYSeries` raises a :class:`ValueError` if arguments ``x`` and ``y`` have
    different lengths
  - :meth:`.Matrix.resize` raises a :class:`ValueError` if rows or columns are
    selected by a ratio of weights, but the matrix has no weights
  - :func:`.issubclass_generic` raises a :class:`TypeError` if the type arguments of
    a generic type do not match the type parameters of its base class
  - the dendrogram styles raise a :class:`RuntimeError` if drawing methods are called
    before :meth:`~.DrawingStyle.start_drawing`
  - constructing an ``InfixForm`` with an unknown ``infix_padding`` now raises a
    :class:`ValueError` instead of a :class:`KeyError`
  - the Sphinx utilities in :mod:`pytools.sphinx.util` raise a :class:`RuntimeError`
    or :class:`TypeError` when they encounter inconsistent states or arguments
- API: arguments of the wrong type now raise a :class:`TypeError` instead of a
  :class:`ValueError` in :func:`.deprecated` (non-callable objects, or a message not
  passed as a keyword argument), :func:`.subsdoc` (a non-string ``pattern`` or
  ``replacement``, or a docstring that is not a string) and the ``colormap``
  argument of the colour scheme classes in :mod:`pytools.viz.color`
- API: boolean flags are now keyword-only parameters, so that call sites state what
  the flag means; this breaks calls that passed them positionally:
  ``ignore_default`` and ``ignore_missing`` of :func:`.get_init_params`, ``inner`` of
  :meth:`.LinkageTree.iter_nodes`, ``single_line`` of
  :meth:`.ExpressionFormatter.default` and :class:`.PythonExpressionFormatter`,
  ``collapse_private_modules`` of :class:`.CollapseModulePaths` and its subclasses,
  ``hide_far_outliers`` of :class:`.ECDFDrawer`, and ``include_return`` and
  ``convert_private`` of :meth:`.FunctionDefinition.list_actual_parameters`
- API: all parameters of :func:`.sim_data` except ``n`` are now keyword-only; this
  breaks calls that passed them positionally
- API: :func:`.sim_data` no longer seeds NumPy's global random generator: it used to
  call ``np.random.seed(seed_val)``, and now uses a local
  :class:`~numpy.random.RandomState`. The generated data for a given ``seed_val`` is
  unchanged, but code that relied on :func:`.sim_data` to seed later ``np.random.*``
  calls must now call ``np.random.seed(...)`` itself
- API: :func:`.make_expression` has a new keyword-only argument ``strict``; if
  ``True``, it raises a :class:`TypeError` for values that have no expression
  representation, e.g., instances of arbitrary classes, including such values that are
  elements of containers. By default (``strict=False``), these values are converted to
  :class:`.Lit` expressions that are rendered using :func:`repr`, as before.
  ``None`` is now converted to ``Id("None")`` instead of ``Lit(None)``, which renders
  identically but is a different expression, so it no longer compares equal to
  ``Lit(None)``, and numpy scalars are converted to the equivalent Python literals, so
  that numpy arrays render as ``array([1, 2])`` instead of
  ``array([np.int64(1), np.int64(2)])``; extended-precision scalars
  (``np.longdouble``, ``np.clongdouble``) are rendered as numpy literals
- API: the type hints of parameters that accept arbitrary objects, e.g., the operands
  of :class:`.Expression` operators and the arguments of :func:`.is_list_like` and
  :func:`.issubclass_generic`, now use ``object`` instead of ``Any``; the accepted
  arguments are unchanged
- API: remove class ``AllTracker``, which validated the ``__all__`` declaration of
  a module, and resolved the forward references in its annotations, when the module
  was imported. Validation moves into unit tests: the extended
  :func:`.validate__all__declarations` now also rejects global constants (including
  class instances), plain type expressions, imported definitions and type aliases
  exported under a different name (constants and imports can be allowed by name),
  and reports all violations together. Annotations that cannot be resolved
  fail the documentation build, which now treats warnings as errors. Forward
  references are no longer resolved at import time. Packages
  that use ``AllTracker``, including *sklearndf* |nbsp| 2.4 and *facet* |nbsp| 2.2
  and earlier, are not compatible with *pytools* |nbsp| 3.1
- API: exported type aliases are now declared with the ``type`` statement; such aliases can be specialised if they
  are generic, are not expanded by :func:`typing.get_type_hints`, and are identified
  by their module and name, so the documentation refers to them by name even where
  they are imported under a different name. New function :func:`.is_type_alias_type`
  recognises them
- API: new type alias :class:`.JsonLike` in :mod:`pytools.repr` for recursive
  JSON-like objects, declared with the ``type`` statement;
  :meth:`.HasDictRepr.to_dict` is now annotated as returning ``dict[str, JsonLike]``
  instead of ``dict[str, Any]``
- API: :meth:`.HasDictRepr.to_dict` now raises a :class:`TypeError` for mappings with
  keys that are not strings, and for bytes-like objects, instead of passing them
  through, as neither can be represented in JSON; likewise, it now raises a
  :class:`TypeError` instead of a :class:`ValueError` for objects that do not
  implement :class:`.HasDictRepr`; :meth:`.HasDictRepr.from_dict` raises a
  :class:`ValueError` for such malformed data in a dictionary representation;
  previously, a mapping with a tuple or frozenset key raised a :class:`TypeError`,
  and bytes-like objects were passed through or converted to lists of integers
- API: new functions :func:`.get_public_alias_name` and :func:`.get_public_aliases`
  look up the type aliases, declared with the ``type`` statement, that public modules
  export
- API: new Sphinx extension :class:`pytools.sphinx.util.DocumentTypeAliases` lists
  the type aliases that a module exports in its documentation page, with the
  ``py:type`` directive, so that the documentation shows the declaration, e.g.,
  ``type Pair[T] = tuple[T, T]``, including the type parameters of generic aliases,
  and type hints can refer to the aliases by name; the shared ``conf_base.py``
  enables it
- FIX: :class:`.MatrixMatplotStyle` can now draw matrices that have no row and column
  names, and no axis labels; previously this failed with an ``AssertionError``
- FIX: the error message for an invalid foreground color in :class:`.ColorScheme` now
  reads ``arg foreground`` instead of ``arg p``
- API: parameter ``data`` of :func:`.format_table` now accepts any iterable of rows,
  e.g., a generator, in addition to data frames and numpy arrays; :func:`.format_table`
  reads the data only once. Previously, an iterator was accepted at run time, but gave
  columns that were too narrow for their items
- DOC: fix typos in the documentation of :class:`.ColorScheme`, :class:`.MatplotStyle`
  and :class:`.LinkageTree`, and rework many docstrings so that they have a one-line
  summary in the imperative mood, followed by a description
- DOC: the documentation of parameter ``alignment`` of :func:`.format_table` now names
  ``"^"`` as the option for centered columns; ``"="``, which it named before, was
  never accepted
- API: the type hint of parameter ``alignment`` of :func:`.format_table` no longer
  includes ``None`` as an item; ``None`` items were never accepted, so this only
  affects static type checking
- DOC: the placeholder docstring ``[see superclass]`` used with :func:`.inheritdoc`
  inside *pytools* is now ``See superclass.``; code that uses :func:`.inheritdoc` with
  its own ``match`` argument is not affected
- FIX: raising an object to the power of an expression, e.g., ``2 ** Id.x``, now
  creates a power operation instead of raising a :class:`ValueError`
- FIX: :attr:`.UnaryOperation.operands_` now contains only the operand, no longer an
  empty prefix expression in front of it
- FIX: the representation of a :class:`.Matrix` as an expression now includes its
  value and weight labels under their correct names, and comparing a matrix with an
  object of another type now returns ``False`` instead of raising a :class:`TypeError`
- FIX: :meth:`.Matrix.resize` now raises a :class:`ValueError` for a target size or
  ratio of zero, instead of ignoring it and keeping the current size
- FIX: :func:`.public_module_prefix` now accepts module names whose first component
  has a single character
- FIX: :func:`.inheritdoc` now raises a :class:`TypeError` if it decorates an object
  that is not a class, as documented
- FIX: :class:`.DendrogramMatplotStyle` now uses the weight label as the label of the
  color bar
- FIX: error messages of :class:`.LinkageTree`, :class:`.Category`,
  :class:`.CharacterMatrix`, :class:`.TextTemplate`, :class:`.BinaryOperation`,
  :class:`.Attr`, :class:`.Matrix` and :func:`.issubclass_generic` now name the
  arguments and types they refer to correctly; errors for an invalid base class name
  the function that was called, :func:`.issubclass_generic` or
  :func:`.isinstance_generic`
- DOC: corrected the API documentation throughout where it did not match the actual
  behaviour, fixed cross-references that did not resolve, documented the exceptions
  that public functions and methods raise, and documented public attributes that had
  no description; :class:`.ColorScheme` no longer lists ``foreground`` and
  ``background`` among the additional colors it accepts
- DOC: documented the exceptions added in 3.1: :func:`.get_generic_instance`,
  :func:`.get_type_arguments`, :func:`.issubclass_generic`,
  :func:`.isinstance_generic` and :func:`.get_common_generic_base` raise a
  :class:`TypeError` for an unbound type parameter whose type argument cannot be
  inferred, e.g., a :class:`~typing.ParamSpec`, and :meth:`.HasDictRepr.from_dict`
  raises a :class:`ValueError` for an invalid representation of a parameter value
- BUILD: new unit tests build the docstrings of all public modules with Sphinx in
  nitpicky mode, so that every cross-reference must resolve, and check that all
  exceptions raised explicitly by public functions and methods are documented;
  *Sphinx* is now part of the ``test`` dependency group, so that these tests and the
  tests of the Sphinx extensions run in CI
- BUILD: the shared Sphinx configuration ``sphinx/base/conf_base.py`` now sets
  ``nitpicky = True``, so that the docs build, which treats warnings as errors, fails
  on any cross-reference that does not resolve; this also applies to *sklearndf* and
  *facet* once they use this configuration


*pytools* 3.0
-------------

*pytools* 3.0 requires Python |nbsp| 3.10 or later and drops support for
Python |nbsp| 3.7 to 3.9. It adds new modules for asynchronous programming
(:mod:`pytools.asyncio`), for inspecting generic types at runtime
(:mod:`pytools.typing`), for dictionary representations of objects
(:mod:`pytools.repr`), for text templates (:mod:`pytools.text`), for downloading files
(:mod:`pytools.http`) and for hierarchical taxonomies (:mod:`pytools.data.taxonomy`),
as well as new utilities in :mod:`pytools.api`, :mod:`pytools.expression`,
:mod:`pytools.sphinx` and :mod:`pytools.viz`. Later 3.0 releases add support for
:mod:`numpy` |nbsp| 2 and for Python versions up to 3.14.

*pytools* 3.0.5
~~~~~~~~~~~~~~~

- BUILD: the version selector of the documentation, which is shared with *sklearndf*
  and *facet*, works again with current releases of Sphinx and of
  *pydata-sphinx-theme*: the script that adds it no longer requires jQuery, which
  Sphinx no longer loads, and also finds the header of *pydata-sphinx-theme*
  |nbsp| 0.13 and later. External links open in a new tab again. From a page below
  the documentation root, the selector now opens the selected version's start page
  instead of a path relative to the current page

*pytools* 3.0.4
~~~~~~~~~~~~~~~

- BUILD: the conda package now declares its dependency on ``typing_extensions``
- BUILD: the shared Sphinx configuration now links to the documentation of the latest
  Python |nbsp| 3 release instead of Python |nbsp| 3.7, so that references to standard
  library objects added since Python |nbsp| 3.7 resolve
- FIX: the Sphinx extension no longer logs an error when it documents a function that
  is defined inside another function, such as an accessor of a property that
  :mod:`matplotlib` creates with a decorator; it previously tried to evaluate the
  function's qualified name, including ``<locals>``, as a Python expression
- FIX: ``MatrixMatplotStyle`` no longer raises a numerical overflow warning when a
  matrix contains infinite values, including in float32 data; they are now drawn with
  the colors at the ends of the color range
- FIX: :class:`.MatplotColorScheme` accepts a colormap name again with :mod:`matplotlib`
  |nbsp| 3.9 or later, which removed ``matplotlib.cm.get_cmap``; the name is now looked
  up in :data:`matplotlib.colormaps`
- FIX: raising an object to the power of an expression, e.g., ``2 ** Id.x``, now
  creates a power operation instead of raising a :class:`ValueError`
- FIX: :attr:`.UnaryOperation.operands_` now contains only the operand, no longer an
  empty prefix expression in front of it
- FIX: the representation of a :class:`.Matrix` as an expression now includes its
  value and weight labels under their correct names, and comparing a matrix with an
  object of another type now returns ``False`` instead of raising a :class:`TypeError`
- FIX: :meth:`.Matrix.resize` now raises a :class:`ValueError` for a target size or
  ratio of zero, instead of ignoring it and keeping the current size
- FIX: :func:`.public_module_prefix` now accepts module names whose first component
  has a single character
- FIX: :func:`.inheritdoc` now raises a :class:`TypeError` if it decorates an object
  that is not a class, as documented
- FIX: :class:`.DendrogramMatplotStyle` now uses the weight label as the label of the
  color bar
- FIX: error messages of :class:`.ColorScheme`, :class:`.LinkageTree`,
  :class:`.Category`, :class:`.CharacterMatrix`, :class:`.TextTemplate`,
  :class:`.BinaryOperation`, :class:`.Attr` and :func:`.issubclass_generic` now name
  the arguments and types they refer to correctly
- DOC: corrected the API documentation throughout where it did not match the actual
  behaviour, fixed cross-references that did not resolve, documented the exceptions
  that public functions and methods raise, and documented public attributes that had
  no description; :class:`.ColorScheme` no longer lists ``foreground`` and
  ``background`` among the additional colors it accepts
- BUILD: new unit tests build the docstrings of all public modules with Sphinx in
  nitpicky mode, so that every cross-reference must resolve, and check that all
  exceptions raised explicitly by public functions and methods are documented

*pytools* 3.0.3
~~~~~~~~~~~~~~~

- BUILD: add support for Python 3.14; Python 3.11 to 3.13 are now also listed in the
  package classifiers
- BUILD: the minimum required version of ``typing_extensions`` is now 4.1
- BUILD: conda packages are now built using ``rattler-build``
- FIX: ``AllTracker`` now evaluates type aliases that are defined as strings,
  e.g., ``Alias: TypeAlias = "A | B[C]"``, so they can be combined with other types
  in annotations, and allows exporting unions created using the ``|`` operator
- FIX: ``AllTracker`` now allows exporting special types from the ``typing``
  module in type aliases
- API: ``AllTracker`` no longer overwrites the ``__module__`` attribute of the
  type aliases it evaluates
- FIX: the Sphinx utilities no longer fail on forward references in Python 3.14
- FIX: :func:`.arun` no longer fails when logging coroutine-like objects that do not
  define ``__qualname__``


*pytools* 3.0.2
~~~~~~~~~~~~~~~

- BUILD: :mod:`numpy` |nbsp| 2 is now supported
- FIX: :func:`.issubclass_generic` now supports unions, tuples of types, and ``None``,
  and uses clearer error messages if called with invalid arguments


*pytools* 3.0.1
~~~~~~~~~~~~~~~

- BUILD: add support for Python 3.10


*pytools* 3.0.0
~~~~~~~~~~~~~~~

- :mod:`pytools.api`: new utility functions to get object's init parameters, validate
  ``__all__`` declarations, and define stand-in objects for missing classes and
  functions

    - API: new function :func:`.get_init_params` to retrieve the object attributes
      associated with the object's ``__init__`` method
    - API: new metaclass :class:`.MissingClassMeta` to define a stand-in class for a
      missing class that could not be imported from an optional dependency
    - API: new function :func:`.missing_function` to define a stand-in function for a
      missing function that could not be imported from an optional dependency
    - API: new function :func:`.validate__all__declarations` to validate the ``__all__``
      declarations of a module and its submodules

- :mod:`pytools.asyncio`: new module with utility functions for asynchronous programming

  - :func:`.arun` to run an asynchronous function in a new event loop
  - :func:`.aenumerate` to enumerate an asynchronous iterable
  - :func:`.async_flatten` to flatten nested asynchronous iterables for optimized
    asynchronous processing
  - :func:`.iter_async_to_sync` to convert an asynchronous iterable to a synchronous
    one
  - :func:`.iter_sync_to_async` to convert a synchronous iterable to an asynchronous
    one
  - :func:`.unpack_exception_group` to unpack an exception group into one or more
    individual exceptions

- :mod:`pytools.data.taxonomy`: new submodule with classes :class:`.Taxonomy` and
  :class:`.Category` to represent hierarchical taxonomies

- :mod:`pytools.expression`:

  - new function :func:`.expression_from_init_params` to create an object's
    :class:`.Expression` representation from the attributes in its ``__init__`` method
  - new submodule :mod:`pytools.expression.repr` with enhanced versions of standard
    Python container classes implementing the :class:`.HasExpressionRepr` interface:

    - :class:`.ListWithExpressionRepr` for lists
    - :class:`.TupleWithExpressionRepr` for tuples
    - :class:`.SetWithExpressionRepr` for sets
    - :class:`.DictWithExpressionRepr` for dictionaries

- :mod:`pytools.http`: new module with function :func:`.fetch_url` to download a file
  from a URL

- :mod:`pytools.repr`: new module with mixin class :class:`.HasDictRepr`, providing a
  method to return a dictionary representation of an object

- :mod:`pytools.sphinx`: new utilities for generating Sphinx documentation

  - API: new decorator :func:`.appenddoc` to append docstrings to the docstring of another
    object, usually the constructor of the superclass
  - API: new Sphinx callback class :class:`.ResolveTypeVariables` to resolve type
    variables in attribute signatures

- :mod:`pytools.text`: new class :class:`.TextTemplate` to generate text from a template
  string with stricter management of template variables

- :mod:`pytools.typing`: new module for generic type inspection at runtime

  - new function :func:`.get_common_generic_base` to retrieve the common generic base
    class of two types
  - new function :func:`.get_common_generic_subclass` to retrieve the common generic
    subclass of two types
  - new function :func:`~pytools.typing.get_generic_bases` to retrieve the generic base
    classes of a type
  - new function :func:`.get_generic_instance` to retrieve the generic instance of a
    type
  - new function :func:`.get_type_arguments` to retrieve the type arguments of a generic
    type
  - new function :func:`.isinstance_generic` to check if an object is an instance of a
    generic type
  - new function :func:`.issubclass_generic` to check if a type is a subclass of a
    generic type

- :mod:`pytools.viz`:

  - API: new class :class:`.HTMLStyle` for rendering HTML content with drawers
  - API: new function :func:`.is_running_in_notebook` to check if the code is running
    in a Jupyter or Colab notebook
  - API: new property :attr:`.RgbColor.hex` and :attr:`.RgbaColor.hex` to
    return the color as a hexadecimal string

- Various adjustments to maintain compatibility with recent Python versions


*pytools* 2.1
-------------

2.1.3
~~~~~

- FIX: :class:`.DendrogramMatplotStyle` now calls :meth:`matplotlib.axis.Axis.set_ticklabels` using a
  positional argument for the labels, to address a change in *matplotlib* |nbsp| 3.7


2.1.2
~~~~~

This is a maintenance release to catch up with *pytools* |nbsp| 2.0.7.


2.1.1
~~~~~

- API: ``AllTracker`` now resolves forward references in type aliases
  exported via ``__all__``


2.1.0
~~~~~

- API: new decorator :obj:`.fitted_only` to mark methods that may only be
  called after their associated object has been fitted using :meth:`.FittableMixin.fit`
- API: remove method ``ensure_fitted`` from :class:`.FittableMixin`, which is no longer
  needed due to the new decorator :obj:`.fitted_only`.
- API: new Sphinx callback :class:`.TrackCurrentClass` to keep track of the current
  class being processed by *autodoc*.
- API: new Sphinx callback :class:`.RenamePrivateArguments` to rename private
  “positional-only” arguments in a function's signature (with two leading underscores)
  back to their original names in the source code, so that *autodoc* can pick them up
  correctly.
- API: :class:`.Expression` objects support plain text and HTML output in Jupyter
  notebooks


*pytools* 2.0
-------------

*pytools* 2 introduces enhanced visualisations along with additional API improvements,
and is now subject to static type checking with |mypy|.

2.0.7
~~~~~

- FIX: prevent `matplot` warnings about missing fonts when rendering drawers using the :class:`.MatplotStyle`


2.0.6
~~~~~

- BUILD: add support for :mod:`pandas` |nbsp| 2.0 and above


2.0.5
~~~~~

- API: de-dent docstrings before processing them with the :obj:`.subsdoc` decorator
- FIX: in method ``AllTracker.resolve_forward_references``, unwrap functions before
  accessing their ``__globals__`` attribute


2.0.4
~~~~~

- FIX: make :meth:`.MatplotStyle.get_renderer()` compatible with
  :mod:`matplotlib` |nbsp| 3.6


2.0.3
~~~~~

- REFACTOR: rename arg of :meth:`.FittableMixin.fit` to ``__x``, so that |mypy|
  recognizes it as a positional-only argument, and that subclasses can change its
  name without breaking the API
- FIX: make :class:`.ResolveTypeVariables` compatible with Python |nbsp| 3.9
- FIX: recognise private (positional-only) arguments in :class:`.DocValidator`
- DOC: show original names of private (positional-only) arguments in Sphinx
  documentation, not their substituted private names generated by Python


2.0.2
~~~~~

- REFACTOR: run *mypy* type checks in *strict* mode
- FIX: more reliably determine the class when resolving type variables for Sphinx API
  documentation
- FIX: no longer raise an exception when attempting to get the class name for
  :obj:`~typing.Union` and other “special” types


2.0.1
~~~~~

- FIX: in class ``AllTracker``, do not attempt to update forward references in
  imported objects
- BUILD: update build scripts to support the stricter dependency resolver introduced by
  *pip* |nbsp| 20.3, and to fix a compatibility issue with recent updates to nbsphinx
- BUILD: enable local sphinx builds in other FACET packages
- DOC: simplify how the docs build manages existing documentation of previous versions
  in the Azure pipeline and the associated commands in `make.py`:
  under the new approach, documentation is only preserved for the latest patch of each
  minor version, reducing the amount of near-similar documentation
- DOC: use pydata sphinx theme v0.9 (but disable dark mode)


2.0.0
~~~~~

``pytools.api``
^^^^^^^^^^^^^^^

- API: collection validation/conversion functions ``to_set``, ``to_tuple``,
  ``to_list``, and ``to_collection`` have a new argument ``optional``
- API: decorator :func:`.subsdoc` has a new optional argument ``using``, indicating
  an object whose docstring will be used as the basis for creating the substituted
  docstring of the decorated object

``pytools.data``
^^^^^^^^^^^^^^^^

- API: new class :class:`.Matrix` allows :class:`.MatrixDrawer` to render flexible row
  and column widths, based on the :attr:`.Matrix.weights` property, and supports axis
  labels for the row, column, and weight axes
- API: moved class :class:`.LinkageTree` to module :mod:`pytools.data`

``pytools.expression``
^^^^^^^^^^^^^^^^^^^^^^

- API: improved conversion of :mod:`numpy` arrays to :class:`.Expression` objects in
  function :func:`.make_expression`
- API: removed method ``get_class_id`` from class :class:`.HasExpressionRepr`

``pytools.fit``
^^^^^^^^^^^^^^^

- API: method ``FittableMixin.ensure_fitted`` is now public, replacing the formerly
  private method ``_ensure_fitted()``

``pytools.meta``
^^^^^^^^^^^^^^^^

- API: removed function ``compose_meta`` due to conflicts with *mypy* static type checks
- API: new metaclass :class:`.SingletonABCMeta` combining :class:`.SingletonMeta` and
  :class:`~abc.ABCMeta`

``pytools.parallelization``
^^^^^^^^^^^^^^^^^^^^^^^^^^^

- API: method :meth:`.JobRunner.run_jobs` now expects a single iterable of :class:`.Job`
  objects instead of individual jobs as positional arguments
- API: method :meth:`.JobRunner.run_queues` now expects a single iterable of
  :class:`.JobQueue` objects instead of individual queues as positional arguments, and
  returns a :class:`list` of results instead of an iterator
- API: methods :meth:`.JobRunner.run_queue` and :meth:`.JobRunner.run_queues` are now
  thread-safe
- API: renamed method ``collate`` of class :class:`.JobQueue` to
  :meth:`.JobQueue.aggregate`
- API: :class:`.SimpleQueue` is now an abstract class, expecting subclasses to implement
  method :meth:`.SimpleQueue.aggregate`
- API: renamed class ``NestedQueue`` to :class:`.CompositeQueue`

``pytools.sphinx``
^^^^^^^^^^^^^^^^^^

- API: new Sphinx callback class :class:`.ObjectDescriptionTransform`

- API: renamed callback class ``ResolveGenericClassParameters`` to
  :class:`.ResolveTypeVariables` and updated to resolve type variables also in
  attribute signatures

``pytools.text``
^^^^^^^^^^^^^^^^

- API: new function :func:`.camel_case_to_snake_case`

``pytools.viz``
^^^^^^^^^^^^^^^

Additions and enhancements to dendrogram and matrix visualizations.

- **Dendrograms:** major design overhaul

  - API: replaced the heatmap and line dendrogram styles with a single, freshly designed
    :class:`.DendrogramMatplotStyle` offering a tighter layout and using the thickness
    of the dendrogram's branches to indicate the cumulative weight of the leaf nodes
  - API: :attr:`.DendrogramMatplotStyle.padding` determines the adjustable padding
    between neighbouring branches; setting padding to zero produces a chart similar
    to the previous *heatmap* style
  - API: :class:`.DendrogramDrawer` no longer sorts leaf nodes as part of the drawing
    process; the sorting mechanism is now available via method
    :meth:`.LinkageTree.sort_by_weight`
  - VIZ: :class:`.DendrogramMatplotStyle` and :class:`.DendrogramReportStyle` now render
    leaves in left-to-right order, instead of the previous right-to-left order
  - API: the :class:`.DendrogramReportStyle` now reduces the label section of the
    dendrogram to the length of the longest label; renamed the ``label_width``
    property to :attr:`~.DendrogramReportStyle.max_label_width`
  - API: moved class :class:`.LinkageTree` to module :mod:`pytools.data`
  - API: new method :meth:`.LinkageTree.iter_nodes` for depth-first traversal of
    the linkage tree

- **Matrices:** major design overhaul

  - API: class :class:`.MatrixDrawer` now expects instances of new class
    :class:`.Matrix` as its input
  - API: :class:`.MatrixDrawer` no longer accepts :class:`~pandas.DataFrame`
    objects, but :meth:`.Matrix.from_frame` can be used to convert data frames
    to matrix objects
  - API: new attribute :attr:`.MatrixMatplotStyle.nan_substitute` specifies the value to
    look up in the colormap to determine the color of undefined matrix cells
  - VIZ: :class:`.MatrixMatplotStyle` enforces a 1:1 |nbsp| aspect ratio for the row and
    column axes, so that equal row and column widths represent equal weights

- API: new public method :meth:`.Drawer.get_style_kwargs`, replacing the previously
  private method ``_get_style_kwargs()``

- API: implement :class:`.RgbColor` and :class:`.RgbaColor` as classes instead of
  type aliases

- API: removed method ``dark()`` from class :class:`.ColoredStyle` and instead introduce
  constants :attr:`.ColorScheme.DEFAULT`, :attr:`.ColorScheme.DEFAULT_LIGHT`, and
  :attr:`.ColorScheme.DEFAULT_DARK`


*pytools* 1.2
-------------

1.2.5
~~~~~

This is a maintenance release to catch up with *pytools* |nbsp| 1.1.10.


1.2.4
~~~~~

This is a maintenance release to catch up with *pytools* |nbsp| 1.1.8.


1.2.3
~~~~~

This release enhances support for generating Sphinx documentation, and catches up with
*pytools* |nbsp| 1.1.7.

- API: add sphinx processor ``ResolveGenericClassParameters``
  to substitute generic type parameters introduced by base classes or via the
  ``self`` and ``cls`` special method arguments
- API: add sphinx processor :class:`.AutodocProcessBases` to handle
  `autodoc-process-bases` events (introduced in Sphinx |nbsp| 4.1)
- API: function :func:`.validate_type` now accepts multiple alternative types to
  validate values against, in line with how :func:`isinstance` tests for multiple types


1.2.2
~~~~~

This is a maintenance release to catch up with *pytools* |nbsp| 1.1.5.


1.2.1
~~~~~

This is a maintenance release to catch up with *pytools* |nbsp| 1.1.4.


1.2.0
~~~~~

- API: new function ``to_collection`` preserves any type of collection, and
  converts iterators into :class:`tuple` instances
- API: functions ``to_set``, ``to_list``, ``to_tuple``,
  ``to_collection``, and :func:`.validate_element_types` now accept multiple
  alternative types to validate elements against, in line with how :func:`isinstance`
  tests for multiple types
- BUILD: add support for :mod:`matplotlib` ~= 3.0, :mod:`scipy` ~= 1.6,
  and `typing-inspect <https://github.com/ilevkivskyi/typing_inspect>`__ ~= 0.7


*pytools* 1.1
-------------

1.1.10
~~~~~~

This release addresses additional issues in the release process, focusing on the
`make_base.py` script for Sphinx builds used across *gamma-pytools*, *sklearndf*, and
*gamma-facet*.


1.1.9
~~~~~

This is a bugfix release to restore the GitHub release process.


1.1.8
~~~~~

- BUILD: the ``make_base.py`` build script no longer imports the actual module to obtain
  the current package version, similarly as introduced for ``make.py`` in
  *pytools* |nbsp| 1.1.7


1.1.7
~~~~~

- BUILD: update the ``make.py`` build script to remove its reliance on importing the
  actual module just to obtain the build version; instead, ``make.py`` now scans the
  top-level ``__init__.py`` file for a ``__version__`` declaration


1.1.6
~~~~~

- VIZ: set colors of axis labels to the foreground color of the current color scheme
- FIX: ensure correct weight labels when rendering dendrograms as plain text using the
  :class:`.DendrogramReportStyle`
- FIX: calling method ``get_class_id`` of class :class:`.Id` could cause a
  :class:`.TypeError`
- FIX: :class:`.Replace3rdPartyDoc` sphinx callback now substitutes 3rd-party docstrings
  also for :class:`.property` definitions


1.1.5
~~~~~

- FIX: fixed a rare case where :meth:`.Expression.eq_` returned ``False`` for two
  equivalent expressions if one of them included an :class:`.ExpressionAlias`
- FIX: accept any type of numerical values as leaf weights of :class:`.LinkageTree`


1.1.4
~~~~~

- BUILD: add support for :mod:`joblib` |nbsp| 1.0.*


1.1.3
~~~~~

- FIX: comparing two :class:`.InfixExpression` objects using method
  :meth:`.Expression.eq_` would erroneously yield ``True`` if both expressions
  had the same operator but a different number of operands, and the operands of the
  shorter expression were equal to the operands at the start of the longer expression


1.1.2
~~~~~

- Catch up with fixes and pipeline updates introduced by *pytools* |nbsp| 1.0.3 and
  |nbsp| 1.0.4
- API: support inheriting class docstrings from superclasses using the
  :func:`.inheritdoc` decorator
- API: new :func:`.subsdoc` decorator to replace text in docstrings
- API: use background color for matrix grid in :class:`.MatrixMatplotStyle`


1.1.1
~~~~~

- API: :class:`.MatplotStyle` now uses PyPlot's current axes by default, instead of
  creating a new figure and axis


1.1.0
~~~~~

- API: :class:`.JobRunner` provides a new object-oriented interface to :mod:`joblib`,
  running instances of :class:`.Job` and :class:`.JobQueue` in parallel
- API: ``AllTracker`` detects and prohibits exporting objects imported from other
  modules
- API: ``AllTracker`` detects and prohibits exporting global constants (the
  preferred approach is to define constants inside classes as this provides better
  context, and will be properly documented via Sphinx)


*pytools* 1.0
-------------

1.0.6
~~~~~

- FIX: back-port *pytools* |nbsp| 1.1 bugfix for :meth:`.Expression.eq_`


1.0.5
~~~~~

- FIX: back-port *pytools* |nbsp| 1.1 bugfix for building multi-version documentation


1.0.4
~~~~~

- FIX: do not substitute ``~=`` by ``~==`` when adapting version syntax for tox


1.0.3
~~~~~

This is a maintenance release focusing on enhancements to the CI/CD pipeline, along with
minor fixes.

- BUILD: add the ``bcg_gamma`` conda channel when building
- BUILD: Enforce pre-release for minor and major releases
- DOC: add pre-commit hook instructions to contribution guide
- BUILD: update *flake8* to |nbsp| 3.9.0
- BUILD: apply make_base.py changes from |nbsp| 1.1.x also on develop (adds more robust parsing
  of package versions)
- FIX: version syntax adaptation with mixed ``=`` and ``>=``


1.0.2
~~~~~

This is a maintenance release focusing on enhancements to the CI/CD pipeline, along with
minor fixes.

- API: sort list of items returned by ``AllTracker.get_tracked``
- API: add protected method to class :class:`.MatplotStyle` to apply color scheme to
  :class:`~matplotlib.axes.Axes` object
- FIX: preserve correct instance for subclasses of singleton classes
- FIX: add a few missing type hints
- BUILD: add support for :mod:`numpy` |nbsp| 1.20
- BUILD: updates and changes to the CI/CD pipeline


1.0.1
~~~~~

Initial release.
