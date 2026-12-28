"""Internal CPU inference only. No financial decisions."""

import io
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, HTTPException
from PIL import Image
from faster_whisper import WhisperModel
import torch
from transformers import CLIPModel, CLIPProcessor

lock = threading.Lock()


@asynccontextmanager
async def startup(app):
    app.state.speech = WhisperModel(
        "small", device="cpu", compute_type="int8", cpu_threads=3
    )
    name = "openai/clip-vit-base-patch32"
    app.state.model = CLIPModel.from_pretrained(name, use_safetensors=True).eval()
    app.state.encoder = CLIPProcessor.from_pretrained(name)
    yield


api = FastAPI(lifespan=startup, docs_url=None, redoc_url=None)


@api.post("/speech")
def speech(file: bytes = File()):
    if len(file) > 2100000 or not file.startswith(b"RIFF"):
        raise HTTPException(422)
    with lock:
        segments, _ = api.state.speech.transcribe(
            io.BytesIO(file), beam_size=1, vad_filter=True
        )
        return {"text": " ".join(x.text for x in segments)[:4000]}


@api.post("/vision")
def vision(file: bytes = File()):
    if len(file) > 5000000:
        raise HTTPException(413)
    with (
        Image.open(io.BytesIO(file), formats=["PNG"]) as im,
        lock,
        torch.inference_mode(),
    ):
        if im.width * im.height > 2000000:
            raise HTTPException(413)
        batch = api.state.encoder(
            text=[
                "a visibly damaged broken product or crushed parcel",
                "an intact undamaged product",
                "a document or unrelated scene",
            ],
            images=im.convert("RGB"),
            return_tensors="pt",
            padding=True,
        )
        scores = api.state.model(**batch).logits_per_image[0].softmax(dim=0)
        idx = int(scores.argmax())
        return {
            "suggestion": ["possible damage", "appears intact", "unrelated"][idx]
            if float(scores[idx]) >= 0.75
            else "uncertain"
        }
