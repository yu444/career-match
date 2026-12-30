"""Unit tests for the phone page headline and skill groups (UC-21, T20)."""

from __future__ import annotations

import json

import test_t17_friendly_page as t17

from career import match

MARKERS = [
    "nice to have",
    "nice-to-have",
    "good to have",
    "good-to-have",
    "preferred",
    "a plus",
    "bonus",
    "desirable",
    "advantageous",
]

TC212_RESUME = "Python and Docker"
TC212_JOB = (
    "Requirements:\n- Python\n- Kubernetes\n\nNice to have:\n- Docker\n- AWS\n\nResponsibilities:\n- SQL"
)


def _part(have: list[str] | None = None, missing: list[str] | None = None) -> dict:
    return {"have": list(have or []), "missing": list(missing or [])}


def _expected(
    must_have: list[str] | None = None,
    must_missing: list[str] | None = None,
    nice_have: list[str] | None = None,
    nice_missing: list[str] | None = None,
) -> dict:
    return {
        "must": _part(must_have, must_missing),
        "nice": _part(nice_have, nice_missing),
    }


def _groups(pairs: list[list[str]]) -> list[dict]:
    js = (
        f"const PAIRS = {json.dumps(pairs)};\n"
        "process.stdout.write(JSON.stringify(PAIRS.map(([r, j]) => groups(r, j))));"
    )
    return t17.node(t17.core() + "\n" + js)


def _groups_and_summary(pairs: list[list[str]]) -> list[dict]:
    js = (
        f"const PAIRS = {json.dumps(pairs)};\n"
        "process.stdout.write(JSON.stringify(PAIRS.map(([r, j]) => "
        "({g: groups(r, j), s: summary(r, j)}))));"
    )
    return t17.node(t17.core() + "\n" + js)


def _assert_groups(pairs: list[list[str]], expected: list[dict]) -> None:
    results = _groups(pairs)
    assert len(results) == len(expected)
    for got, want in zip(results, expected, strict=True):
        assert got == want, (got, want)
        assert set(got) == {"must", "nice"}
        for part in got.values():
            assert set(part) == {"have", "missing"}


def test_groups_of_the_spec_example() -> None:
    jobs = [
        TC212_JOB,
        "We need Python.\nAWS is a plus.",
        "Must know Python.\nPython preferred, Git preferred.",
    ]
    _assert_groups(
        [[TC212_RESUME, job] for job in jobs],
        [
            _expected(
                must_have=["Python"],
                must_missing=["Kubernetes", "SQL"],
                nice_have=["Docker"],
                nice_missing=["AWS"],
            ),
            _expected(must_have=["Python"], nice_missing=["AWS"]),
            _expected(must_have=["Python"], nice_missing=["Git"]),
        ],
    )


def test_every_marker() -> None:
    pairs: list[list[str]] = []
    expected: list[dict] = []
    for marker in MARKERS:
        for variant in (marker, marker.upper(), marker.replace(" ", "  ")):
            pairs.append(["", f"Python\nDocker {variant}"])
            expected.append(_expected(must_missing=["Python"], nice_missing=["Docker"]))
            pairs.append(["", f"{variant}\nDocker"])
            expected.append(_expected(nice_missing=["Docker"]))
    _assert_groups(pairs, expected)


def test_markers_are_whole_words() -> None:
    pairs: list[list[str]] = []
    expected: list[dict] = []
    for marker in MARKERS:
        for job in (f"x{marker}\nDocker", f"{marker}x\nDocker"):
            pairs.append(["", job])
            expected.append(_expected(must_missing=["Docker"]))
    _assert_groups(pairs, expected)


def test_section_ends() -> None:
    ends = [
        "Responsibilities:",
        "Responsibilities: ",
        "What you must bring",
        "REQUIRED",
        "Key Requirements",
    ]
    _assert_groups(
        [["", f"Nice to have\nDocker\n{end}\nSQL"] for end in ends],
        [_expected(must_missing=["SQL"], nice_missing=["Docker"]) for _ in ends],
    )


def test_section_goes_on() -> None:
    ends = [
        "",
        "Our team is friendly",
        "Mustard fans",
        "Preferred requirements:",
        "Must know Python:",
    ]
    pairs = [["", f"Nice to have\nDocker\n{end}\nSQL"] for end in ends]
    expected = [_expected(nice_missing=["Docker", "SQL"]) for _ in ends]
    expected[-1] = _expected(nice_missing=["Docker", "Python", "SQL"])
    _assert_groups(pairs, expected)


def test_section_ends_with_windows_line_ends() -> None:
    job = "\r\n".join(["Nice to have:", "Docker", "Duties:", "SQL"])
    _assert_groups(
        [["", job]],
        [_expected(must_missing=["SQL"], nice_missing=["Docker"])],
    )


def test_marker_beside_a_skill_is_one_line() -> None:
    _assert_groups(
        [["", "Nice to have: Docker\nAWS"]],
        [_expected(must_missing=["AWS"], nice_missing=["Docker"])],
    )


def test_must_have_wins() -> None:
    jobs = [
        "Kubernetes\nNice to have:\nk8s, Docker",
        "Nice to have:\nDocker\nRequirements:\nDocker",
        "Docker is a plus\nDocker preferred",
    ]
    expected = [
        _expected(must_missing=["Kubernetes"], nice_missing=["Docker"]),
        _expected(must_missing=["Docker"]),
        _expected(nice_missing=["Docker"]),
    ]
    _assert_groups([["", job] for job in jobs], expected)


def test_name_over_a_line_end() -> None:
    jobs = [
        "SQL\nMachine\nlearning is a plus.\nPython",
        "Excel\nin teams\nPython",
    ]
    expected = [
        _expected(must_missing=["SQL", "Python"], nice_missing=["Machine learning"]),
        _expected(must_missing=["Python"]),
    ]
    _assert_groups([["", job] for job in jobs], expected)


def test_groups_without_listed_skills() -> None:
    empty = _expected()
    _assert_groups(
        [["", "Nice to have: a friendly person."], ["", ""]],
        [empty, empty],
    )


def test_groups_agree_with_summary() -> None:
    fields = [
        next(name for name in names if not name.startswith("~")).lstrip("=")
        for names in match.load_skills()
    ]
    pairs: list[list[str]] = []
    kinds: list[str] = []
    for field in fields:
        for job, kind in ((field, "must"), (f"Nice to have:\n{field}", "nice")):
            for resume in (field, ""):
                pairs.append([resume, job])
                kinds.append(kind)
    results = _groups_and_summary(pairs)
    assert len(results) == len(pairs)
    for kind, got in zip(kinds, results, strict=True):
        g, s = got["g"], got["s"]
        missing = [item["name"] for item in s["missing"]]
        if kind == "must":
            assert g["must"] == {"have": s["have"], "missing": missing}
            assert g["nice"] == {"have": [], "missing": []}
        else:
            assert g["nice"] == {"have": s["have"], "missing": missing}
            assert g["must"] == {"have": [], "missing": []}


def test_groups_keep_the_order() -> None:
    job = "AWS, Git\nDocker, SQL\nNice to have:\nKubernetes, Linux"
    _assert_groups(
        [["Git, SQL", job]],
        [
            _expected(
                must_have=["Git", "SQL"],
                must_missing=["AWS", "Docker"],
                nice_missing=["Kubernetes", "Linux"],
            )
        ],
    )


def test_long_job() -> None:
    job = "Requirements:\nPython\nNice to have:\nDocker\n" * 2500
    _assert_groups(
        [["", job]],
        [_expected(must_missing=["Python"], nice_missing=["Docker"])],
    )
    steps = (
        'elements.resume.value = "x";\n'
        f"elements.job.value = {json.dumps(job)};\n"
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    tree = t17._run_page(steps)
    rows_lists = [entry for entry in tree if entry[0] == "ul" and entry[1] == "rows"]
    assert len(rows_lists) == 2
    for rows, name in zip(rows_lists, ["Python", "Docker"], strict=True):
        assert rows[3] == [
            ["li", "", "", [["span", "chip miss", name, []], ["p", "", t17._step(name), []]]]
        ]


def test_two_sections_view() -> None:
    steps = (
        f"elements.resume.value = {json.dumps(TC212_RESUME)};\n"
        f"elements.job.value = {json.dumps(TC212_JOB)};\n"
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    tree = t17._run_page(steps)
    expected = [
        ["p", "score", "40%", []],
        ["p", "count", "2 of 5 skill words matched. This is not a fit score.", []],
        ["h2", "", "Must-have skills", []],
        ["h3", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Python", []]]],
        ["h3", "", "Missing", []],
        [
            "ul",
            "rows",
            "",
            [
                ["li", "", "", [["span", "chip miss", "Kubernetes", []], ["p", "", t17._step("Kubernetes"), []]]],
                ["li", "", "", [["span", "chip miss", "SQL", []], ["p", "", t17._step("SQL"), []]]],
            ],
        ],
        ["h2", "", "Nice-to-have skills", []],
        ["h3", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Docker", []]]],
        ["h3", "", "Missing", []],
        [
            "ul",
            "rows",
            "",
            [["li", "", "", [["span", "chip miss", "AWS", []], ["p", "", t17._step("AWS"), []]]]],
        ],
    ]
    assert tree == expected


def test_only_nice_skills_view() -> None:
    steps = (
        'elements.resume.value = "Docker";\n'
        f"elements.job.value = {json.dumps('Nice to have:\nDocker')};\n"
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    tree = t17._run_page(steps)
    assert tree == [
        ["p", "score", "100%", []],
        ["p", "count", "1 of 1 skill words matched. This is not a fit score.", []],
        ["h2", "", "Must-have skills", []],
        ["p", "", "none", []],
        ["h2", "", "Nice-to-have skills", []],
        ["h3", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Docker", []]]],
        ["h3", "", "Missing", []],
        ["p", "", "none", []],
    ]


def test_marker_without_a_nice_skill_view() -> None:
    steps = (
        'elements.resume.value = "Python";\n'
        f"elements.job.value = {json.dumps('Python\nA bonus is paid yearly.')};\n"
        "elements.compare.handlers.click();\n"
        "process.stdout.write(JSON.stringify(dump()));\n"
    )
    tree = t17._run_page(steps)
    texts = t17._texts(tree)
    assert "Must-have skills" not in texts
    assert "Nice-to-have skills" not in texts
    assert tree == [
        ["p", "score", "100%", []],
        ["p", "count", "1 of 1 skill words matched. This is not a fit score.", []],
        ["h2", "", "You have", []],
        ["ul", "chips", "", [["li", "chip have", "Python", []]]],
        ["h2", "", "Missing", []],
        ["p", "", "none", []],
    ]


def test_sections_are_replaced() -> None:
    steps = (
        "const onCompare = elements.compare.handlers.click;\n"
        "const onSample = elements.sample.handlers.click;\n"
        f"elements.resume.value = {json.dumps(TC212_RESUME)};\n"
        f"elements.job.value = {json.dumps(TC212_JOB)};\n"
        "onCompare();\n"
        "const first = dump();\n"
        "onSample();\n"
        "const second = dump();\n"
        "process.stdout.write(JSON.stringify([first, second]));\n"
    )
    first, second = t17._run_page(steps)
    assert "Must-have skills" in t17._texts(first)
    texts = t17._texts(second)
    assert "Must-have skills" not in texts
    assert "Nice-to-have skills" not in texts
    assert texts.count("You have") == 1
    assert any(entry[2] == "You have" and entry[0] == "h2" for entry in second)
