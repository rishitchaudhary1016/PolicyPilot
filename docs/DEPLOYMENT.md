# Deploying PolicyPilot (free tier)

**Choice: Hugging Face Spaces (app) + Neon (database).** Render is the alternative.

| Option | Why / why not |
|---|---|
| **Hugging Face Spaces (Docker)** ✅ | Free, **no card**, runs our `Dockerfile` as is, 2 vCPU / 16 GB RAM. Sleeps after 48 hours without visitors (first visit then takes about a minute). |
| Render free web service | Builds our `Dockerfile` straight from GitHub, gives a public `https://...onrender.com` link, but it now asks for a card even for the free plan. Downside: it sleeps after ~15 minutes idle, so the first visit takes ~50 seconds. |
| **Neon free PostgreSQL** ✅ | Real Postgres with the pgvector extension, free plan doesn't expire. (Render's own free Postgres is deleted after 30 days.) |
| Google Cloud Run | Excellent, but needs a billing account / card even for the free tier. |
| Vercel / Netlify | Built for static sites and serverless functions, not a long-running FastAPI + Docker app. |

## Steps: Hugging Face Spaces + Neon
1. **Neon**: create a project in **AWS Asia Pacific (Singapore)** and copy the connection string (see step 2 below).
2. **Hugging Face**: sign up at huggingface.co, then *New Space*: name `policypilot`, SDK **Docker** (blank template), hardware **CPU basic (free)**, public.
3. In the Space, open *Settings → Variables and secrets* and add three **secrets**: `DATABASE_URL` (the Neon string), `GEMINI_API_KEY`, `JWT_SECRET` (a long random string).
4. Push the code. A Space needs a settings header at the top of its README and Git LFS for binary files (the sample PDF/DOCX), so the Space gets a one-commit snapshot of `main` with both added:
   ```
   git clone . ../pp-space && cd ../pp-space && rm -rf .git && git init -b main
   git lfs track "*.pdf" "*.docx"
   # put the header from the Hugging Face docs (sdk: docker, app_port: 8000) at the top of README.md
   git add -A && git commit -m "Deploy" && git push --force https://huggingface.co/spaces/<user>/policypilot main
   ```
   Git asks for your Hugging Face username and an access token with *write* permission.
5. The Space builds the Docker image (about 5 minutes). The app is at `https://<user>-policypilot.hf.space`. The Space page can show it in a frame because the app allows framing from huggingface.co only when it runs in a Space.

## Steps: Render + Neon (about 15 minutes, all in your browser)
1. **Push the project to GitHub** (a public or private repo). GitHub Actions runs the tests automatically.
2. **Neon**: sign up at neon.tech, then create a project in **AWS Asia Pacific (Singapore)**, the same region as the Render service (`render.yaml`), so every database query is a short hop. Copy the connection string (`postgresql://...neon.tech/neondb?sslmode=require`). PolicyPilot runs `CREATE EXTENSION vector` itself on first start.
3. **Render**: sign up at render.com with GitHub, then *New → Blueprint* → pick the repo. Render reads `render.yaml`.
   - Paste the Neon string as `DATABASE_URL`.
   - Paste `GEMINI_API_KEY`: create it in a **separate Google AI Studio project used only by the live site**, so development and evaluation can never use up the visitors' daily quota. Leave it empty to run on the offline engine.
   - `JWT_SECRET` is generated for you.
4. Wait for the build (~5 min). Open the URL; the three demo companies are seeded on first start.

## After deploying
- `DEMO_ENABLED=true` shows "Try the live demo" on the login page: each visitor gets a private copy of a demo company for 24 hours (expired copies are deleted automatically). For a real company, set `DEMO_ENABLED=false` and `SEED_DEMO=false`.
- `GEMINI_DAILY_BUDGET` (default 18) is the number of requests per chat model per day the app allows itself. Set it a little under the limit AI Studio shows for your project. When it is used up, answers come from the offline engine (with a badge saying so) until midnight US Pacific time.
- Health check: `https://<your-app>.onrender.com/api/health` shows the database type, AI mode and whether Gemini is available right now.
- Every push to GitHub redeploys automatically.
