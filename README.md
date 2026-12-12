# Pod_Convo (working name)

Turn long-form YouTube podcasts into clean transcripts, summaries, and a hub you can chat with. Runs on your Mac.

## Install

Needs a Mac with Apple Silicon (M1 or newer) and macOS 15 or newer. Paste this line into Terminal:

```sh
curl -LsSf https://raw.githubusercontent.com/samsun076/Pod_Convo/main/install.sh | sh
```

It installs [uv](https://docs.astral.sh/uv/) if you don't have it, then Pod_Convo. No admin password, Homebrew, Xcode or Node needed.

Then open **Pod_Convo** from Spotlight. You can keep it in your Dock. It opens in its own window if you have Chrome or Edge, otherwise in a browser tab. Closing the window doesn't stop it, so Episodes keep processing; it quits by itself after 30 minutes with no window open and nothing to do.

## Update

```sh
uv tool upgrade pod-convo
```

## Note

You are responsible for what you download. Pod_Convo doesn't condone breaking YouTube's terms or copyright law.

## Licence

Pod_Convo is free and open source under the MIT licence: see [`LICENSE`](LICENSE). The software, models and data it uses or downloads keep their own licences, listed with their credits in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
