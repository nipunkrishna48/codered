---
title: SynthLM
emoji: 🦉
colorFrom: yellow
colorTo: gray
sdk: gradio
sdk_version: 4.44.1
app_file: app.py
pinned: false
license: apache-2.0
---

# SynthLM inference Space (free MVP)

Serves the public `spectrX/synthlm` GGUF (q8_0) through a single
textbox→textbox Gradio function. The CodeAtlas backend on Vercel calls it
via the Gradio queue API (`SYNTHLM_TRANSPORT=hf-space`,
`SYNTHLM_HF_SPACE_URL=https://<your-user>-synthlm.hf.space`).

## Deploy (one time, ~5 minutes)

1. On huggingface.co: **New Space** → SDK **Gradio**, hardware **ZeroGPU**
   (free personal accounts in good standing may run up to 2 ZeroGPU Spaces).
2. Upload `app.py`, `requirements.txt`, and this README into the Space.
3. Wait for the build, open the Space once so it wakes, and send a test
   prompt (raw ChatML):
   `<|im_start|>user\nWhat does this repo do?<|im_end|>\n<|im_start|>assistant\n`
4. Copy the Space URL (`https://<user>-synthlm.hf.space`) into the Vercel
   project's environment variables.

## Honest free-tier limits

ZeroGPU's free quota is small and queue-based: cold starts take 30–120 s and
heavy use returns queue-full errors. That is fine for an MVP/demo —
deterministic SynthLM features (structure, runbook, impact, citations,
Source Explorer) never call the model and keep working at $0 regardless.
Production-grade hosting would be a paid Inference Endpoint or a Docker
Space on CPU Basic (PRO) — see `docs/VERCEL_DEPLOY_PLAN.md` in the main repo.
