# Deploying PolicyPilot (free tier)

**Choice: Render (app) + Neon (database).**

| Option | Why / why not |
|---|---|
| **Render free web service** ✅ | Builds our `Dockerfile` straight from GitHub, gives a public `https://...onrender.com` link, no credit card. Downside: it sleeps after ~15 minutes idle, so the first visit takes ~50 seconds. |
| **Neon free PostgreSQL** ✅ | Real Postgres with the pgvector extension, free plan doesn't expire. (Render's own free Postgres is deleted after 30 days.) |
| Google Cloud Run | Excellent, but needs a billing account / card even for the free tier. |
| Vercel / Netlify | Built for static sites and serverless functions, not a long-running FastAPI + Docker app. |

## Steps (about 15 minutes, all in your browser)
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
