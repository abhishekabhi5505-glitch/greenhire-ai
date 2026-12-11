# Put GreenHire online for free, serverless (Vercel + Neon + Upstash)

No payment card, no server that runs all day. You sign up for three free services and click through their
websites; nothing needs a terminal. Plan for about 40 minutes.

| Service | What it runs | Free plan |
|---|---|---|
| **Vercel** (Hobby) | The website and the API, as two projects | Free, no card. For personal, non-commercial use |
| **Neon** | The Postgres database, with pgvector | Free, no card. Does not expire |
| **Upstash** | Redis (rate limits) and QStash (background jobs and the 30 minute schedule) | Free, no card |

The Render setup (`render.yaml`, [DEPLOY_RENDER.md](DEPLOY_RENDER.md)) still works. This is a separate way to run
the same code.

## How it fits together

```
Browser ──> greenhire.vercel.app (Next.js) ──/api/v1──> greenhire-api.vercel.app (FastAPI) ──> Neon Postgres
                                                              │  ▲                         └──> Upstash Redis
                                                     publish  ▼  │ calls back
                                                         Upstash QStash  (every 30 min: /internal/cron)
```

- The website forwards `/api/v1` to the API, so your login cookie stays on the website's own address.
- There is no Celery worker. When you press **Run now**, the API hands the job to QStash, and QStash calls the API
  back so the job gets its own function run (up to 5 minutes).
- A QStash schedule calls the API every 30 minutes. That sends hourly alerts and starts every user schedule that
  is due.
- A function on the free plan is stopped after 5 minutes, so every long job stops itself after 4 minutes and
  keeps what it finished. Discovery, verification and company research all work oldest first, so the next run
  picks up where the last one stopped.
- Uploaded CV files are kept in the database (a function has no lasting disk).
- Database migrations run by themselves when the API starts.

## What you get, and the limits

| | Serverless (this guide) | Render free | Render paid |
|---|---|---|---|
| Cost | $0 | $0 | about $13 a month |
| Card | Not needed | Not needed | Needed |
| Site after a quiet spell | First click takes a few seconds | First click takes about a minute | Always on |
| Scheduled searches and alerts | Run on their own (checked every 30 minutes) | Only with **Run now** | Run on time |
| Uploaded CVs | Kept (in the database), up to 4 MB each | Lost on restart | Kept |
| Database | Kept, 1 GB | Deleted after 30 days | Kept |

Free plan numbers, checked on 11 December 2026. They change, so look again if something stops working:

- **Vercel Hobby**: 1 million function calls, 4 hours of active CPU, 360 GB-hours of memory and 100 GB of traffic a
  month. A function runs for at most 300 seconds. Request bodies are capped at 4.5 MB (that is why CVs are capped at
  4 MB here). If you go over, that feature pauses until 30 days have passed; you are never charged.
- **Neon Free**: 100 compute hours a month, 1 GB of storage per project, the database sleeps after 5 minutes
  without queries (the next query wakes it in under a second). The 30 minute schedule keeps it awake about a fifth
  of the time, roughly 40 of the 100 hours.
- **Upstash Redis Free**: 500,000 commands a month, 250 MB. **QStash Free**: 1,000 messages a day, 10 schedules,
  and it waits up to 15 minutes for an answer. The 30 minute schedule uses 48 messages a day.

Things that are different from the Docker version:

- **Run now** starts the job within a few seconds, but a big run can stop at the 4 minute limit. The run then shows
  a warning like "Stopped early at the time limit" under **Admin > Runs**, and the next run continues.
- Scheduled runs happen within 30 minutes of their set time, not to the minute.
- Vercel keeps only 1 hour of logs on the free plan. Errors are still saved in **Admin > Errors**.

## Step 1. Neon (the database)

1. Go to **https://neon.com** and click **Sign up**. Choose **Continue with GitHub** (or Google).
2. Neon asks you to create a project. Fill in:
   - **Project name**: `greenhire`
   - **Postgres version**: leave the default.
   - **Region**: **AWS Asia Pacific 1 (Singapore)**. This must match the Vercel region used below.
3. Click **Create project**.
4. On the project dashboard click **Connect**. In the box that opens:
   - Turn **Connection pooling** **off**. (GreenHire keeps its own small pool and runs migrations, which need a
     direct connection.)
   - Copy the connection string. It looks like
     `postgresql://neondb_owner:abc123@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require`
5. Paste it somewhere safe for now. This is your `DATABASE_URL`.
6. Optional but recommended: **Branches > production > Compute** (or **Settings > Compute**), set the maximum
   compute size to **0.25**, and save. A bigger size burns the 100 free hours faster.

pgvector needs no setup: GreenHire switches it on itself the first time it starts.

## Step 2. Upstash (Redis and QStash)

1. Go to **https://console.upstash.com** and sign up with GitHub or Google.
2. **Redis**: click **Create Database**.
   - **Name**: `greenhire`
   - **Primary region**: **AWS ap-southeast-1 (Singapore)**
   - **Plan**: **Free**
   - Click **Create**.
   - On the database page, find the **Connect** section, pick the **TCP** tab (or **redis-cli**), and copy the URL
     that starts with `rediss://default:`. That is your `REDIS_URL`.
3. **QStash**: click **QStash** in the top menu. You will see a box with environment values. Copy these four:
   `QSTASH_URL`, `QSTASH_TOKEN`, `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY`.

Leave this tab open; you come back for the schedule in Step 6.

## Step 3. Make two random secrets

You need one long random value for `JWT_SECRET` (it signs logins) and, optionally, one for `CRON_SECRET`.

Open **https://1password.com/password-generator** (no account needed), choose **Random password**, set the length
to **64**, turn symbols **off**, and copy the result. Do it again for the second one. Never reuse these anywhere
else.

## Step 4. Vercel, the API project

1. Go to **https://vercel.com/signup**, pick **Hobby**, enter your name, and click **Continue with GitHub**.
2. When GitHub asks which repositories Vercel may see, pick **Only select repositories**, choose **greenhire-ai**,
   and click **Install**.
3. On the Vercel dashboard click **Add New... > Project**, find **greenhire-ai**, and click **Import**.
4. On the **Configure Project** page:
   - **Project Name**: `greenhire-api`
   - **Root Directory**: click **Edit**, choose **backend**, and click **Continue**.
   - **Framework Preset**: it should say **FastAPI**. If not, pick FastAPI.
   - Open **Environment Variables** and add each row below (Key on the left, Value on the right):

   | Key | Value |
   |---|---|
   | `SERVERLESS` | `true` |
   | `ENVIRONMENT` | `production` |
   | `JWT_SECRET` | the first random value from Step 3 |
   | `DATABASE_URL` | the Neon connection string from Step 1 |
   | `REDIS_URL` | the Upstash `rediss://...` URL from Step 2 |
   | `QSTASH_URL` | from Step 2 |
   | `QSTASH_TOKEN` | from Step 2 |
   | `QSTASH_CURRENT_SIGNING_KEY` | from Step 2 |
   | `QSTASH_NEXT_SIGNING_KEY` | from Step 2 |
   | `ADMIN_EMAILS` | your own email. The account you register with it becomes the admin |
   | `SERPAPI_API_KEY` | your SerpAPI key, or leave this row out |
   | `ANTHROPIC_API_KEY` | leave this row out until you have one |

5. Click **Deploy** and wait for the confetti (2 to 4 minutes).
6. Click **Continue to Dashboard**. Under **Domains** you'll see the API's address, for example
   `greenhire-api.vercel.app` (Vercel may add a few letters if that name is taken). Copy it.
7. Check it: open `https://<that address>/api/v1/health` in your browser. The first load takes a few seconds while
   it sets up the database. You want to see `"database":{"ok":true,"pgvector":"..."}`, `"redis":{"ok":true}` and
   `"background_jobs_qstash":true`.

If the deploy fails, open the deployment, click **Build Logs**, and send me a screenshot of the red lines. If the
health page shows an error, open **Logs** in the project's top menu and send a screenshot.

## Step 5. Vercel, the website project

1. On the Vercel dashboard click **Add New... > Project** and import **greenhire-ai** again.
2. On **Configure Project**:
   - **Project Name**: `greenhire`
   - **Root Directory**: **Edit**, choose **frontend**, **Continue**. The preset should say **Next.js**.
   - **Environment Variables**: add one row: `BACKEND_URL` = `https://<the API address from Step 4>` (with
     `https://`, no slash at the end).
3. Click **Deploy** and wait (2 to 4 minutes).
4. Copy the website's address from **Domains**, for example `greenhire.vercel.app`.
5. Go back to the **greenhire-api** project, **Settings > Environment Variables**, and add
   `FRONTEND_URL` = `https://<the website address>`. This is used for links in alert emails.
6. Still in **greenhire-api**: **Deployments**, click the **...** next to the top deployment, **Redeploy**,
   **Redeploy**. (Vercel only picks up a new variable on the next deploy.)

## Step 6. The 30 minute schedule (QStash)

1. Back in Upstash, **QStash > Schedules**, click **Create Schedule** (or **New Schedule**).
2. Fill in:
   - **Destination / URL**: `https://<the API address>/api/v1/internal/cron`
   - **Cron**: `*/30 * * * *` (every 30 minutes)
   - **Method**: `POST`
   - Leave the body and headers empty, and retries at 0 if it asks.
3. Click **Schedule**.

QStash signs every call, and the API refuses calls that are not signed by your QStash keys.

## Step 7. Sign up and fill the job board

1. Open the website address from Step 5.
2. Click **Sign up** and register with **the same email you put in `ADMIN_EMAILS`**.
3. Go to **Admin > Sources**, tick the sources you want, and click **Run now**. Jobs start arriving within a
   minute; a big first run may need two or three presses because of the 4 minute limit. Each press continues where
   the last one stopped.
4. Upload your CV and set up a schedule as usual.

## Later changes

- Every push to `main` on GitHub redeploys both projects by themselves.
- To add a key later (for example `ANTHROPIC_API_KEY`): **greenhire-api > Settings > Environment Variables**, add
  it, then **Redeploy** as in Step 5.6.
- To use another scheduler instead of QStash schedules (cron-job.org, GitHub Actions): set `CRON_SECRET` on
  greenhire-api to the second value from Step 3 and have the scheduler send
  `Authorization: Bearer <CRON_SECRET>` to `/api/v1/internal/cron`. The schedule then runs due jobs one after another until its
  4 minutes are used up. Keep the `QSTASH_*` values set anyway: without them, **Run now** buttons use FastAPI's
  background tasks, which Vercel does not promise to finish.

## Settings this setup uses

All of these are read by `backend/app/core/config.py` and listed in `.env.example`.

| Setting | Effect |
|---|---|
| `SERVERLESS=true` | Turns on the three below by default, and caps uploads at 4 MB |
| `TASK_TIME_BUDGET_SECONDS` | How long a background job may run before it stops cleanly. Default 240 on serverless |
| `RUN_MIGRATIONS_ON_STARTUP` | Run Alembic when the API starts. Default on for serverless |
| `CV_STORAGE` | `auto` keeps CV files in the database on serverless and on disk otherwise |
| `QSTASH_*` | Background jobs through QStash. Without them, jobs run in FastAPI's background tasks as before |
| `API_PUBLIC_URL` | The API's own address for QStash callbacks. On Vercel it is filled in automatically |
| `CRON_SECRET` | Lets a scheduler other than QStash call `/api/v1/internal/cron` |
