"""Unit tests for the friendly match page (UC-21, T17)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from career import match

PAGE = Path(match.__file__).with_name("web") / "match.html"
PROMISE = "See which skills in a job ad your resume names, and which it misses."
PRIVACY = "Your text stays on this device. Nothing is uploaded or saved."
EMPTY_MESSAGE = "Paste both your resume and the job description."
NO_SKILLS_MESSAGE = "No listed skills found in the job description."

STUB = """
const elements = {};
for (const id of ["resume", "job", "compare", "sample", "result"]) {
  elements[id] = makeElement("div");
  elements[id].value = "";
}
function makeElement(tag) {
  const element = {
    tag,
    value: "",
    className: "",
    children: [],
    handlers: {},
    scrolls: 0,
    _text: "",
    append(child) { this.children.push(child); },
    addEventListener(type, handler) { this.handlers[type] = handler; },
    scrollIntoView() { this.scrolls += 1; },
  };
  Object.defineProperty(element, "textContent", {
    get() { return this._text; },
    set(value) { this._text = String(value); this.children = []; },
  });
  return element;
}
const document = {
  getElementById(id) { return elements[id]; },
  createElement(tag) { return makeElement(tag); },
};
function dumpElement(element) {
  return element.children.map((child) => [child.tag, child.className, child._text, dumpElement(child)]);
}
function dump() {
  return dumpElement(elements.result);
}
"""


def _page_text() -> str:
    return PAGE.read_text(encoding="utf-8")


def core() -> str:
    """Return the text of the single core script."""
    text = _page_text()
    marker = '<script id="core">'
    assert text.count(marker) == 1
    start = text.index(marker) + len(marker)
    end = text.index("</script>", start)
    return text[start:end]


def scripts() -> list[str]:
    """Return the text of each script in the page."""
    found = re.findall(r"<script[^>]*>(.*?)</script>", _page_text(), flags=re.DOTALL)
    assert len(found) == 2
    return found


def node(source: str) -> object:
    """Run JavaScript on node's stdin and return its JSON output."""
    result = subprocess.run(
        ["node", "-"],
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _demo_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").removesuffix("\n")


def _step(name: str) -> str:
    return f"Used {name}? Add a line saying where. New to it? Try it before you list it."


def _summary(resume: str, job: str) -> dict:
    js = f"process.stdout.write(JSON.stringify(summary({json.dumps(resume)}, {json.dumps(job)})));"
    return node(core() + "\n" + js)


def _run_page(steps: str) -> object:
    """Run the page script against the element stub, then the given steps."""
    return node(STUB + core() + "\n" + scripts()[1] + "\n" + steps)


def _texts(tree: list) -> list[str]:
    out: list[str] = []
    for tag, _class_name, text, children in tree:
        out.append(text)
        out.extend(_texts(children))
    return out


def test_summary_of_the_sample() -> None:
    js = "process.stdout.write(JSON.stringify(summary(SAMPLE_RESUME, SAMPLE_JOB)));"
    result = node(core() + "\n" + js)
    expected = {
        "total": 7,
        "found": 4,
        "pct": 57,
        "have": ["Python", "SQL", "Docker", "Git"],
        "missing": [{"name": name, "step": _step(name)} for name in ["Kubernetes", "AWS", "React.js"]],
    }
    assert result == expected
    assert set(result) == {"total", "found", "pct", "have", "missing"}


def test_summary_without_listed_skills() -> None:
    jobs = json.dumps(["We want a friendly person.", ""])
    js = (
        f"const JOBS = {jobs};\n"
        "process.stdout.write(JSON.stringify(JOBS.map((j) => summary(SAMPLE_RESUME, j))));"
    )
    results = node(core() + "\n" + js)
    for result in results:
        assert result == {"total": 0, "found": 0, "pct": 0, "have": [], "missing": []}


def test_summary_percent_and_empty_groups() -> None:
    job = "Python, SQL, Docker"
    resumes = ["Python, SQL", "Go", job]
    js = (
        f"const JOB = {json.dumps(job)};\n"
        f"const RESUMES = {json.dumps(resumes)};\n"
        "process.stdout.write(JSON.stringify(RESUMES.map((r) => summary(r, JOB))));"
    )
    results = node(core() + "\n" + js)
    assert [r["pct"] for r in results] == [66, 0, 100]
    assert [r["found"] for r in results] == [2, 0, 3]
    assert results[1]["have"] == []
    assert results[2]["missing"] == []
    assert [item["name"] for item in results[0]["missing"]] == ["Docker"]
    assert [item["name"] for item in results[1]["missing"]] == ["Python", "SQL", "Docker"]


def test_summary_agrees_with_the_lines() -> None:
    pairs: list[tuple[str, str]] = []
    for names in match.load_skills():
        field = next(name for name in names if not name.startswith("~"))
        pairs.append((field, field))
        pairs.append(("", field))
    js = (
        f"const PAIRS = {json.dumps(pairs)};\n"
        "process.stdout.write(JSON.stringify(PAIRS.map(([r, j]) => "
        "({summary: summary(r, j), lines: matchLines(r, j)}))));"
    )
    results = node(core() + "\n" + js)
    for (resume, job), got in zip(pairs, results, strict=True):
        summary = got["summary"]
        if not summary["total"]:
            rebuilt = ["match: no listed skills found in the job description"]
        else:
            rebuilt = [
                f"match: {summary['found']}/{summary['total']} skills ({summary['pct']}%)",
                "have: " + (", ".join(summary["have"]) or "none"),
                "missing: " + (", ".join(item["name"] for item in summary["missing"]) or "none"),
            ]
        assert got["lines"] == rebuilt, (resume, job)
        for item in summary["missing"]:
            assert item["name"] in item["step"], item
            assert item["step"] == _step(item["name"]), item


def test_buttons_flow() -> None:
    steps = (
        "const onCompare = elements.compare.handlers.click;\n"
        "const onSample = elements.sample.handlers.click;\n"
        "const out = [];\n"
        "out.push(dump());\n"
        "onCompare();\n"
        "out.push(dump());\n"
        'elements.resume.value = "Python";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        'elements.resume.value = "";\n'
        'elements.job.value = "Python";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        'elements.resume.value = "Python";\n'
        'elements.job.value = " \\n\\t";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        "onSample();\n"
        "out.push(dump());\n"
        "out.push(elements.resume.value);\n"
        "out.push(elements.job.value);\n"
        'elements.job.value = "";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        'elements.resume.value = "Java";\n'
        'elements.job.value = "Java, SQL";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    out = _run_page(steps)
    message = [["p", "", EMPTY_MESSAGE, []]]
    sample_tree = [
        ["p", "score", "57%", []],
        ["p", "count", "4 of 7 skill words matched. This is not a fit score.", []],
        ["h2", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", name, []] for name in ["Python", "SQL", "Docker", "Git"]]],
        ["h2", "", "Missing", []],
        [
            "ul",
            "rows",
            "",
            [
                [
                    "li",
                    "",
                    "",
                    [
                        ["span", "chip miss", name, []],
                        ["p", "", _step(name), []],
                    ],
                ]
                for name in ["Kubernetes", "AWS", "React.js"]
            ],
        ],
    ]
    own_tree = [
        ["p", "score", "50%", []],
        ["p", "count", "1 of 2 skill words matched. This is not a fit score.", []],
        ["h2", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Java", []]]],
        ["h2", "", "Missing", []],
        [
            "ul",
            "rows",
            "",
            [
                [
                    "li",
                    "",
                    "",
                    [
                        ["span", "chip miss", "SQL", []],
                        ["p", "", _step("SQL"), []],
                    ],
                ]
            ],
        ],
    ]
    assert out[0] == []
    assert out[1:5] == [message] * 4
    assert out[5] == sample_tree
    assert out[6] == _demo_text(match.DEMO_RESUME)
    assert out[7] == _demo_text(match.DEMO_JOB)
    assert out[8] == message
    assert out[9] == own_tree


def test_result_scrolls_into_view() -> None:
    steps = (
        "const onCompare = elements.compare.handlers.click;\n"
        "const onSample = elements.sample.handlers.click;\n"
        "const out = [];\n"
        "out.push(elements.result.scrolls);\n"
        "onCompare();\n"
        "out.push(elements.result.scrolls);\n"
        "onSample();\n"
        "out.push(elements.result.scrolls);\n"
        'elements.resume.value = "Java";\n'
        'elements.job.value = "Java";\n'
        "onCompare();\n"
        "out.push(elements.result.scrolls);\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    assert _run_page(steps) == [0, 1, 2, 3]


def test_no_listed_skills_view() -> None:
    steps = (
        'elements.resume.value = "Python";\n'
        'elements.job.value = "We want a friendly person.";\n'
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    assert _run_page(steps) == [["p", "", NO_SKILLS_MESSAGE, []]]


def test_empty_groups_show_none() -> None:
    steps = (
        "const onCompare = elements.compare.handlers.click;\n"
        "const out = [];\n"
        'elements.resume.value = "Go";\n'
        'elements.job.value = "Python";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        'elements.resume.value = "Python";\n'
        'elements.job.value = "Python";\n'
        "onCompare();\n"
        "out.push(dump());\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    out = _run_page(steps)
    assert out[0] == [
        ["p", "score", "0%", []],
        ["p", "count", "0 of 1 skill words matched. This is not a fit score.", []],
        ["h2", "", "You have", []],
        ["p", "", "none", []],
        ["h2", "", "Missing", []],
        [
            "ul",
            "rows",
            "",
            [
                [
                    "li",
                    "",
                    "",
                    [
                        ["span", "chip miss", "Python", []],
                        ["p", "", _step("Python"), []],
                    ],
                ]
            ],
        ],
    ]
    assert out[1] == [
        ["p", "score", "100%", []],
        ["p", "count", "1 of 1 skill words matched. This is not a fit score.", []],
        ["h2", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Python", []]]],
        ["h2", "", "Missing", []],
        ["p", "", "none", []],
    ]


def test_all_skills_missing() -> None:
    fields = []
    for names in match.load_skills():
        fields.append(next(name for name in names if not name.startswith("~")))
    job = "\n".join(fields)
    steps = (
        'elements.resume.value = "x";\n'
        f"elements.job.value = {json.dumps(job)};\n"
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify({"
        "tree: dump(), summary: summary(elements.resume.value, elements.job.value)}));\n"
    )
    out = _run_page(steps)
    tree = out["tree"]
    summary = out["summary"]
    rows_entry = next(entry for entry in tree if entry[0] == "ul" and entry[1] == "rows")
    rows = rows_entry[3]
    assert summary["total"] == len(rows) == len(summary["missing"])
    assert summary["total"] == len(match.load_skills())
    assert tree[0] == ["p", "score", "0%", []]


def test_markup_in_pasted_text_is_not_shown() -> None:
    steps = (
        'elements.resume.value = "<b>Python</b>";\n'
        'elements.job.value = "<b>Python</b> <i>SQL</i>";\n'
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    tree = _run_page(steps)
    assert tree[0] == ["p", "score", "50%", []]
    assert all("<" not in text for text in _texts(tree))


def test_opening_lines() -> None:
    text = _page_text()
    main = text[text.index("<main>") + len("<main>"):text.index("</main>")]
    assert main.count(PROMISE) == 1
    assert main.count(PRIVACY) == 1
    assert main.count("<h1>") == 1
    assert main.index("<h1>") < main.index(PROMISE) < main.index(PRIVACY) < main.index("<textarea")


def test_thumb_layout_rules() -> None:
    text = _page_text()
    style = text[text.index("<style>") + len("<style>"):text.index("</style>")]
    assert "@media (min-width: 800px)" in style
    assert "min-height: 48px" in style
    assert "prefers-color-scheme: dark" in style
    button_rules = re.findall(r"(?<![\w.#-])button\s*\{([^}]*)\}", style)
    assert button_rules
    assert all("min-height: 48px" in rule and "width: 100%" in rule for rule in button_rules)
    media = style.index("@media (min-width: 800px)")
    before, after = style[:media], style[media:]
    assert "grid-template-columns" not in before
    boxes_rules = re.findall(r"\.boxes\s*\{([^}]*)\}", after)
    assert any("grid-template-columns: 1fr 1fr" in rule for rule in boxes_rules)


@pytest.mark.parametrize("token", ["url(", "@import", "@font-face", "<img", "<link", "<iframe"])
def test_nothing_loaded_from_outside(token: str) -> None:
    assert token not in _page_text()
