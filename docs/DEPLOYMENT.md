# Deploying PolicyPilot (free tier)

**Choice: SnapDeploy (app) + Neon (database).** Both are free and need no card.

| Option | Why / why not |
|---|---|
| **SnapDeploy** ✅ | Free, **no card**, runs our Docker image as is (512 MB RAM, 0.25 vCPU, 100 hours a month; the app uses about 200 MB). Sleeps after ~15 minutes idle, so the first visit then takes 60-90 seconds. |
| **Neon free PostgreSQL** ✅ | Real Postgres with the pgvector extension, free plan doesn't expire. |
| Render free web service | Builds our `Dockerfile` straight from GitHub (`render.yaml` is included), but it now asks for a card even for the free plan. |
| Hugging Face Spaces | Docker Spaces now need a paid plan. |
| Google Cloud Run | Needs a billing account / card even for the free tier. |
| Vercel / Netlify | Built for static sites and serverless functions, not a long-running FastAPI + Docker app. |

## Steps: SnapDeploy + Neon
1. **Neon**: sign up at neon.tech, create a project (we use **AWS Asia Pacific (Singapore)**) and copy the connection string (`postgresql://...neon.tech/neondb?sslmode=require`). PolicyPilot runs `CREATE EXTENSION vector` itself on first start.
2. **Build the image for ARM64** (SnapDeploy runs ARM64 machines). With Docker Desktop, from a clean copy of the repository:
   ```
   docker buildx build --platform linux/arm64 -t policypilot:arm64 --load .
   docker save policypilot:arm64 | gzip > policypilot-arm64.tar.gz
   ```
   The image is about 110 MB. Building on a normal (x86) laptop emulates ARM64, so it is slower than usual.
3. **SnapDeploy**: sign up at snapdeploy.dev, then *Deploy → Upload a Docker image* and upload the `.tar.gz`. Container name `policypilot`, **Application Port `8000`** (check it: scrolling over the box changes the number), size **Small** (free). Deploy.
4. Open the container's settings (⚙) → **Environment Variables** and add: `DATABASE_URL` (the Neon string), `GEMINI_API_KEY` (from a **separate Google AI Studio project used only by the live site**, so development and evaluation never use up the visitors' daily quota; leave it out to run on the offline engine), `JWT_SECRET` (a long random string) and `SEED_DEMO=true` (loads the three demo companies). Saving restarts the app (2-3 minutes). The app is at `https://policypilot-<id>.containers.snapdeploy.app`. On the first start it answers at once and loads the demo companies in the background with the offline engine (no Gemini requests); `/api/health` shows `"setup": "done"` when finished.
5. To update the live site, build a new image and use *Upload new version* on the container's card (keeps the address and environment values). Note the limit of 5 deploys per 12 hours, failed builds included.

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
- Health check: `https://<your-app>/api/health` shows the database type, AI mode and whether Gemini is available right now.
- On Render, every push to GitHub redeploys automatically. On SnapDeploy (image upload), upload a new image instead.
