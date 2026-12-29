# AI support chatbot (demo)

**Live demo:** https://ai-support-chatbot-subf.onrender.com/

The first visit can take about a minute, because the free server sleeps when nobody is using it.

A website chat that answers customers from a company's own help documents, shows
where each answer came from, and passes the customer to a person when it is not sure.

Tidewell Plumbing & Heating is a made-up company. This is a portfolio demo, not client work.

## What it does

- Answers only from the files in `docs/`, with a link to the exact section
- Blocks any reply containing a price, percentage or phone number that is not in its sources
- Hands over to a person when unsure, when asked, or when the AI fails, and collects contact details
- Gives a fixed safety message for gas smells, without waiting for the AI
- Saves every enquiry first, then sends it to n8n for Google Sheets and email. If n8n is down, it tries again every minute
- Never saves the same enquiry twice
- Limits messages per visitor to protect the AI bill

## Start it

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py
```

Open the address shown in the terminal. Without an AI key it quotes the closest help section word for word.

## Turn on AI answers

1. Copy `.env.example` to `.env`.
2. Free option: create a key at https://console.groq.com/keys and paste it after `GROQ_API_KEY=`.
   Paid option: leave that empty and paste a key from https://platform.claude.com after `ANTHROPIC_API_KEY=`.
3. Restart, then run the accuracy check below.

Groq's free plan (checked December 2026) allows 100 AI replies a day, 10 a minute, shared by all visitors. Past the
limit, the bot offers the contact form instead. That suits a demo. For a client's live site, use a paid plan on the
client's own account.

Never put `.env` in GitHub or send it to anyone.

## Change what it knows

Edit the `.md` files in `docs/`. Each `## Heading` is one section that can be quoted. Use the words
customers use, and keep each section about one thing. Changes apply straight away.

## Connect Google Sheets and email (n8n)

1. Create a Google Sheet with a tab named `Enquiries` and this first row:
   `Enquiry ID`, `Received`, `Name`, `Contact`, `Question`
2. In n8n, import `n8n/enquiry-to-sheets.json`.
3. In the first step, create a Header Auth credential. Name: `X-Webhook-Secret`. Value: a long random text.
4. In the Sheets step, connect Google and paste the sheet's link. In the Gmail step, connect Gmail and set your email address.
5. Publish the workflow and copy the webhook's Production URL.
6. In `.env`, set `ENQUIRY_WEBHOOK_URL` to that URL and `ENQUIRY_WEBHOOK_SECRET` to the same random text. Restart.

## Put it on another website

Add this before `</body>`, and list that website in `ALLOWED_ORIGINS` in `.env`:

```html
<script src="https://YOUR-SERVER/widget.js" defer></script>
```

Behind a hosting proxy, start uvicorn with its proxy-header settings so the message limit counts each visitor separately.

## Check it

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python eval\run_eval.py
```

The first checks the code and costs nothing. The second asks the 24 questions in `eval/questions.json`
and reports how many were right. With a key set, it makes about 20 AI calls (about 3 minutes on the free plan).

## Files

| File | Job |
|---|---|
| `app/knowledge.py` | Reads the documents and finds matching sections |
| `app/ai.py` | Talks to Groq or Claude |
| `app/answer.py` | Writes the reply and checks it |
| `app/main.py` | Web server, message limits, delivery to n8n |
| `app/store.py` | Saves chats and enquiries in `data/chatbot.db` |
| `static/widget.js` | The chat window |
| `static/index.html` | The demo website |
