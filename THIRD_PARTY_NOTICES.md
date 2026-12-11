# Third-party notices

Pod_Convo uses or downloads the software and models below. Each keeps its own licence.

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
