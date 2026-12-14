# Pottum Podiyum daily reels

Every day this repo makes one Malayalam satire reel narrated by Unni and posts it to Instagram.

| Time (IST) | What happens |
|---|---|
| 3:13 AM | **Make**: reads today's Kerala and India headlines from Google News, scores the 6 best topics for viral potential (relatable, shareable, funny, emotion, useful, conversation, curiosity, fresh, safe) and picks the top one, writes the script with a scroll-stopping hook that flows into the story in the channel bible's voice (Gemini, free tier), makes the voice first (Gemini TTS, free tier, one fixed voice per character), then animates code-drawn 2D characters over the audio: lips move with the voice, eyes blink, camera moves, crossfades, Malayalam captions, price stickers and the @pottum.podiyum watermark (change it with `WATERMARK` in `reelbot/config.py`). The post is marked as AI-generated in Instagram's own label, with no mark on the video itself. |
| 3:30 AM | **Record**: a GitHub issue "Reel for <date>" with the video link, full script with English, the facts used and the caption. It's already approved, so nothing is needed from you. |
| 7:30 AM | **Post**: every reel labelled `approved` is uploaded straight from GitHub to Instagram as a Reel, marked AI-generated. Approving (or a late build) after 7:30 AM posts right away. Closing the issue skips the day. The same video and caption are also sent to your Telegram bot chat. |
| 9:00 PM | **Clean up**: deletes reel media 3 days after posting (7 if never posted), build files after 2 days, run logs after 14 days. The topic log is kept. |

**Cost: ₹0.** Gemini's free tier covers one script and about 10 voice lines a day, the news comes from free RSS feeds, the characters are drawn by code (no image AI), GitHub Actions is free (about 5 minutes a day of the 2,000 free minutes a month), and the video is uploaded directly to Instagram, so no hosting is needed.

Reels post automatically. To stop a reel, close its issue before 7:30 AM IST. To switch to approving each reel by hand, set the repository variable `AUTO_POST` to `false`; then add the label `approved` to post one.

## Rules and topic log
* [RULES.md](RULES.md): the channel's standing rules. The pipeline reads them on every run.
* [TOPICS.md](TOPICS.md): every topic used so far, with its viral score and whether it posted. New topics are checked against it so nothing repeats.

## One-time setup

### 1. Gemini API key (script and voice, free)
Open https://aistudio.google.com/apikey and create a key. Do **not** turn on billing; the free tier is enough. (On the free tier Google may use the prompts to improve its products. The prompts are only the public script, so that's harmless.)

### 2. Instagram posting access
1. In the Instagram app: Settings > Account type and tools > Switch to professional account (Creator or Business).
2. Link it to a Facebook Page (create a simple "Pottum Podiyum" Page if you don't have one): Instagram > Edit profile > Page.
3. Go to https://business.facebook.com > Settings. Under **Accounts > Instagram accounts** add the Instagram account, and under **Pages** add the Page.
4. Go to https://developers.facebook.com/apps > Create app > type **Business**, and connect it to the same business portfolio. Add the **Instagram** product (Instagram API with Facebook Login).
5. Back in Business settings > **Users > System users**: add a system user (Admin). Click **Assign assets** and give it full control of the Page, the Instagram account and the app.
6. Click **Generate new token** for that system user, pick your app, set expiry to **Never**, and tick: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`. Copy the token.
7. Find your Instagram user ID: open
   `https://graph.facebook.com/v23.0/me/accounts?fields=instagram_business_account&access_token=YOUR_TOKEN`
   in a browser. The `instagram_business_account.id` value is your `IG_USER_ID`.

### 3. GitHub secrets
In this repo: Settings > Secrets and variables > Actions > **New repository secret**:

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | from step 1 |
| `IG_ACCESS_TOKEN` | the system user token from step 2.6 |
| `IG_USER_ID` | the id from step 2.7 |

Optional Telegram: add `TG_BOT_KEY` (bot token from @BotFather). Open the bot in Telegram, tap **Start** and send it any message, then run **Test Telegram connection** in the Actions tab. It finds your chat and saves it in `data/tg_chat_id`, and reels then arrive in that chat. (To use a channel instead, set `TG_CHAT_ID` to `@channelname` and make the bot an admin.)

Then go to the **Actions** tab, enable workflows, open **Make daily reel** and click **Run workflow** to make the first reel now.

## Changing things
* Voices and style notes: `reelbot/config.py`
* Character looks and locations: `reelbot/puppets.py` (the `CHAR` table sets skin, hair, clothes and accessories)
* Tone rules, cast, guardrails used by the script writer: `prompts/channel_bible.md`
* Times: the `cron` lines in `.github/workflows/` (UTC; IST is UTC+5:30)

## YouTube serial (long-form, 9:16)
**Appu's Pipe Dream** (`prompts/serial_appu.md`) is a 4 to 6 minute story serial made by the same free pipeline. Run **Make serial episode** in the Actions tab with the episode number. It writes the script (continuing from `data/serial_appu.json`), makes the voice, syncs the captions, animates it, draws a 16:9 YouTube thumbnail, and publishes everything as the release `serial-epNN` (video, thumbnail, and `youtube.json` with the title, description and tags). The same files go to the Telegram bot chat. You upload to YouTube yourself. If the free tier's daily voice limit stops a run, run it again the next day: finished voice takes are reused. Episode releases are deleted 7 days after they're made. It never touches the daily reel.
