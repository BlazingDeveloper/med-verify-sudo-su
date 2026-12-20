# MedVerify

**Paste a health claim or a link and get a credibility score with the reasoning behind it.**

<!-- Demo: add a GIF or screenshot here -->

## How it works

1. **Read the input.** Accepts plain text, or fetches the article behind a URL.
2. **Extract medical terms** with spaCy.
3. **Judge the claim.** Gemini compares it with medical consensus and returns a structured verdict: supported, contradicted or neutral. It relies on what the model knows; it doesn't search the web.
4. **Weigh the source.** Links to sites such as NIH, WHO and CDC are trusted more than social media. Pasted text is assessed on its writing style.
5. **Score it** from 0 to 100, with a one-sentence explanation.

Sign up to keep a history of your checks and submit claims of your own.

## Tech stack

Flask · spaCy · Google Gemini · MongoDB · React · Vite · Tailwind CSS

## Run it

You need Python 3.10+, Node.js 22+ and a MongoDB database.

**Backend**

```bash
cd backend
pip install -r requirements.txt
python -m spacy download en_core_web_sm
cp .env.example .env   # then fill it in
python app.py
```

**Frontend**, in a second terminal

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Test it

The tests use stand-ins for Gemini and MongoDB, so they need no keys.

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/signup`, `/login`, `/logout` | Accounts |
| GET | `/me` | Who is signed in |
| POST | `/medverify/check` | Check a claim: `{"input": "claim or URL"}` |
| GET | `/medverify/history` | Your past checks |
| GET, POST | `/medverify/submissions` | Your submitted claims |

Everything under `/medverify` needs a sign-in.

## Roadmap

- [ ] Ground verdicts in live search results with citations
- [ ] Hosted demo

## Team

Built by [Saarthak Nigam](https://github.com/BlazingDeveloper) and Vaibhav Mahiwal.

> MedVerify is a prototype, not medical advice.
