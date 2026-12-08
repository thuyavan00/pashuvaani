# Put PashuVaani online (Render, free)

The app needs a long-running Python server, ffmpeg and a database file, so it runs as a Docker container.
Render's free web service runs Docker containers (512 MB RAM; the app uses about 90 MB). Vercel and
Cloudflare Pages only run short serverless functions and static sites; Hugging Face now offers only
ZeroGPU (for Gradio AI apps) for free.

What goes online: the app plus a copy of `data/` (every case, chat, voice note and photo), so the live demo
looks exactly like the local app. That copy lives in its own GitHub repo (`deploy/live/`, can be private),
never in the main pashuvaani repo. API keys are not in any repo: Render asks for them and keeps them secret.

## 1. Make the live repo (once)

1. Create an empty repo at https://github.com/new, for example `pashuvaani-live`. Private is fine. Do not
   add a README.
2. In PowerShell, in the pashuvaani folder:

```powershell
uv run python deploy/make_live.py
cd deploy/live
git add -A
git commit -m "Live demo data"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/pashuvaani-live.git
git push -u origin main
```

## 2. Deploy on Render (once)

1. Sign up at https://dashboard.render.com with **GitHub**, and allow it to see the `pashuvaani-live` repo.
2. **New → Blueprint**, pick `pashuvaani-live`. Render reads `render.yaml` (one free Docker web service).
3. It asks for `GEMINI_API_KEY` and `SARVAM_API_KEY`: paste your keys. Click **Deploy Blueprint**.
4. The first build takes about 5 minutes. The app is then at `https://pashuvaani-XXXX.onrender.com`
   (shown at the top of the service page). Use that link for the submission.

## Update it later

```powershell
uv run python deploy/make_live.py
cd deploy/live
git add -A
git commit -m "Update"
git push
```

Render rebuilds by itself on every push.

## How it behaves online

- With the keys set, everything works: AI replies, Tamil voice, doctor replies.
- Without keys (or once the free credits run out), the app still runs and shows a **Live demo** notice;
  anyone can tap **🔑 API keys** in the menu and paste their own free Gemini key. That key stays in their
  browser and is sent only with their own requests; the server never stores it.
- The free service sleeps after 15 minutes without visitors; the next visit wakes it in about a minute.
  Open the link yourself shortly before the judges look.
- On every restart or redeploy it comes back to the uploaded data. Anything tried on the live demo is not kept.
