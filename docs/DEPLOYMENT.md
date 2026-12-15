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
2. **Neon**: sign up at neon.tech, then create a project (region: Singapore/Mumbai if offered). Copy the connection string (`postgresql://...neon.tech/neondb?sslmode=require`). PolicyPilot runs `CREATE EXTENSION vector` itself on first start.
3. **Render**: sign up at render.com with GitHub, then *New → Blueprint* → pick the repo. Render reads `render.yaml`.
   - Paste the Neon string as `DATABASE_URL`.
   - Optionally paste `GEMINI_API_KEY` (from aistudio.google.com/apikey). Leave it empty for demo mode.
   - `JWT_SECRET` is generated for you.
4. Wait for the build (~5 min). Open the URL; the three demo companies are seeded on first start.

## After deploying
- `SHOW_DEMO_ACCOUNTS=true` shows demo logins on the login page (good for a portfolio demo). For a real company, set it to `false` and `SEED_DEMO=false`.
- Health check: `https://<your-app>.onrender.com/api/health` shows the database type and AI mode.
- Every push to GitHub redeploys automatically.
