# What does yt-dlp need today to reliably pull YouTube audio?

Research for issue #9. Dated **2026-12-09**. Facts are cited inline. Lines marked **(inferred)** are my reasoning, not something a source states. Lines marked **(observed)** come from commands I ran on the owner's Mac on 2026-12-09.

## TL;DR

- **yt-dlp needs three things:** yt-dlp itself, **ffmpeg**, and a **JavaScript runtime, preferably Deno**, plus the `yt-dlp-ejs` solver scripts. On this Mac, Homebrew's yt-dlp already pulls in Deno and bundles the scripts. You don't need cookies, a login or PO-token plugins to get public podcast audio today.
- **Keeping yt-dlp up to date is the main reliability rule.** YouTube changes break it every few weeks. Fixes usually reach the nightly build the same day and a stable release within hours to weeks. The yt-dlp project itself recommends the **nightly** channel. Today the Mac's Homebrew copy (2026.10.26) already shows a known breakage that was fixed in 2026.11.23. Audio still downloaded, through a fallback client.
- **Audio download is fast.** A 21-minute clip took about 2 s to download (around 14 MiB/s). A 4 h episode is about 81–229 MB depending on format, so **well under a minute** on a fast connection. Transcription will be the slow step, not the download.
- **Metadata comes for free:** title, guest name (in the title, tags and first description line), duration, upload date, **chapters with start and end times**, the full description, and YouTube's own captions. Those include **human-uploaded English subtitles and auto-captions with word-level timings**, fetched in seconds without downloading any media.
- **Legal position:** YouTube's Terms forbid downloading "except as expressly authorized by the Service" and access "using any automated means". yt-dlp's repo was taken down after an RIAA notice in 2020 and later reinstated. Comparable OSS projects ship a short "you are responsible / we don't condone ToS or DMCA violations" disclaimer. This is a factual summary, not legal advice.

---

## 1. Dependencies: JS runtime and EJS

- YouTube now presents JavaScript challenges that yt-dlp must solve with an **external JS runtime** running the `yt-dlp-ejs` solver scripts. EJS replaced the old built-in JSInterp/PhantomJS approach. — https://github.com/yt-dlp/yt-dlp/wiki/EJS
- The README lists ffmpeg/ffprobe, `yt-dlp-ejs` and a JS runtime as "highly recommended". `yt-dlp-ejs` is "Required for full YouTube support". — https://github.com/yt-dlp/yt-dlp#dependencies
- **Supported runtimes, in priority order:** deno, node, quickjs, bun. **Only Deno is enabled by default.** The others need `--js-runtimes node` etc. — https://github.com/yt-dlp/yt-dlp#general-options (`--js-runtimes`)
- **Minimum versions:** Deno ≥ 2.3.0, Node ≥ 22.0.0. Bun is deprecated (supported only up to 1.3.14). QuickJS releases before 2025-04-26 can take "several minutes". Deno runs the scripts "with restricted permissions (e.g, no file system or network access)". Bun has none. — https://github.com/yt-dlp/yt-dlp/wiki/EJS
- **Where the EJS scripts come from:** the official binaries (`yt-dlp_macos`, the zipimport `yt-dlp`) bundle them. Pip users must install `yt-dlp[default]`. Third-party packages such as brew may or may not include them. A fallback flag, `--remote-components ejs:npm` or `ejs:github`, lets yt-dlp fetch them. The `yt-dlp-ejs` version "MUST match" the one yt-dlp's `pyproject.toml` expects. — https://github.com/yt-dlp/yt-dlp/wiki/EJS
- **Without a JS runtime**, yt-dlp falls back to only the `visionos` client (`_DEFAULT_JSLESS_CLIENTS`). — https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/youtube/_video.py (lines 144–148) and README `player_client`: https://github.com/yt-dlp/yt-dlp#youtube
- **(observed)** The Homebrew formula declares `deno`, `curl-impersonate` and `certifi` as required dependencies and bundles `yt_dlp_ejs-0.8.0` (`brew info yt-dlp`; formula: https://github.com/Homebrew/homebrew-core/blob/HEAD/Formula/y/yt-dlp.rb). `yt-dlp -v` reports `JS runtimes: deno-2.9.8`.
- **(observed)** A `uvx --from "yt-dlp[default]==2026.12.6"` install got EJS 0.9.0 but **not** `curl_cffi`. Fetching subtitles then printed an "impersonation … no impersonate target is available" warning. The README says to install the `curl-cffi` extra (`yt-dlp[default,curl-cffi]`). — https://github.com/yt-dlp/yt-dlp#impersonation

## 2. PO tokens and provider plugins

- A Proof-of-Origin (PO) token is an attestation YouTube requires from *some* clients. Without one, those clients' format URLs "may return HTTP Error 403, or result in your account or IP address being blocked". yt-dlp cannot generate PO tokens itself. They come from the `po_token` extractor arg or a **PO Token Provider plugin**. — https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide , https://github.com/yt-dlp/yt-dlp/wiki/Extractors#youtube
- By default yt-dlp picks clients that **don't currently need a PO token**. — https://github.com/yt-dlp/yt-dlp/wiki/Extractors#youtube
- **Recommended providers** (not affiliated with yt-dlp, but maintained by yt-dlp maintainers): `bgutil-ytdlp-pot-provider` (BgUtils) and `yt-dlp-getpot-wpc` (uses a real browser, as a fallback). Tokens are now bound to the video ID, so manually pasting tokens is "no longer recommended". — https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide
- Per the guide, **YouTube Premium** subscribers don't need a GVS PO token. — https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide
- **When you'd need a provider:** if you pass logged-in cookies, the default clients switch to `tv_downgraded,web`. Maintainers say that with cookies "you will have to use a po token provider" in some cases. — https://github.com/yt-dlp/yt-dlp#youtube , https://github.com/yt-dlp/yt-dlp/issues/17989
- **(inferred)** For public, non-age-restricted podcasts with no cookies, Pod_Convo v1 doesn't need a PO-token plugin. Keep it as a documented fallback, not a dependency.

## 3. Client selection (what yt-dlp does by default)

- **Current defaults** (master, 2026-12): `tv_samsung,visionos`. Logged-in users get `tv_downgraded,web`, and so do Premium users. `tv_samsung` is dropped when no JS runtime is present. Fallbacks such as `web_embedded` and `ios_producer` are added automatically. — https://github.com/yt-dlp/yt-dlp#youtube , https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/youtube/_video.py
- **These defaults change often.** In the last two months alone: `tv_samsung` was added and made default (2026.10.21, https://github.com/yt-dlp/yt-dlp/releases/tag/2026.10.21). `web` was temporarily removed and `ios_producer` added (2026.11.23, https://github.com/yt-dlp/yt-dlp/releases/tag/2026.11.23). The defaults were adjusted again to fix DRM'd `tv_samsung` formats (2026.12.06, https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.06 ; issue https://github.com/yt-dlp/yt-dlp/issues/17812).
- **(inferred)** Pod_Convo should **not hard-code `player_client`**. Let yt-dlp's defaults (which track YouTube) do the work, and only expose an "advanced/extra args" escape hatch.
- Note: the PO-Token-Guide's client table doesn't yet list `tv_samsung`, `visionos` or `ios_producer`. The wiki lags the code. — https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide

## 4. Cookies, logins and "Sign in to confirm you're not a bot"

- Cookies are only needed for "content that requires an account to access, such as private playlists, age-restricted videos and members-only content". — https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies
- **Account risk:** "By using your account with yt-dlp, you run the risk of it being banned (temporarily or permanently)… consider using a throwaway account." OAuth login "no longer works". — https://github.com/yt-dlp/yt-dlp/wiki/Extractors#youtube
- YouTube rotates account cookies on open tabs. The wiki's recipe is to export cookies from a private window that has `youtube.com/robots.txt` open, then close it. — https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies
- `--cookies-from-browser` supports brave, chrome, chromium, edge, firefox, opera, safari, vivaldi and whale. — https://github.com/yt-dlp/yt-dlp#filesystem-options
- **Rate limits** (guest): about 300 videos/hour (about 1000 webpage/player requests/hour). With an account: about 2000 videos/hour. The error is "This content isn't available, try again later". The suggested fix is a 5–10 s delay between downloads (`-t sleep`). — https://github.com/yt-dlp/yt-dlp/wiki/Extractors#common-youtube-errors , preset definition https://github.com/yt-dlp/yt-dlp#preset-aliases
- **The bot check:** it is still being reported (e.g. 2026-12-09, https://github.com/yt-dlp/yt-dlp/issues/18219). The maintainer workaround is passing cookies. **IP reputation matters:** a maintainer notes YouTube blocks "entire blocks related to VPS/VPN IP". A residential IP generally works and a datacenter IP often doesn't. — https://github.com/yt-dlp/yt-dlp/issues/17989
- **Security trap:** in https://github.com/yt-dlp/yt-dlp/issues/18219 a maintainer flagged a comment as "a malicious LLM-generated scam" command. **(inferred)** Pod_Convo docs should never tell users to paste commands from issue threads.
- **(inferred)** For one user on a home Mac downloading one episode at a time, the rate limits and bot checks should rarely trigger. Don't ship with cookies on by default. Offer `--cookies-from-browser` as an opt-in fallback, with the ban warning.

## 5. How often it breaks, how fast fixes ship, and how to update

**Release channels.** There are three: `stable`, `nightly` and `master`. Stable is "(mostly) monthly" and "often 'stale' and prone to external breakage". Nightly publishes "shortly before midnight UTC on any day that sees changes" and is "the **recommended channel for regular users**". The self-updater uses `-U` / `--update-to nightly`, and `--update-to CHANNEL@TAG` pins a version. — https://github.com/yt-dlp/yt-dlp#update-channels

**Observed cadence** (GitHub releases API, https://github.com/yt-dlp/yt-dlp/releases):
- 2026 stable releases: 01.29, 01.31, 02.04, 02.21, 03.03, 03.13, 03.17, 06.09, 07.04, 08.19, 10.21, 10.26, 11.23, 12.06. That is 14 in the year so far, including **a ~12-week gap from March to June**.
- Nightly builds landed on 2026-12-03, 12-04, 12-06, 12-07 and 12-08 (https://github.com/yt-dlp/yt-dlp-nightly-builds/releases).

**Breakage and fix examples (last ~3 months)**

| What broke | Reported | Fixed | Source |
|---|---|---|---|
| n-challenge solver crash (`a.addOnDisposeCallback is not a function`) on new player JS | 2026-11-23 14:02Z | Fixed ~1 h later; maintainer: "Fixed in stable 2026.11.23" | https://github.com/yt-dlp/yt-dlp/issues/18123 |
| 403s from a YouTube A/B test making `web_embedded` need PO tokens | 2026-11-03 | Closed 2026-11-14; workaround in thread: `--extractor-args youtube:player_client=default,-web_embedded` | https://github.com/yt-dlp/yt-dlp/issues/17989 |
| `tv_samsung` formats DRM-protected | 2026-10-12 | Closed 2026-12-06 (~8 weeks, labeled high-priority) | https://github.com/yt-dlp/yt-dlp/issues/17812 |
| 403 "even with deno" | 2026-09-08 | Closed 2026-10-12 | https://github.com/yt-dlp/yt-dlp/issues/17647 |
| `mweb`/`web_embedded` SABR-only in some sessions | 2026-09-10 | Still open | https://github.com/yt-dlp/yt-dlp/issues/17666 |

**(observed) Stale-version behaviour on this Mac.** Homebrew yt-dlp **2026.10.26** printed `Error solving n challenge … a.addOnDisposeCallback is not a function` (the #18123 bug), followed by "Some formats may be missing". **It still downloaded the audio (format 251)** using the JS-less `visionos` client. The same commands under **2026.12.06** (via `uvx`) ran with no warnings. So staleness *degraded* the result rather than breaking it this time. **(inferred)** You can't count on that next time.

**(observed) Homebrew lag.** `brew info` shows stable 2026.11.23 available, while upstream is already at 2026.12.06. Homebrew trails upstream by days.

**Security note on updating.** The 2026.10.21 release says "Old yt-dlp executables are vulnerable to man-in-the-middle attacks" through `certifi`. It advises users who may be targeted to avoid the self-updater and download the release manually. — https://github.com/yt-dlp/yt-dlp/releases/tag/2026.10.21

**(inferred) Update strategy for Pod_Convo:**
- Put yt-dlp in an app-managed Python env, not Homebrew: `pip install -U --pre "yt-dlp[default,curl-cffi]"`. That keeps `yt-dlp-ejs` version-matched and gives the nightly channel, which installs from PyPI dev releases per the README.
- Check for an update at app start (or daily). When a download fails, update once and retry. Log the yt-dlp and EJS versions with each job.
- Don't pin hard. If pinning for reproducibility, re-pin often, because a months-old pin will break.
- Treat Deno as a required system dependency (`brew install deno`) and check for it at startup.

## 6. Best audio-only format for transcription

**(observed)** `-J` on Lex Fridman Podcast #506 (3:40:01) listed these audio-only formats. All use `https` progressive download, with no fragments:

| id | codec | ~kbps | sample rate | size for 3h40m |
|---|---|---|---|---|
| 249 | opus (webm) | 49 | 48 kHz | 81 MB |
| 250 | opus (webm) | 81 | 48 kHz | 133 MB |
| 251 | opus (webm) | 139 | 48 kHz | 229 MB |
| 139 | AAC-HE (m4a) | 49 | 22.05 kHz | 80 MB |
| 140 | AAC-LC (m4a) | 129 | 44.1 kHz | 214 MB |

There are also `-drc` (dynamic-range-compressed) twins of each format. `-f bestaudio` picked **251**.

- OpenAI Whisper decodes any input via the ffmpeg CLI to **16 kHz mono 16-bit PCM** (`SAMPLE_RATE = 16000`, `-ac 1 -acodec pcm_s16le`). — https://github.com/openai/whisper/blob/main/whisper/audio.py
- whisper.cpp's CLI "currently runs only with 16-bit WAV files". It documents `ffmpeg -i input.mp3 -ar 16000 -ac 1 -c:a pcm_s16le output.wav`. — https://github.com/ggml-org/whisper.cpp#quick-start
- yt-dlp can re-encode with `-x --audio-format …` and has presets such as `-t mp3` and `-t aac`. — https://github.com/yt-dlp/yt-dlp#post-processing-options , https://github.com/yt-dlp/yt-dlp#preset-aliases
- **(inferred) Recommendation:** download `-f "bestaudio[acodec=opus]/bestaudio"` with **no `-x` re-encode**, keeping the original file. Then let the transcription step do the single ffmpeg convert to 16 kHz mono WAV. Speech is downsampled to 16 kHz anyway, so 249/250 would likely transcribe the same as 251. Still, 251 is only ~229 MB, and keeping the best source is cheap insurance for later audio playback in the UI. Skip `-drc` variants by default; their effect on ASR is unmeasured.

## 7. Download time for a 4 h audio file

- **(observed)** A 21:35 Lex Clips video (`HSlxgT_ENqM`), with `-f bestaudio` (251, 21.36 MiB), downloaded in about 1.5 s at **14.26 MiB/s** on 2026.12.06. Total wall time including extraction was 9.2 s, cold via `uvx`. On Homebrew 2026.10.26 it took 2 s at 9.02 MiB/s, with 4.7 s wall time.
- `-J` metadata extraction for the 3:40 episode took about 2.4–2.6 s wall time.
- **(inferred)** 4 h at format 251 is about 250 MB, so **≈20–30 s** at the observed 9–14 MiB/s, plus a few seconds of extraction. At format 249 (~90 MB) it is under 10 s. On a 50 Mbit/s home line, expect about 40 s (251). Downloading is negligible next to local Whisper on 4 h of audio.

## 8. Free metadata for later steps

**(observed)** Fields in `yt-dlp -J` for episode #506 (https://www.youtube.com/watch?v=69lmLakvDdE):

- `title` holds the topic plus "Lex Fridman Podcast #506" (episode number parseable). `uploader`/`channel` is "Lex Fridman", along with `uploader_id` `@lexfridman`, `channel_id`, `channel_follower_count` and `channel_is_verified`.
- `duration` (13201 s), `upload_date`, `timestamp`, `release_year`, `language` ("en"), `categories`, `tags`. **`tags[0]` was the guest's name** ("Daniel Kokotajlo").
- `description` (2,810 chars). Its **first sentence introduces the guest by name and role**. It also has a transcript link, episode links, sponsor list and an `OUTLINE` of timestamps.
- **`chapters`**: 14 entries of `{start_time, end_time, title}`, already parsed from the description outline. This gives chapter-aligned summaries directly.
- `heatmap`: 100 "most replayed" buckets.
- **`subtitles.en`** (uploaded by the channel) and **`automatic_captions`** (157 languages, including `en-orig`). Both are fetchable with `--skip-download --write-subs --write-auto-subs --sub-langs en,en-orig`. That took seconds and produced a 328 KB human `en.vtt` and a 2.1 MB `en-orig.vtt` with **word-level timestamps**. Formats include vtt, srt, json3, ttml and srv1–3.
- Also present: `view_count`, `like_count`, `comment_count`, `thumbnail`, `availability`, `live_status`, `age_limit`, `playable_in_embed`.
- Full field reference: https://github.com/yt-dlp/yt-dlp#output-template . For programmatic use the README says to parse `-J` / `--print`, not normal stdout, or to embed via the Python API. — https://github.com/yt-dlp/yt-dlp#embedding-yt-dlp
- **(inferred)** No speaker-turn labels exist anywhere in this metadata. Speaker *names* (host from `channel`, guest from `tags`/description first line/title) are available as hints for later diarization labeling.

## 9. Terms of use and legal posture (facts, not legal advice)

**YouTube Terms of Service** (dated and effective December 15, 2023; fetched 2026-12-09, https://www.youtube.com/static?template=terms):
- "You may view or listen to Content for your personal, non-commercial use."
- "You are not allowed to: access, reproduce, download, distribute, … or otherwise use any part of the Service or any Content except: (a) as expressly authorized by the Service; or (b) with prior written permission from YouTube and, if applicable, the respective rights holders;"
- "circumvent, disable, fraudulently engage with, or otherwise interfere with any part of the Service …, including security-related features or features that (a) prevent or restrict the copying or other use of Content …"
- "access the Service using any automated means (such as robots, botnets or scrapers) except (a) in the case of public search engines, in accordance with YouTube's robots.txt file; or (b) with YouTube's prior written permission;"

**youtube-dl takedown precedent:**
- On 2020-10-23 the RIAA sent GitHub a DMCA notice against youtube-dl. — https://github.com/github/dmca/blob/master/2020/10/2020-10-23-RIAA.md
- GitHub reinstated the repo on 2020-11-16, concluding "the allegations did not establish a violation of the law". GitHub also changed its §1201 review process to "err on the side of the developer" and created a $1M developer defense fund. — https://github.blog/news-insights/policy-news-and-insights/standing-up-for-developers-youtube-dl-is-back/

**yt-dlp's own policy:** it does "**not** support bypassing paywalls or unauthorized access of data" and "does **not** support downloads or decryption of any DRM protected content". It won't support sites primarily used for piracy. — https://github.com/yt-dlp/yt-dlp/blob/master/CONTRIBUTING.md#is-the-website-primarily-used-for-piracy . yt-dlp also has a **NO AI / NO LLM** contribution policy, relevant if Pod_Convo ever upstreams fixes. — https://github.com/yt-dlp/yt-dlp/blob/master/CONTRIBUTING.md

**How comparable OSS projects word it:**
- **cobalt:** "cobalt is a tool that makes downloading public content easier. it takes **zero liability**. the end user is responsible for what they download, how they use and distribute that content… cobalt is in no way a piracy tool" — https://github.com/imputnet/cobalt#ethics
- **Open Video Downloader (youtube-dl-gui):** "We do not condone the use of this software to violate local laws or platform terms of service (including the DMCA). Users are personally responsible for ensuring they use this software fairly and within legal boundaries." It also cites AGPL-3.0 §16 for no liability. — https://github.com/jely2002/youtube-dl-gui#license-and-disclaimer
- **Parabolic:** "Videos on YouTube and other sites may be subject to DMCA protection. The authors of Parabolic do not endorse, and are not responsible for, the use of this application in means that will violate these laws." — https://github.com/NickvisionApps/Parabolic#%EF%B8%8F-legal-copyright-disclaimer
- **Tartube:** "Anyone with concerns over the legality of downloading videos can disable that feature altogether." — https://github.com/axcore/tartube#readme

**(inferred) Implications for Pod_Convo:**
- Use a short README disclaimer in the Open Video Downloader style: personal use, the user is responsible, no endorsement of ToS or DMCA violations, not affiliated with YouTube or Google.
- Don't redistribute downloaded audio or transcripts, and don't host a shared server (local-only fits).
- Never touch DRM'd formats. yt-dlp already skips them.
- Not shipping cookies or PO-token tricks by default keeps the tool close to "what a logged-out browser can play".

## 10. Facts that may change other decisions (inferred unless noted)

1. **YouTube captions can be a free transcript fast path (observed).** Many podcasts (including Lex) upload human English subtitles, and almost all have auto-captions with word timings, fetchable in seconds with no media download. Options: (a) offer a "use YouTube captions" quick mode; (b) use captions as a fallback while Whisper runs; (c) use them to check Whisper output. Captions have no speaker labels.
2. **Many podcasts have RSS feeds with direct MP3s, avoiding YouTube entirely (observed).** Lex's feed `https://lexfridman.com/feed/podcast/` has `<enclosure … type="audio/mpeg">` items (e.g. episode #506, 164 MB, 3:48:01). Lex also publishes human transcripts, linked in each description. An RSS/podcast-URL input path would sidestep JS challenges, bot checks and the YouTube-ToS question.
3. **Deno (or Node ≥ 22) is a required runtime dependency**, not optional. Setup docs and any startup checks must include it.
4. **yt-dlp must self-update or be easily updated**. That requirement affects packaging: an app-managed venv is preferable to Homebrew or a frozen binary.
5. **Chapters come pre-parsed**, so "chapter-aligned summaries" need no description parsing for channels that publish an outline.

## Sources (primary)

- yt-dlp README (master, fetched 2026-12-09): https://github.com/yt-dlp/yt-dlp/blob/master/README.md
- yt-dlp wiki: EJS https://github.com/yt-dlp/yt-dlp/wiki/EJS · PO Token Guide https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide · Extractors https://github.com/yt-dlp/yt-dlp/wiki/Extractors
- yt-dlp source: https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/youtube/_video.py
- yt-dlp releases: https://github.com/yt-dlp/yt-dlp/releases · nightly: https://github.com/yt-dlp/yt-dlp-nightly-builds/releases
- yt-dlp issues: #17647, #17666, #17812, #17989, #18123, #18219 (https://github.com/yt-dlp/yt-dlp/issues/NNNNN)
- YouTube Terms of Service: https://www.youtube.com/static?template=terms
- GitHub on youtube-dl: https://github.blog/news-insights/policy-news-and-insights/standing-up-for-developers-youtube-dl-is-back/ · RIAA notice https://github.com/github/dmca/blob/master/2020/10/2020-10-23-RIAA.md
- Whisper: https://github.com/openai/whisper/blob/main/whisper/audio.py · whisper.cpp: https://github.com/ggml-org/whisper.cpp
- Local runs: yt-dlp 2026.10.26 (Homebrew) and 2026.12.06 (`uvx`), Deno 2.9.8, ffmpeg 8.1, macOS, 2026-12-09.
