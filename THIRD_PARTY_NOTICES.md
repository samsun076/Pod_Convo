# Third-party notices

Pod_Convo itself is MIT-licensed (see `LICENSE`). It uses or downloads the software, models and data below. Each keeps its own licence.

There are three kinds:

- **Shipped with Pod_Convo:** the built web app (`src/pod_convo/static/`) contains code and fonts from the npm packages under "Web app". Their notices are below.
- **Installed alongside it:** `uv` installs the Python packages from PyPI when you install Pod_Convo. Each comes with its own licence file.
- **Downloaded on first use:** the speech-to-text models, the speaker-label helper and its models, and SponsorBlock data.

## Web app (shipped)

These end up inside the built web app.

| Package | Licence | Copyright |
|---|---|---|
| `react`, `react-dom` (with `scheduler`) | MIT | © Meta Platforms, Inc. and affiliates |
| `radix-ui` | MIT | © 2022 WorkOS |
| `class-variance-authority` | Apache-2.0 | © Joe Bell |
| `clsx` | MIT | © Luke Edwards |
| `lucide-react` | ISC | © 2026 Lucide Icons and Contributors; © 2013-present Cole Bemis (Feather, MIT) |
| `tailwind-merge` | MIT | © 2021 Dany Castillo |
| `tailwindcss` | MIT | © Tailwind Labs, Inc. |
| `tw-animate-css` | MIT | © 2025 Wombosvideo |
| `shadcn` (its `tailwind.css`, and the shadcn/ui component code we copied into `web/src/components/ui/`) | MIT | © 2023 shadcn |
| `@fontsource/inter` (Inter font) | SIL Open Font License 1.1 | © 2016 The Inter Project Authors (https://github.com/rsms/inter) |
| `@fontsource/inter-tight` (Inter Tight font) | SIL Open Font License 1.1 | © 2022 The Inter Project Authors (https://github.com/rsms/inter-tight) |
| `@fontsource/jetbrains-mono` (JetBrains Mono font) | SIL Open Font License 1.1 | © 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono) |
| `@tailwindcss/vite` | MIT | © Tailwind Labs, Inc. (build tool only; nothing of it ships) |

The full MIT, ISC and SIL Open Font License texts are at the end of this file. Apache-2.0: https://www.apache.org/licenses/LICENSE-2.0

## Getting the audio

### yt-dlp

- What: downloads the audio and details of a YouTube video. Installed as a Python package; Pod_Convo also updates it in the background.
- Source: https://github.com/yt-dlp/yt-dlp
- Licence: The Unlicense (public domain), https://unlicense.org/
- It installs `yt-dlp-ejs` (Unlicense; its bundled JavaScript parts are MIT and ISC), `mutagen` (GPL-2.0-or-later), `pycryptodomex`, `brotli`, `websockets`, `requests`, `certifi` and `curl_cffi` (see the Python table).

### Deno

- What: the JavaScript runtime yt-dlp uses to solve YouTube's challenges. Installed by the `deno` Python package, which carries the official Deno binary.
- Source: https://github.com/denoland/deno (Python package: https://pypi.org/project/deno/)
- Licence: MIT. Copyright 2018-2026 the Deno authors.

### ffmpeg (via imageio-ffmpeg)

- What: turns the downloaded audio into 16 kHz mono for speech-to-text. Pod_Convo runs it as a separate program; it doesn't link to it.
- Source: https://ffmpeg.org/ ; the binary comes inside the `imageio-ffmpeg` Python package, https://github.com/imageio/imageio-ffmpeg
- Licence: the ffmpeg binary in `imageio-ffmpeg` is built with `--enable-gpl` (it includes x264 and x265), so it is under the GNU General Public License, version 2 or later, https://www.gnu.org/licenses/old-licenses/gpl-2.0.html . FFmpeg's source is at https://ffmpeg.org/download.html . The `imageio-ffmpeg` wrapper is BSD-2-Clause, © 2019-2025 imageio.

## Speech-to-text

### mlx-audio

- What: runs Cohere Transcribe on Apple Silicon.
- Source: https://github.com/Blaizzy/mlx-audio
- Licence: MIT. Copyright (c) 2024 Prince Canuma.

### mlx-whisper

- What: runs the Whisper fallback on Apple Silicon. Built on MLX (`mlx`, MIT, © 2023 Apple Inc.).
- Source: https://github.com/ml-explore/mlx-examples/tree/main/whisper
- Licence: MIT. Copyright © 2023 Apple Inc.

### Cohere Transcribe 2 Nano and Cohere Transcribe 2 (models)

- What: the speech-to-text models. "Fast" (Nano, default) downloads on first use; "Best" downloads only when picked. Downloaded from Hugging Face, no account or token needed.
- Sources: https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano and https://huggingface.co/CohereLabs/cohere-transcribe-2.0
- Licence: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0
- Made by Cohere Labs.

### Whisper large-v3-turbo (model)

- What: the hidden fallback speech-to-text model, downloaded only if Cohere Transcribe fails. Downloaded from Hugging Face as MLX's conversion, no account or token needed.
- Sources: https://huggingface.co/openai/whisper-large-v3-turbo and https://huggingface.co/mlx-community/whisper-large-v3-turbo
- Licence: MIT, https://github.com/openai/whisper/blob/main/LICENSE . Copyright (c) 2022 OpenAI. The MLX files are a conversion by the mlx-community.

## Python packages (installed by uv)

Every package installing Pod_Convo pulls in on a Mac with Apple Silicon, with the licence its package declares. The test `tests/test_licences.py` fails if a new one appears without a line here.

| Package | Version | Licence |
|---|---|---|
| `annotated-doc` | 0.0.7 | MIT |
| `annotated-types` | 0.8.0 | MIT |
| `anyio` | 4.16.0 | MIT |
| `brotli` | 1.2.1 | None |
| `certifi` | 2026.11.20 | None |
| `cffi` | 2.1.1 | MIT-0 |
| `charset-normalizer` | 3.5.3 | None |
| `click` | 8.5.1 | BSD-3-Clause |
| `curl_cffi` | 0.17.1 | MIT |
| `deno` | 2.9.9 | MIT |
| `fastapi` | 0.167.0 | MIT |
| `filelock` | 4.5.0 | MIT |
| `fsspec` | 2026.9.0 | BSD-3-Clause |
| `h11` | 0.16.0 | None |
| `hf-xet` | 1.8.2 | Apache-2.0 |
| `httpcore2` | 2.18.1 | BSD-3-Clause |
| `httpx2` | 2.18.1 | BSD-3-Clause |
| `huggingface_hub` | 2.7.0 | None |
| `idna` | 3.22 | BSD-3-Clause |
| `imageio-ffmpeg` | 0.8.2 | None |
| `Jinja2` | 3.1.6 | BSD-3-Clause |
| `kernels` | 0.19.1 | None |
| `llvmlite` | 0.50.0 | BSD-2-Clause AND Apache-2.0 WITH LLVM-exception |
| `markdown-it-py` | 4.3.0 | MIT |
| `MarkupSafe` | 3.0.4 | BSD-3-Clause |
| `mdurl` | 0.1.2 | MIT |
| `miniaudio` | 1.73 | MIT |
| `mlx` | 0.32.5 | None |
| `mlx-audio` | 0.6.10 | MIT |
| `mlx-metal` | 0.32.5 | None |
| `mlx-whisper` | 0.4.3 | None |
| `more-itertools` | 11.2.1 | MIT |
| `mpmath` | 1.3.0 | BSD-3-Clause |
| `mutagen` | 1.48.1 | GPL-2.0-or-later |
| `networkx` | 3.7 | BSD-3-Clause |
| `numba` | 0.68.1 | BSD-2-Clause |
| `numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `opentelemetry-api` | 1.46.1 | Apache-2.0 |
| `packaging` | 26.4 | Apache-2.0 OR BSD-2-Clause |
| `pycparser` | 3.12 | BSD-3-Clause |
| `pycryptodomex` | 3.24.2 | BSD-2-Clause; some files public domain |
| `pydantic` | 2.14.4 | MIT |
| `pydantic_core` | 2.50.5 | MIT |
| `Pygments` | 2.21.0 | BSD-2-Clause |
| `PyYAML` | 6.0.4 | None |
| `regex` | 2026.12.10 | Apache-2.0 AND CNRI-Python |
| `requests` | 2.34.2 | None |
| `rich` | 15.0.0 | None |
| `safetensors` | 0.8.0 | Apache-2.0 |
| `scipy` | 1.18.1 | BSD-3-Clause |
| `sentencepiece` | 0.2.3 | Apache-2.0 |
| `setuptools` | 84.2.1 | MIT |
| `shellingham` | 1.5.4 | ISC |
| `sounddevice` | 0.5.6 | MIT |
| `starlette` | 1.10.0 | BSD-3-Clause |
| `sympy` | 1.14.0 | BSD-3-Clause |
| `tiktoken` | 0.14.0 | MIT |
| `tokenizers` | 0.23.3 | Apache-2.0 |
| `tomlkit` | 0.15.3 | MIT |
| `torch` | 2.15.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib |
| `tqdm` | 4.70.1 | None |
| `transformers` | 5.27.0 | Apache-2.0 |
| `truststore` | 0.10.5 | MIT |
| `typer` | 0.29.3 | MIT |
| `typing_extensions` | 4.16.0 | PSF-2.0 |
| `typing-inspection` | 0.4.5 | MIT |
| `urllib3` | 2.8.0 | MIT |
| `uvicorn` | 0.56.0 | BSD-3-Clause |
| `websockets` | 17.4 | BSD-3-Clause |
| `yt-dlp` | 2026.12.06 | Unlicense |
| `yt-dlp-ejs` | 0.9.0 | Unlicense AND MIT AND ISC |

## SponsorBlock data

- What: people-submitted times of sponsor reads and self-promotion in YouTube videos. Fetched at run time (one request per Summary), used only as hints for finding Ad breaks; none of it ships with Pod_Convo.
- Source: https://sponsor.ajay.app/ (API: https://wiki.sponsor.ajay.app/w/API_Docs)
- Licence: CC BY-NC-SA 4.0, https://creativecommons.org/licenses/by-nc-sa/4.0/
- Credit: Uses SponsorBlock data from https://sponsor.ajay.app/

## Speaker-label helper (`pod-convo-speakers`)

The helper is built from `helper/` and released on this repo's GitHub releases. The models are not inside it: FluidAudio downloads them from Hugging Face on first run, with no account or token.

### FluidAudio

- What: the Swift / Core ML library the helper is built on. Compiled into the helper.
- Source: https://github.com/FluidInference/FluidAudio (version 0.18.6)
- Licence: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0
- Copyright: FluidInference.

FluidAudio itself includes:

- **fastcluster**: BSD 2-Clause. © 2011 Daniel Müllner (until 1.1.23); © Google Inc. (from 1.1.24). All rights reserved. Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met: redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer; redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution. THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
- **VBx** clustering (Brno University of Technology): Apache License 2.0.

### Nemotron 3 Diarization (default speaker-label model)

- What: NVIDIA's speaker-diarization model, as FluidInference's Core ML conversion (`offline` preset). Downloaded on first run.
- Sources: https://huggingface.co/nvidia/Nemotron-3-Diarization and https://huggingface.co/FluidInference/nemotron-3-diarization-coreml
- Licence: OpenMDW License Agreement, version 1.1, https://openmdw.ai/license/1-1
- Notice: Nemotron 3 Diarization is made by NVIDIA Corporation and made available under the OpenMDW License Agreement 1.1. The Core ML files are modified conversions by FluidInference.

### pyannote community-1 (fallback speaker-label model)

- What: pyannote's speaker-diarization pipeline, as FluidInference's Core ML conversion. Downloaded only if Nemotron 3 can't be used.
- Sources: https://huggingface.co/pyannote/speaker-diarization-community-1 and https://huggingface.co/FluidInference/speaker-diarization-coreml
- Licence: Creative Commons Attribution 4.0 International (CC-BY-4.0), https://creativecommons.org/licenses/by/4.0/
- Attribution: the community-1 pipeline is by pyannote (CNRS); the speaker-embedding model is by WeSpeaker; the PLDA parameters are by Brno University of Technology / BUT Speech@FIT. The Core ML files are modified conversions by FluidInference (fixed input shapes, mixed-precision storage, compiled for Apple platforms).

## Licence texts

### MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

### ISC License

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

### SIL Open Font License 1.1

Applies to Inter, Inter Tight and JetBrains Mono, with the copyright lines in the Web app table above.

```
-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
```
