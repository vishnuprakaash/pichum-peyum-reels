# Pottum Podiyum standing rules

These rules are permanent. The script writer and the topic scorer read this file on every run, so changing it here changes what the pipeline does.

## Story and narration
1. **One continuous story.** The narration is one coherent piece with a clear flow of meaning, told by Unni like a friend recounting something. Every sentence follows from the one before. Never separate lines or jokes stitched together.
2. **Hook opening.** The first line is a short (under 12 words), scroll-stopping opener: a surprising number, a contradiction, a question, or Unni confessing something. Never a greeting, never "today let's talk about", never the channel name. The hook is also the first sentence of the story, so the flow is never broken.
3. Cast members speak only right after Unni sets them up, in one short sentence, and Unni picks up straight after.
4. Ends with the fixed sign-off: "ഇതൊക്കെ ചുമ്മാ പൊട്ടും പൊടിയും ആണ് കേട്ടോ... പക്ഷേ പെറുക്കി വെച്ചാൽ കാര്യമുണ്ട്. നാളെയും പെറുക്കാൻ follow ചെയ്യാം." ("It's all just bits and crumbs, really... but gather them up and they add up. Follow to pick up more tomorrow too."). It plays on the channel name: the small scraps of daily life look like nothing, but picked up together they tell you something. Changed by Vishnu on 2026-12-22 from "follow/subscribe" to "follow" only, since YouTube posting was removed. This closing line is the ONLY explicit follow ask: the script itself never asks viewers to follow, like, share or subscribe.

## Topics
5. **Score before choosing.** Every day, the best candidate topics from the news are scored for viral potential (relatable, shareable, funny, emotion, useful, conversation-starting, curiosity, fresh, safe; see rule 16). The top safe topic becomes the reel. **Relatability weighs most** (changed by Vishnu's feedback on 2026-12-16): the topic must touch an ordinary Malayali's own day (money, prices, bills, phone, commute, office, family, neighbours). Topics that mainly affect tourists, the rich, companies or a niche group score low and are pushed down, however clever the angle.
   - **Recency check** (Vishnu, 2026-12-30, project rule 19): every candidate topic is looked up in Google News and scored 1 to 10 on real report dates: 10 = several reports this week with one in the last 2 days, 1 = nothing in 30 days. Below 7 the topic loses 10% of its score, below 5 it loses 60%, so old news cannot win. Stereotype-breaking stories (rule 17) need no news date. If the news feed is down, the topic is marked "not checked" and not punished.
6. **No repeats.** A topic that repeats or closely resembles anything in [TOPICS.md](TOPICS.md) scores as stale and is not chosen. The same story told from a new angle counts as a repeat.
7. All guardrails in `prompts/channel_bible.md` apply (no communal angles, no named private people, no jokes about victims, no party names). **On faith or other sensitive topics the story stays neutral:** it laughs at the situation, not at either camp, and never takes the side of the critics or the defenders in the comments.

## Video
8. **Watermark** "@pottum.podiyum" in the top-right corner of every reel.
9. **No "AI-generated" label on the video.** Only Instagram's own AI flag is set on the post.
    - **Split screen** (look approved by Vishnu, 2026-12-23, from 2026-12-24): the top half shows a cartoon picture of what is being said, changing every few seconds; the characters are in the bottom half. The same person and the same place look the same in every picture, and clothes and places are present-day, Kerala unless the story happens elsewhere. Pictures come from Cloudflare's free daily allowance. If they cannot be made, the reel goes out full screen. Pictures must be simple and physically sensible (one person per picture, vehicles drawn alone, no writing); each one is checked by Gemini and redrawn or replaced if wrong.
    - **Picture check for any abnormality** (Vishnu, 2026-12-30, project rule 18): no reel goes out with an abnormal picture. Every drawn character and room is checked for extra or missing hands, arms, legs or heads, wrong fingers, face faults, broken bodies, changed clothes or a different-looking person, floating or fused objects and stray writing; finished shots are checked for floating people, wrong sizes, cut-off heads, misplaced lips and covered faces. Correct only the faulty part: redraw or repair that one picture and keep the rest of the reel as it is.

## Delivery
10. Every reel posts to Instagram (@pottum.podiyum) at 7:30 AM IST (built at about 3:15 AM; if GitHub starts the build late, it posts as soon as it is ready), and Vishnu's private chat with the Telegram bot @pottumpodiyumbot gets the video, cover and caption as a preview as soon as the reel is built, then a message with the Instagram link once it posts. YouTube auto-posting was removed on 2026-12-21 (Vishnu: the YouTube channel was banned); the post run posts to Instagram and Telegram only.

    - **Two reels a day** (Vishnu, 2026-12-30): the narrated reel stays the daily reel in its usual style at 7:30 AM IST; an acted-story reel, where the characters play out the story and speak in their own voices with no narrator, is the add-on and posts at 7:00 PM IST. The two never share a topic.

## Storage
11. **Clean up every day** (9 PM IST): a reel's video, audio and script are deleted from GitHub 3 days after it posts (7 days if it never posted), build files after 2 days, and run logs after 14 days. TOPICS.md and the topic history are never deleted.

## Cost
12. **Completely free.** Gemini free tier only (no billing), free news feeds, code-drawn characters, GitHub Actions free minutes, direct upload to Instagram. Never add a paid service.

## Instagram upload (lessons learned)
13. **Encode every reel to Instagram's spec before upload:** H.264 High, level 4.1, yuv420p, 30 fps, keyframe every 2 s; AAC audio at **128 kbps, 48 kHz, stereo**. On 2026-12-12 a reel with 192 kbps mono audio was refused twice by Instagram's upload server (`400 ProcessingFailedError`, "Request processing failed"); re-encoding to this spec fixed it. The post step re-encodes every reel automatically, so never remove that step or raise the audio bitrate.
14. **Upload to the `uri` Instagram returns with the container** (`Authorization: OAuth <token>`, `offset: 0`, `file_size`), never a hand-built upload address. On an upload refusal, check the video format first before changing the request.
   On 2026-12-16 the upload server answered `400 ProcessingFailedError` to every try of a 65 s reel (yesterday's same-length reel went through), and the refused container stayed IN_PROGRESS forever. So the post step waits only ~3 min on a refused container, then retries with a lighter encode (crf 26, max 4 Mbps).
   Since 2026-12-22 the main route is: the finished reel (cover frame included) is attached for a few minutes to its own GitHub release and Instagram fetches it from GitHub's temporary signed link via `video_url`; caption, AI flag and thumb_offset go to Instagram as before. (The earlier host, litterbox.catbox.moe, refused GitHub's servers with a 412 every day from 2026-12-17.) Direct upload is only the fallback, and it retries with the cover, including a lighter encode, before the plain reel is ever posted: the 2026-12-22 reel lost its cover because the first retry already dropped it.

## Cover image
15. **Every reel gets a matching click-bait cover image** (1080x1920), drawn in the reel's own character style: a short curiosity/shock headline in Malayalam, one big sticker (price, number or shock word), a yellow punch line, and the cast member's exaggerated face. Main text and the face stay inside Instagram's grid crop. The design changes from reel to reel (Vishnu, 2026-12-22): six different layouts take turns by date, mirrored and recoloured each time round, and the face, expression and place follow the story instead of always being a shocked Unni on the verandah. Click-bait in style, never misleading about the topic. The cover is appended as the reel's last 0.2 s and set as the Instagram cover automatically, and it is sent to Telegram with the preview.
    - **The cover shows the reel's own characters** (Vishnu, 2026-12-30, project rule 20): the people on the cover are drawn in the same style and look the same as in that reel. An acted-story reel uses its own character pictures on the cover, never the narrated reels' drawn faces.

## Shareability
16. **Make every reel worth sharing, without losing the base** (satire tone, one continuous story, the hook, the sign-off, viral scoring). Topic scoring and the script both use these points:
    - **Emotion:** humour first; surprise, nostalgia (old times vs now), happiness or inspiration only where it fits naturally.
    - **Usefulness:** one concrete takeaway (money-saving tip, important info, a right or a fix), told in Unni's voice as part of the story.
    - **Conversation starter:** the story ends just before the sign-off on a natural rhetorical line ("have you done this too?", "whose side are you on?", old times vs now). Never an explicit "comment", "like", "share" or "follow" ask inside the story (the sign-off's follow line is the only one).
    - **Viewer question** (Vishnu, 2026-12-22): somewhere along every story, wherever it fits most naturally, Unni asks the viewer one real question about their own experience or opinion on the topic ("നിങ്ങൾക്കും ഇങ്ങനെ ഒരു അനുഭവം ഉണ്ടോ?" style, or "whose side are you on?"). It flows out of the story, is never forced, and never mentions commenting. It can be the closing line itself.
    - **Send-it-on nudge** (Vishnu, 2026-12-28, project rule 17): when a reel is helpful to someone, Unni adds one implicit, in-story line right after the takeaway that brings to mind the person who needs it ("there's an uncle like this in your house too; good if he knew this") so viewers send it to them. Never a blunt "share this", "forward" or "tag" ask. Skipped when the reel has nothing helpful to pass on.
    - **Curiosity:** one "most people don't know this" fact or "the real reason behind it", taken from the news only.
    - **Simplicity:** everyday language, one clear message, attractive visuals, short and engaging.

## Stereotype-breaking stories (mildly)
17. Now and then (at most one reel in any 5 days, never every reel), the topic pool includes an original, warm story that gently breaks a stereotype of any kind: about age, career, gender, appearance, tradition, habits and the like. Social pressure ("what will people say") is only one possible angle among many, not the focus. Told with our own cast and original plots, satire base intact, funny first, never preachy. It is scored like any other topic and only wins when it scores best. Reference reels Vishnu shares are inspiration only, never copied.

## Caption and voice sync
18. **Verify on-screen text against the audio on every reel.** After the voice is made, the narration is listened to (Gemini, free tier) to find when each caption line is actually spoken, and the captions are timed to that. Any caption that does not match what the voice says is flagged in the Telegram preview ("Sync check"). If listening fails, captions snap to the pauses in the voice instead of being spread evenly.

## Clear, self-explanatory story
19. **Every reel and caption explains itself to someone who knows nothing** (Vishnu's permanent rule, 2026-12-18, project rule 15; it applies to every future reel, not just the FD reel that prompted it). A viewer who knows nothing must understand the story. The narration and the caption must state who, what happened, who did/decided/paid it (for example, a court ordered the compensation; the bank did not "give" it) and why it matters, in plain words, so no number or claim can be misread. No headline-only hooks, no unexplained context.
    - The narration says, in order: a hook that states the real situation accurately (never a teaser that sounds like something else), who it happened to and what actually happened (the problem, what they did, the outcome, who decided or paid, and what each key number is), why it matters to the viewer, the takeaway plainly enough to act on, and the closing question.
    - Quoting the real news instance is fine (Vishnu, 2026-12-18): name the place, bank or institution, court and amounts as the news reports them, unless it is a sensitive case where identity should stay secret (victims, minors, sexual offences, health or private matters, or anyone the news keeps anonymous). The joke stays on the system, never on a private person.
    - Unni's general gripes are clearly his opinion and never stand in for missing facts.
    - The Instagram caption follows the same shape: what happened (including who decided/paid), the takeaway, the closing question.
    - The script writer runs a clarity check before answering, like the logic check: read as a stranger, and rewrite anything that could be misread.
