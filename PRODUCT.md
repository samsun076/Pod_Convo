# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Undecided. Owned by the map ticket "Which language and web stack?" (https://github.com/samsun076/Pod_Convo/issues/11). Runs natively on macOS at localhost.

## Users

First: the author, a curious person who wants the substance of long video podcasts (often 3–4 hours) without listening to every minute. Later: people like them, once the app is open-sourced as a community utility.

## Product Purpose

Paste a YouTube podcast link and get the Episode back as something you can read and talk to: our own clean Transcript with speakers and timestamps, a Summary of the main talking points, and a Chat with an AI grounded in the Transcript. Success is getting the meat of an Episode in a fraction of the listening time, and trusting it because every point can be checked against the moment it was said.

## Positioning

All four, together:

- Runs on your own Mac; the Episode's files are yours (plain files, one folder per Episode). No cloud account.
- Chat uses your own `claude` / `codex` CLI login, with an API key as fallback. No new subscription.
- Everything links to the moment: Transcript lines, Summary points and Chat answers jump back to that second of the video.
- A full clean Transcript, every real word kept and labelled by speaker, not just a summary.

## Operating Context

Evenings, on a laptop, settled in to dig into one Episode: reading, skimming, asking questions, jumping to moments in the video. Processing a long Episode takes ~15–30 minutes behind a progress screen, so adding an Episode and reading one are separate moments.

## Capabilities and Constraints

- Chat is the main part of the Hub, not a sidebar. Transcript and Summary support it.
- Mini notes in v1, kept small: a Chat answer you keep, with its links back to the moment. No free-form notes.
- Vocabulary (see `GLOSSARY.md`): Show, Episode, Transcript, Summary, Chat, Hub. The Hub is an Episode's home, gathering its Transcript, Summary and Chat.
- Transcript clean-up is light: punctuation, filler words dropped, every real word kept. No AI rewrite.
- YouTube is the only source in v1.
- Out of v1: links between Episodes, export to other apps, extra Hub layers (free-form notes, action items, topics).
- Open: Hub layout, number of Chats per Episode, Summary contents, setup and settings screens (each a ticket or fog on the map: https://github.com/samsun076/Pod_Convo/issues/1).

## Brand Commitments

"Pod_Convo" is a provisional name; the final name is decided later. No logo or assets yet.

## Evidence on Hand

None yet. No real Episodes processed, no users, no testimonials. Any sample Episode in a design is synthetic and must be labelled so.

## Product Principles

1. The Transcript is the truth; the Summary and Chat point back to it, never replace it.
2. Every claim is one click from the moment it was said.
3. Yours, locally: your Mac, your files, your AI login.
4. Built for a long, settled read, not a quick feed.
