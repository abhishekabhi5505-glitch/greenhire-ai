# Put GreenHire online with Render

This takes about 20 minutes, most of it waiting. You click through Render's website; nothing needs a terminal.

The repository has a file called `render.yaml` (a "Blueprint"). Render reads it and creates the database, Redis,
the API and the website for you, already wired together. You only type three things.

## What it costs

| Part | Render plan | Price |
|---|---|---|
| Database (Postgres with pgvector) | Basic 256 MB | about $6 a month |
| Redis | Free | $0 |
| API, background jobs and CV storage | Starter, 1 GB disk | about $7.25 a month |
| Website | Free | $0 |
| **Total** | | **about $13 a month** |

The free website goes to sleep after 15 minutes with no visitors, so the first visit after that takes about a minute.
To keep it awake, change `greenhire-web` to Starter ($7 a month) later. The API is on a paid plan on purpose: it
runs the daily job searches and alerts, and a free plan would sleep and miss them.

## Before you start

Merge the pull request that adds `render.yaml`. Render reads the `main` branch.

## Step 1. Make a Render account

1. Go to **https://render.com** and click **Get Started**.
2. Choose **GitHub** and sign in with the GitHub account that owns `greenhire-ai`.
3. When GitHub asks which repositories Render may see, pick **Only select repositories**, choose
   **greenhire-ai**, and click **Install**.

## Step 2. Add a payment card

The database and the API are paid plans, so Render needs a card before it will create them.

1. Click your account icon (top right), then **Account Settings**.
2. In the left menu click **Billing**, then **Add Card**.

## Step 3. Create everything from the Blueprint

1. Go back to the dashboard (click the Render logo, top left).
2. Click **+ New** (top right) and choose **Blueprint**.
3. Find **greenhire-ai** in the list and click **Connect**.
4. **Blueprint Name**: type `greenhire`. **Branch**: leave it as `main`.
5. Render shows the four things it will create and asks for three values. Fill them in like this:

   | Box | What to type |
   |---|---|
   | `ADMIN_EMAILS` | Your own email, for example `you@gmail.com`. The account you register with this email becomes the admin. |
   | `SERPAPI_API_KEY` | Your SerpAPI key. Copy it from **https://serpapi.com/manage-api-key**. Leave it empty if you don't want Google Jobs. |
   | `ANTHROPIC_API_KEY` | Leave it empty for now. GreenHire uses its built-in rules until you add one. |

6. Click **Deploy Blueprint** (or **Apply**) at the bottom.

## Step 4. Wait for it to go live

Render now builds everything. On the dashboard you will see four items. Wait until `greenhire-api` and
`greenhire-web` both show a green **Deployed** or **Live** badge. The first build takes 10 to 15 minutes.

If one shows **Failed**, click it, click **Logs** in the left menu, and send a screenshot of the last red lines.

## Step 5. Open your site and sign up

1. Click **greenhire-web**. Its address is shown near the top, something like
   `https://greenhire-web.onrender.com`. Click it.
2. Click **Sign up** and register with **the same email you typed in `ADMIN_EMAILS`**. That makes you the admin.
3. Click **Admin** in the left menu, then the **Sources** tab. Tick the sources you want and click **Run now** to
   pull in the first jobs.

That's it. The site is live.

## Adding a key later (for example Anthropic or email)

All keys go on the **API**, never on the website.

1. On the Render dashboard click **greenhire-api**.
2. In the left menu click **Environment**.
3. Click **+ Add Environment Variable** (or **Edit**, then **+ Add**).
4. In **Key** type the name exactly as written below. In **Value** paste the key.
5. Click **Save, rebuild, and deploy**. The API restarts in about 3 minutes with the new key.

| What it turns on | Key name(s) |
|---|---|
| Claude CV parsing, polished drafts, assistant | `ANTHROPIC_API_KEY` |
| Email alerts through Resend | `RESEND_API_KEY` and `SMTP_FROM` (the sender address, for example `alerts@yourdomain.com`) and `FRONTEND_URL` (your site address from Step 5) |
| Tavily site search | `TAVILY_API_KEY` |
| Adzuna jobs | `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` |
| ReliefWeb jobs | `RELIEFWEB_APPNAME` |
| More admins | change `ADMIN_EMAILS` to a comma separated list, for example `you@gmail.com, friend@gmail.com` |

After saving, open your site, go to **Admin > API connections**, and click **Check connection** next to the provider to confirm it
works.

## If something looks wrong

* **The site takes a minute to open.** The free website was asleep. It wakes on the first visit.
* **Check the API directly.** Open `https://<your greenhire-api address>/api/v1/health`. It should say
  `"status":"ok"`. Find the address by clicking **greenhire-api** on the dashboard.
* **See what happened.** Click **greenhire-api** (or **greenhire-web**), then **Logs** in the left menu.
* **Admin menu missing.** The email you signed up with must match `ADMIN_EMAILS` exactly. Fix it under
  greenhire-api > Environment, save, then sign out and back in.

## What the Blueprint sets up for you

* A random `JWT_SECRET` that Render generates and stores. You never need to see it.
* `DATABASE_URL` and `REDIS_URL`, pointing at the new database and Redis.
* The database and Redis only accept connections from your own Render services.
* The API runs the database migrations on every start, then the web server, plus the background worker and the
  scheduler (`RUN_WORKER_IN_WEB=true`), so scheduled searches and alerts run without a separate paid worker.
* A 1 GB disk at `/app/storage/uploads` keeps uploaded CVs across restarts. Deleting your account deletes your files.
* Everything is in the Singapore region, the closest to India.
