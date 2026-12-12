"""Build the guide from the package and the actual worked examples."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import patternmatching as pm  # noqa: E402
from examples.symbolic import explain  # noqa: E402

project = "Python Pattern Matching"
author = pm.__author__
copyright = pm.__copyright__
release = version = pm.__version__
extensions = ["sphinx.ext.doctest"]
templates_path = ["_templates"]
exclude_patterns = ["_build"]
html_baseurl = "https://grantjenks.com/docs/patternmatching/"
html_theme = "gjtheme"
html_theme_options = {"project_docs": True}
html_sidebars = {}
html_title = f"{project} {release}"
html_static_path = ["_static"]
html_css_files = ["guide.css"]
html_js_files = [("guide.js", {"defer": "defer"})]
html_favicon = "_static/gj-logo.png"
html_use_modindex = False
html_show_sourcelink = False
highlight_language = "python"
doctest_global_setup = f"import sys; sys.path.insert(0, {str(ROOT)!r})"

# Presets work instantly, even before the browser loads the Python runtime.
presets = [
    ("Product rule", "x*x + 3*x + 7", "x"),
    ("Chain rule", "(x + 1)**3", "x"),
    ("Two variables", "x*y + y**2", "y"),
    ("Equal terms", "(x + 1) + (x + 1)", None),
]
html_context = {
    "presets": [
        {"label": label, "input": text, **explain(text, variable)}
        for label, text, variable in presets
    ],
}
