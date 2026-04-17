# Goals auto-refresh setup

One-time setup to let the GitHub Action pull live stats every 3 weeks.

## 1. YouTube (Google Cloud)

1. Open https://console.cloud.google.com/apis/library/youtube.googleapis.com
2. Create or pick a project, then click **Enable**
3. Go to https://console.cloud.google.com/apis/credentials
4. Click **+ Create Credentials** → **API key**
5. Copy the key

## 2. Instagram (Apify)

1. Open https://console.apify.com/sign-up and create an account (free tier is enough)
2. Open https://console.apify.com/account/integrations
3. Copy your **Personal API token**

## 3. Add both to GitHub

Open https://github.com/cryz-dev/personal-blog/settings/secrets/actions and add two secrets:

| Name | Value |
| --- | --- |
| `YOUTUBE_API_KEY` | key from step 1 |
| `APIFY_TOKEN` | token from step 2 |

## 4. Run it

- The workflow runs every Friday automatically. The 21-day gate means a new marker only lands every ~3 weeks.
- To test right away: https://github.com/cryz-dev/personal-blog/actions/workflows/update-goals.yml → **Run workflow**
