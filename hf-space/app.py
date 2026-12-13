"""SynthLM inference Space (free MVP model hosting).

Deploy: create a Gradio Space on Hugging Face, set hardware to ZeroGPU,
upload this folder's files (app.py, requirements.txt, README.md).
The Space downloads the public GGUF from spectrX/synthlm (no token needed
for a public model) and serves one textbox->textbox Gradio function that
the Vercel backend calls through the queue API. See README.md here.
"""
import gradio as gr
from huggingface_hub import hf_hub_download
from llama_cpp import Llama

MODEL_ID = "spectrX/synthlm"
MODEL_FILE = "synthlm-q8_0.gguf"

_llm = None


def _load() -> Llama:
    global _llm
    if _llm is None:
        path = hf_hub_download(MODEL_ID, MODEL_FILE)
        _llm = Llama(model_path=path, n_ctx=8192, n_gpu_layers=999, verbose=False)
    return _llm


def _generate(prompt: str) -> str:
    out = _load()(prompt, max_tokens=400, temperature=0.1, top_p=0.85, top_k=20,
                  stop=["<|im_end|>", "<|im_start|>"])
    return out["choices"][0]["text"].strip()


# ZeroGPU: decorator is a no-op (runs on CPU) when the `spaces` package or a
# GPU is unavailable, so the Space still works on plain CPU hardware.
try:
    import spaces

    generate = spaces.GPU(duration=120)(_generate)
except Exception:  # pragma: no cover - environment dependent
    generate = _generate


demo = gr.Interface(
    fn=generate,
    inputs=gr.Textbox(lines=10, label="Prompt (ChatML)"),
    outputs=gr.Textbox(label="SynthLM response"),
    title="SynthLM",
    description="Read-only codebase analyst. Called by the CodeAtlas backend; raw ChatML in, answer out.",
)

if __name__ == "__main__":
    demo.launch()
