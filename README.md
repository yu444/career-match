# Which of a job's skills does your resume name?

Paste your resume and a job ad, and see the skills you have and the ones you miss. Free, no account, and your text
stays on your device.

**First steps**

1. Open **https://yu444.github.io/career-match/** on your phone or computer. Nothing to download or install.
2. Or keep a copy: on this GitHub page choose **Code**, then **Download ZIP**, unzip it and double-click
   `career/web/match.html`.
3. Tap **Try a sample**, then paste your own resume and a job ad.

<img src="screenshot.png" width="320" alt="A sample result: 57%, 4 of 7 skill words matched, chips for skills you have and skills missing">

## Or use it in a terminal

You need Python 3.12.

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
python -m career match --paste             # no files: paste both texts, END after each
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
that follows `prompts/orchestrator.md`.

The second half needs an AI agent that can read files and run commands, such as Claude Code with your own Claude
subscription or Anthropic API key. You check and submit every application yourself.

The only network calls are job-board fetches you ask for (Greenhouse, Lever, Ashby, Adzuna).
