# MedVerify

**Paste a health claim or a link and get a credibility score with the reasoning behind it.**

<!-- Demo: add a GIF or screenshot here -->

## How it works

1. **Read the input.** Accepts plain text, or fetches the article behind a URL.
2. **Extract medical terms** with spaCy.
3. **Judge the claim.** Gemini returns a structured verdict: supported, contradicted or neutral.
4. **Weigh the source.** Links to sites such as NIH, WHO and CDC are trusted more than social media; plain text is assessed on its writing style.
5. **Score it** from 0 to 100, with a one-sentence explanation.

## Tech stack

Flask · spaCy · Google Gemini · MongoDB · React · Vite · Tailwind CSS

## Run it

**Backend**

```bash
cd backend
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

Create `backend/.env`:

```
GEMINI_API_KEY=your-key
MONGO_URI=your-mongodb-connection-string
```

```bash
python app.py
```

**Frontend**

```bash
cd frontend
npm install
npm run dev
```

**API:** `POST /medverify/check` with `{"input": "claim or URL"}`

## Roadmap

- [ ] Ground verdicts in live search results with citations
- [ ] Connect sign-up and login to the backend
- [ ] Automated tests
- [ ] Hosted demo

## Team

Built by [Saarthak Nigam](https://github.com/BlazingDeveloper) and Vaibhav Mahiwal.

> MedVerify is a prototype, not medical advice.
