# Put GreenHire online with Render

This takes about 20 minutes, most of it waiting. You click through Render's website; nothing needs a terminal.

There are two versions. Start with the free one. You can move to the paid one later without losing your setup steps.

| | Free (`render.yaml`) | Paid (`render.paid.yaml`) |
|---|---|---|
| Payment card | **Not needed** | Needed |
| Cost | $0 | about $13 a month |
| Site when nobody has used it for 15 minutes | Sleeps. The next visit takes about a minute to wake it | Always on |
| Scheduled searches and alerts | Don't run on their own. Use **Run now** | Run on time |
| Uploaded CV files | Lost when the site restarts. The skills read from them stay | Kept on a disk |
| Database | Free for 30 days. Render then gives 14 more days to upgrade, then deletes it | Kept |

## Free version

### Step 1. Make a Render account

1. Go to **https://render.com** and click **Get Started**.
2. Choose **GitHub** and sign in with the GitHub account that owns `greenhire-ai`.
3. When GitHub asks which repositories Render may see, pick **Only select repositories**, choose
   **greenhire-ai**, and click **Install**.

You don't need to add a card.

### Step 2. Create everything from the Blueprint

1. On the Render dashboard, click **+ New** (top right) and choose **Blueprint**.
2. Find **greenhire-ai** in the list and click **Connect**.
3. **Blueprint Name**: type `greenhire`. **Branch**: leave it as `main`. **Blueprint Path**: leave it empty (or
   `render.yaml`).
4. Render lists three things it will create, each marked **Free**: `greenhire-db`, `greenhire-redis` and
   `greenhire`. It asks for three values. Fill them in like this:

   | Box | What to type |
   |---|---|
   | `ADMIN_EMAILS` | Your own email, for example `you@gmail.com`. The account you register with this email becomes the admin. |
   | `SERPAPI_API_KEY` | Your SerpAPI key. Copy it from **https://serpapi.com/manage-api-key**. Leave it empty if you don't want Google Jobs. |
   | `ANTHROPIC_API_KEY` | Leave it empty for now. GreenHire uses its built-in rules until you add one. |

5. Click **Deploy Blueprint** (or **Apply**) at the bottom.

If Render still asks for a card at this point, stop and send me a screenshot of that page.

### Step 3. Wait for it to go live

Render now builds everything. Wait until **greenhire** shows a green **Deployed** or **Live** badge. The first
build takes 10 to 15 minutes.

If it shows **Failed**, click **greenhire**, click **Logs** in the left menu, and send a screenshot of the last
red lines.

### Step 4. Open your site and sign up

1. Click **greenhire**. Its address is shown near the top, something like `https://greenhire.onrender.com`.
   Click it.
2. Click **Sign up** and register with **the same email you typed in `ADMIN_EMAILS`**. That makes you the admin.
3. Click **Admin** in the left menu, then the **Sources** tab. Tick the sources you want and click **Run now** to
   pull in the first jobs.

That's it. The site is live.

### Things to remember on the free version

* **The first visit after a quiet spell is slow.** The site sleeps after 15 minutes. Wait about a minute and it
  opens.
* **Use Run now.** Daily schedules won't fire while the site sleeps. Click **Run now** on a schedule, or on a source
  under Admin > Sources, whenever you want fresh jobs.
* **Day 30.** Render emails you before the free database expires. Upgrade it then (Render dashboard >
  **greenhire-db** > **Upgrade**, about $6 a month), or everything in it is deleted 14 days later.

## Adding a key later (for example Anthropic or email)

1. On the Render dashboard click **greenhire** (on the paid version, **greenhire-api**).
2. In the left menu click **Environment**.
3. Click **+ Add Environment Variable** (or **Edit**, then **+ Add**).
4. In **Key** type the name exactly as written below. In **Value** paste the key.
5. Click **Save, rebuild, and deploy**. It restarts in a few minutes with the new key.

| What it turns on | Key name(s) |
|---|---|
| Claude CV parsing, polished drafts, assistant | `ANTHROPIC_API_KEY` |
| Email alerts through Resend | `RESEND_API_KEY` and `SMTP_FROM` (the sender address, for example `alerts@yourdomain.com`) and `FRONTEND_URL` (your site address from Step 4) |
| Tavily site search | `TAVILY_API_KEY` |
| Adzuna jobs | `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` |
| ReliefWeb jobs | `RELIEFWEB_APPNAME` |
| More admins | change `ADMIN_EMAILS` to a comma separated list, for example `you@gmail.com, friend@gmail.com` |

After saving, open your site, go to **Admin > API connections**, and click **Check connection** next to the provider
to confirm it works.

## If something looks wrong

* **Check the API directly.** Open `https://<your site address>/api/v1/health`. It should say `"status":"ok"`.
* **See what happened.** Click the service on the Render dashboard, then **Logs** in the left menu.
* **Admin menu missing.** The email you signed up with must match `ADMIN_EMAILS` exactly. Fix it under
  Environment, save, then sign out and back in.

## Paid version (always on, about $13 a month)

Use this when you want scheduled searches, email alerts on time and a site that never sleeps.

1. Add a card: account icon (top right) > **Account Settings** > **Billing** > **Add Card**.
2. **+ New** > **Blueprint** > **greenhire-ai** > **Connect**.
3. Set **Blueprint Path** to `render.paid.yaml`, fill in the same three values, and click **Deploy Blueprint**.
4. Open **greenhire-web** when it is live and sign up with your admin email.

It creates a separate API (`greenhire-api`, Starter, with a 1 GB disk for CVs), website (`greenhire-web`, free), a
Basic database and free Redis. If you already ran the free version, delete its three services afterwards so the
names don't clash (each service > **Settings** > **Delete**). Jobs you collected on the free database don't move over.

## What the Blueprints set up for you

* A random `JWT_SECRET` that Render generates and stores. You never need to see it.
* `DATABASE_URL` and `REDIS_URL`, pointing at the new database and Redis.
* The database and Redis only accept connections from your own Render services.
* Database migrations run on every start.
* Free version: one service (`deploy/Dockerfile.render-free`) runs the website on Render's port and the API next
  to it on 127.0.0.1:8000. Measured locally under the free 512 MB limit: about 320 MB at peak through a full journey
  (sign-up, CV upload, discovery of 113 listings, matching, a scheduled run, notifications).
* Paid version: the API also runs the background worker and scheduler (`RUN_WORKER_IN_WEB=true`).
* Everything is in the Singapore region, the closest to India.
