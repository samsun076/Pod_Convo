# Can SponsorBlock tell us where the Ad breaks are?

**Date:** 2026-12-10
**Question:** [Issue #23](https://github.com/samsun076/Pod_Convo/issues/23). Does SponsorBlock have sponsor segments for long podcast Episodes on YouTube? How soon after upload, and how accurate? What is the API like (key? rate limits?), and what is the licence of the data? Does it cover host-read ads in the middle of a conversation?
**Method:**
- Queried the live public API (`https://sponsor.ajay.app/api/skipSegments`) for the latest 12 YouTube uploads of 5 shows: Lex Fridman, All-In, Huberman Lab, The Diary of a CEO, Joe Rogan. That's 60 Episodes, uploaded 2026-05-06 to 2026-12-10. Video ids came from `yt-dlp --flat-playlist`.
- Checked the answers against what the ads really are. Huberman and Diary of a CEO put "Sponsor: …" or "Ads" chapters on every ad. For Lex, I read the official transcripts on lexfridman.com. For one Diary of a CEO Episode, I read the YouTube captions.
- Measured the delay between upload and the first sponsor segment using the `timeSubmitted` field from `/api/segmentInfo`.
- Facts about the API, licence and categories come from the SponsorBlock wiki ([API Docs](https://wiki.sponsor.ajay.app/w/API_Docs), [Segment Categories](https://wiki.sponsor.ajay.app/w/Segment_Categories)), its GitHub wiki repo ([Database-and-API-License.md](https://github.com/ajayyy/SponsorBlock/wiki/Database-and-API-License)), and the server source ([ajayyy/SponsorBlockServer](https://github.com/ajayyy/SponsorBlockServer)).
- Anything no source says outright is marked **(inferred)**.

---

## TL;DR

1. **Coverage depends heavily on the show.** On the biggest shows it's excellent. On smaller ones, and on ads that are just a few seconds long, it's patchy:
   - **Joe Rogan:** 12/12 Episodes have sponsor segments, all within about 25 minutes of upload.
   - **Huberman:** 40 of 41 chapter-marked ads were found.
   - **Diary of a CEO:** 18 of 23 ads were found. Only 8 of 12 Episodes are fully covered.
   - **All-In:** 2 of 12 Episodes have any sponsor segment, even though at least 5 list paid "partners".
   - **Lex Fridman:** recent YouTube Episodes have no ad reads at all, only "check out our sponsors in the description". SponsorBlock correctly has nothing for them.
2. **Yes, it covers host-read ads mid-conversation.** The "sponsor" category is any paid promotion, whoever reads it. Every hit above was a host read in the middle of the talk: Huberman's AG1 reads, Diary of a CEO's "our sponsor, Function", Rogan's mid-roll reads, and Lex's 10-second shout-outs.
3. **Timing:**
   - Median delay from upload to the first segment: about 0.1 h (Rogan), about 2 h (Huberman, Diary of a CEO), about 9 h (Lex), and 1.5–3 days (All-In, when it gets any at all).
   - Fresh Episodes from smaller shows often have nothing yet. Ads that come later in an Episode are also missed more often.
4. **The API is free and needs no key.** It's a plain GET. A 404 means "no segments". The server code shows no rate limit on reading segments, only on voting and view counts. The site sits behind Cloudflare.
5. **Licence: CC BY-NC-SA 4.0** ("The API and database follow CC BY-NC-SA 4.0 unless you have explicit permission").
   - A free, open-source app may use it. We must show attribution, e.g. "Uses SponsorBlock data from https://sponsor.ajay.app/".
   - Selling the app, or any commercial use, would need permission from the author **(inferred)**.
6. **Recommendation:**
   - **The AI spotting ads in the Transcript should be the main method.** It works on every Episode, on day one, on any show.
   - Use SponsorBlock as a **free extra hint** when it has data. Fetch `sponsor` and `selfpromo` segments, pass their times to the AI as "likely Ad breaks", and let the AI confirm them and look for any that are missing.
   - Never treat "no SponsorBlock segments" as proof that an Episode has no ads.

---

## 1. Coverage, measured (60 Episodes, 2026-12-10)

| Show | Episodes with ≥1 sponsor segment | Checked against real ads | Median delay, upload → first segment |
|---|---|---|---|
| Joe Rogan | 12 / 12 | no chapters to check against; every Episode has 2+ segments, mostly around 17–20 min and 50–58 min | 0.1 h |
| Huberman Lab | 12 / 12 | 40 / 41 "Sponsor:" chapters matched (within 60 s) | 1.8 h |
| Diary of a CEO | 11 / 12 | 18 / 23 "Ads" chapters matched; 8 / 12 Episodes complete | 1.9 h |
| Lex Fridman | 6 / 12 | see below | 9 h |
| All-In | 2 / 12 | at least 3 other Episodes list paid "partners" with no segments | 35–80 h |

What I found:
- **Misses are real ads.** Diary of a CEO `FpIN6tYC5XM` was 8 days old with zero sponsor segments. Its captions at the "Ads" chapter (40:23) say "…I recently did some tests through our sponsor, Function…". Two other Diary of a CEO Episodes only have their *first* ad break.
- **Lex Fridman changed format.** In his recent YouTube Episodes the only sponsor mention is one sentence at the start and one at the end ("To support it, please check out our sponsors in the description"). This was checked against the [ep. 506 transcript](https://lexfridman.com/daniel-kokotajlo-transcript).
  - Older Episodes (e.g. ep. 499, `XyXBwO5jYpw`) have three "Quick ten-second shout-out to our sponsors" breaks. SponsorBlock had all three (38:48, 1:29:29, 2:27:08), plus one extra 103-second segment that doesn't match any shout-out in the transcript.
  - So the YouTube version can differ from the audio-feed version of the same Episode **(inferred: the audio feed was not checked)**.
- **Times line up closely.** Huberman segment starts land within about 1–2 s of the show's own chapter times. They are timed against the **YouTube video**, so they match our Transcript only if we transcribe that same YouTube audio. The response includes `videoDuration`, which lets us check that.
- **Little voting on long Episodes.** Almost every segment returned had `votes` of 0 or 1 and `locked: 0`. It's one person's submission that nobody has disputed, not a reviewed answer.
- Other categories show up too:
  - `selfpromo`: e.g. Huberman's closing "Zero-Cost Support… Sponsors" block, and Diary of a CEO's own-product plugs.
  - `interaction`: "subscribe" reminders.
  - `preview`, `intro` and `outro`.

  For "use nothing from Ad breaks", **`sponsor` + `selfpromo` is the right set**. `interaction` is optional.

## 2. The API

- **Endpoint:** `GET https://sponsor.ajay.app/api/skipSegments?videoID=<id>&categories=["sponsor","selfpromo"]`. Without `categories` you get `sponsor` only.
  - Each item returns `segment: [start, end]` in seconds, plus `category`, `actionType`, `UUID`, `votes`, `locked`, `videoDuration` and `description`.
  - A **404 with body "Not Found"** means no segments. It isn't an error. ([API Docs](https://wiki.sponsor.ajay.app/w/API_Docs))
- **Privacy option:** `GET /api/skipSegments/<first 5 hex chars of sha256(videoID); 5–32 allowed>` returns segments for every video sharing that hash prefix. The server can't tell which video we asked about. ([API Docs](https://wiki.sponsor.ajay.app/w/API_Docs))
- **No API key.** The only ID is a client-made random `userID`, and it's needed for *submitting and voting*, not for reading. ([API Docs](https://wiki.sponsor.ajay.app/w/API_Docs))
- **Rate limits:**
  - The docs only list a 429 for *submitting* ("Too many for the same user or IP").
  - In the server code, rate limits apply only to vote and view endpoints: `rateLimit.vote` is 15 per 15 min and `rateLimit.view` is 10 per 15 min ([`src/config.ts`](https://github.com/ajayyy/SponsorBlockServer/blob/master/src/config.ts), [`src/app.ts`](https://github.com/ajayyy/SponsorBlockServer/blob/master/src/app.ts)).
  - I made about 110 reads at around 3 per second with no throttling. One call per Episode is nothing.
- **Bulk option:** a full database download is at https://sponsor.ajay.app/database, with third-party mirrors. We don't need it.
- **Server code is AGPL-3.0.** This only matters if we ran our own server. We won't.

## 3. Licence and terms

- From [Database-and-API-License.md](https://github.com/ajayyy/SponsorBlock/wiki/Database-and-API-License): "The API and database follow [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) unless you have explicit permission… If you need to use the database or API in a way that violates this license, contact me."
- The official [attribution template](https://gist.github.com/ajayyy/4b27dfc66e33941a45aeaadccb51de71) suggests: "Uses SponsorBlock data from https://sponsor.ajay.app/". The licence link can be left out.
- What this means for Pod_Convo **(inferred, not legal advice)**:
  - **BY:** credit SponsorBlock in the app, e.g. in About or next to the setting.
  - **NC:** fine while Pod_Convo is free. A paid version or paid hosting would need the author's permission.
  - **SA:** applies to data we *redistribute*. Our code licence isn't affected, because we fetch at run time and don't ship the data. If we ever publish ad timings derived from SponsorBlock, those must be CC BY-NC-SA too.
- **Don't submit automatically.** The docs say "Automating submissions is not allowed" and require human review of anything machine-found. If we ever push the AI's detected Ad breaks back to SponsorBlock, it must be a manual, user-reviewed action.

## 4. What this means for Pod_Convo

- **SponsorBlock alone isn't enough.** It's great on Rogan and Huberman, weak on All-In and on fresh Diary of a CEO uploads, and empty for any small or new show. It can't promise "nothing from Ad breaks".
- **It's a cheap, useful hint:**
  - One GET per Episode, no key, and precise timestamps submitted by people.
  - Feed the segments to the AI ("SponsorBlock says 12:20–14:47 is a sponsor read") so it doesn't have to find those on its own. It still scans the whole Transcript for ads SponsorBlock missed.
  - Use whichever answer covers more (the union) **(inferred)**.
- **Always do the AI pass.** Host-read ads have clear spoken markers ("our sponsor", "go to … /code", "back to the conversation"). That's exactly what SponsorBlock's community spots by ear.
- Make it a setting that's on by default, with the attribution line. Offer the hash-prefix endpoint if we want to avoid telling a third party which videos the user watches.
