# JobMatch AI

Compare a resume with a job posting, see which requirements the resume actually
supports, and get a tailored resume and cover letter without invented experience.

JobMatch AI is a [Streamlit](https://streamlit.io) web app. All AI work runs on a
**local model through [Ollama](https://ollama.com)**, so resumes are processed on
the machine running the app and are never sent to an AI company.

## Features

- **Resume reading**: PDF, DOCX or TXT. Finds the contact details, summary,
  skills, experience, education, projects, certifications and languages, and keeps
  any other section (awards, interests, and so on) word for word. It also handles
  quirks of designed PDFs, such as ligatures, a name and title glued onto one
  line, and headings that come out with spaces inside words ("SOFT SKI LLS").
- **Job posting analysis**: paste a job description. It is split into sections,
  and requirements are taken only from the qualification parts, not from the
  company blurb or the benefits.
- **Match score with evidence**: each requirement is marked as matched, partially
  matched, missing or unknown, with the resume lines that back it up. Matching combines exact rules with
  meaning-based similarity (embeddings), so "compositing in Nuke" can support a
  requirement worded differently.
- **Improve your match**: for a missing or partial requirement, describe the
  experience you have that the resume leaves out. The score is then recalculated,
  with a before-and-after comparison.
- **Tailored documents**: a one-page resume and a cover letter, as PDFs. Each
  claim is checked against the original resume and your answers, so the
  documents do not add experience you never stated.
- **Results in tabs**: Overview, Improve, Docs, Requirements, and Parsed (what was
  read from each document). The layout works on phones, and the theme follows
  the viewer's light or dark setting.
- **Feedback**: visitors can send feedback or change requests from the header.
  Messages are saved locally and can also be emailed through Gmail.
- **Optional public sharing**: a password-protected copy can be shared through
  [Tailscale Funnel](https://tailscale.com/kb/1223/funnel). See
  [README_SHARING.md](README_SHARING.md).

## Requirements

- **Python 3.14** (the version the app is developed and tested with)
- **Ollama** with two models:
  - `qwen3:8b` (about 5 GB) reads resumes and job posts and writes the documents
  - `nomic-embed-text` (about 0.3 GB) does the meaning-based matching
- Enough memory for an 8-billion-parameter model. A GPU is strongly recommended:
  with one, an analysis takes about 30 seconds.

## Setup

1. **Clone the repository**

   ```bash
   git clone https://github.com/ItsTochi-sys/Jobmatch-Ai.git
   cd Jobmatch-Ai
   ```

2. **Create a virtual environment and install the dependencies**

   Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   macOS / Linux:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

3. **Install Ollama and the models**

   Install Ollama from <https://ollama.com/download>, then:

   ```bash
   ollama pull qwen3:8b
   ollama pull nomic-embed-text
   ```

4. **Point the app at Ollama**

   The app expects Ollama at `http://127.0.0.1:12000`, not Ollama's default port
   11434. Either run Ollama on port 12000 by setting this environment variable
   before starting it:

   ```bash
   OLLAMA_HOST=127.0.0.1:12000
   ```

   or tell the app to use the default port instead:

   ```bash
   JOBMATCH_OLLAMA_HOST=http://127.0.0.1:11434
   ```

## Running the app

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open <http://localhost:8501>. Upload a resume, paste a job description and
press **Analyze match**.

Without a password configured the app is open to anyone who can reach it, which
is fine on your own computer. To require one, see [Configuration](#configuration).

## Configuration

| Setting | Where | Purpose |
|---|---|---|
| `JOBMATCH_MODEL` | environment variable | Main model (default `qwen3:8b`) |
| `JOBMATCH_EMBEDDING_MODEL` | environment variable | Embedding model (default `nomic-embed-text`) |
| `JOBMATCH_OLLAMA_HOST` | environment variable | Ollama address (default `http://127.0.0.1:12000`) |
| `JOBMATCH_PASSWORD` | environment variable | Password visitors must enter (overrides `app_password`) |
| `app_password` | `.streamlit/secrets.toml` | Password visitors must enter |
| `[feedback]` | `.streamlit/secrets.toml` | Gmail address and app password for feedback emails |
| Theme | `.streamlit/config.toml` | Fonts, colors, light and dark mode |
| About text | `config/about.md` | The **About** panel in the header |

`.streamlit/secrets.toml` is git-ignored and must never be committed. Example:

```toml
app_password = "choose-a-password"

[feedback]
gmail_address = "you@gmail.com"
gmail_app_password = "abcd efgh ijkl mnop"   # a Google App Password, not your Gmail password
```

## Tests

```powershell
.\.venv\Scripts\python.exe run_regression_tests.py
```

This runs the regression suite listed in `run_regression_tests.py` and stops at
the first failure. GitHub runs the same suite on every push
([.github/workflows/tests.yml](.github/workflows/tests.yml)). Each test can also be run on its own, for example
`python -m tests.test_matcher`. The tests use fictional resumes and do not need
Ollama.

## Project structure

```text
app.py                  Streamlit app: page, access gate, results tabs
ai/                     Ollama client (qwen.py) and data models (schemas.py)
resume/                 Resume text extraction, section detection, profile
                        extraction, tailored resume generation
jobs/                   Job posting sections, requirement analysis, matching,
                        semantic similarity and review
candidate/              Candidate answers that update requirements and re-match
cover_letter/           Cover letter generation and claim checks
documents/              PDF output for the resume and cover letter
feedback/               Feedback storage and optional Gmail sending
security/               Upload safety checks and the open-access window
config/                 App settings and the About text
tests/                  Regression tests (fictional data)
scripts/                Evaluation scripts for matching quality
data/                   Sample job postings and evaluation sets
Start-PublicDemo.ps1    Starts the password-protected public copy (Windows)
Open-PublicDemo.ps1     Lets everyone in without the password for a set time
Update-JobMatch.ps1     Tests, commits, pushes and restarts running copies (Windows)
```

## Privacy

- Resumes and job posts are processed by the local Ollama model. Nothing is sent
  to an external AI service.
- Every upload is checked before it is opened: real file type, no macros or
  scripts, and a Microsoft Defender scan. See [README_SHARING.md](README_SHARING.md).
- Uploaded files and generated PDFs are written only to temporary files and
  deleted right after use. Each visitor's results stay in their own browser
  session.
- Error details are logged to `data/logs/app_errors.log` without any resume or
  job content. Feedback is saved to `data/feedback/`. Both folders are git-ignored,
  as are real resumes and anything parsed from them.

## Sharing the app

To share it from your own computer with a public HTTPS link and a password, see
[README_SHARING.md](README_SHARING.md). The link works only while the computer is
on and the sharing script is running.

## Project website

A static landing page for the project lives in [site/](site/) and is hosted on
Vercel at <https://jobmatch-ai-gray.vercel.app>. It does not run the app; its
"Open the live demo" button links to the shared copy. Vercel is connected to
this repository: a push to `main` that changes `site/` redeploys the page, and
pushes that only touch the app are skipped.

## License

[MIT](LICENSE) © 2026 Jaswanth Gogineni
