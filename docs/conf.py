from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as get_version

project = "marketecbanalysis"
copyright = "2026, Marco Zank"
author = "Marco Zank"

try:
    # Keep the documentation version in sync with pyproject.toml.
    release = get_version("marketecbanalysis")
except PackageNotFoundError:  # building docs from an uninstalled source checkout
    release = "0.0.0"

extensions = [
    "autodoc2",
    "myst_parser",
]

exclude_patterns = ["_build"]

html_theme = "sphinx_rtd_theme"

autodoc2_packages = [
    "../src/marketecbanalysis",
]
autodoc2_render_plugin = "myst"
autodoc2_output_dir = "apidocs"

nitpick_ignore = [
    ("py:class", "pandas.DataFrame"),
    ("py:class", "pandas.Series"),
    ("py:class", "pandas.Timestamp"),
    ("py:class", "collections.abc.Sequence"),
    ("py:class", "pandas._typing.TimestampConvertibleTypes"),
]
