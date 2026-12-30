# Which of a job's skills does your resume name?

Try it in two minutes. You need Python 3.12. No account, nothing is uploaded.

Download it with git:

```sh
git clone https://github.com/yu444/career-match.git
cd career-match
```

Or without git: on the GitHub page choose **Code**, then **Download ZIP**, unzip it and open a terminal in that folder.

```sh
python -m pip install .
python -m career match --demo              # a sample result
python -m career match resume.txt job.txt  # your own: plain text or Word (.docx)
```

On Windows, write `py -3.12` instead of `python`. The demo prints:

```
match: 4/7 skills (57%)
have: Python, SQL, Docker, Git
missing: Kubernetes, AWS, React.js
```

It counts skill words from a fixed list (`career/skills.txt`). It does not judge how well you fit the job.
Add a missing skill to your resume only if you really have it.

A skill missed or wrong? Tell us at https://github.com/yu444/career-match/issues (a public page, needs a GitHub
account: do not paste your resume there).

## The rest of the tool

`career` also keeps a job search in plain files on your computer: found roles, your decisions, resume drafts and
interview notes. Start with `python -m career init`, then `python -m career next`. The writing is done by an AI agent
that follows `prompts/orchestrator.md`; every application is submitted by you.

The only network calls are job-board fetches you ask for (Greenhouse, Lever, Ashby, Adzuna).
