import os, io, subprocess, hashlib
from typing import Protocol
from PIL import Image, ImageOps
import numpy as np
import boto3, httpx
from botocore.config import Config
from botocore.exceptions import ClientError
from pypdf import PdfReader
from .guard import unsafe, intent


class ASR(Protocol):
    def transcribe(self, wav: bytes) -> str: ...


class Whisper:
    def transcribe(self, wav):
        url = os.getenv("WHISPER_URL")
        if not url:
            raise ValueError("ASR disabled")
        headers = {}
        if os.getenv("WHISPER_KEY"):
            headers["Authorization"] = "Bearer " + os.environ["WHISPER_KEY"]
        r = httpx.post(
            url,
            headers=headers,
            data={"model": "whisper-1"},
            files={"file": ("note.wav", wav, "audio/wav")},
            timeout=25,
        )
        r.raise_for_status()
        return r.json()["text"][:4000]


def store(key, data=None):
    s = boto3.client(
        "s3",
        endpoint_url=os.environ["S3_ENDPOINT"],
        aws_access_key_id="resolve",
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=8,
            retries={"max_attempts": 2},
        ),
    )
    bucket = os.environ["BUCKET"]
    if data is None:
        return s.get_object(Bucket=bucket, Key=key)["Body"].read(8388609)
    try:
        s.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        try:
            s.create_bucket(Bucket=bucket)
        except s.exceptions.BucketAlreadyOwnedByYou:
            pass
    s.put_object(Bucket=bucket, Key=key, Body=data)


def media_type(b):
    if b.startswith((b"\xff\xd8\xff", b"\x89PNG")):
        return "image"
    if b.startswith(b"%PDF-"):
        return "pdf"
    if (
        b.startswith((b"RIFF", b"OggS", b"ID3", b"\xff\xfb", b"\x1aE\xdf\xa3"))
        or b[4:8] == b"ftyp"
    ):
        return "audio"
    raise ValueError("Unsupported file")


def inspect(b, provider: ASR | None = None):
    kind = media_type(b)
    report = {
        "type": kind,
        "sha256": hashlib.sha256(b).hexdigest(),
        "trust": "unverified",
    }
    if kind == "image":
        with Image.open(io.BytesIO(b), formats=["JPEG", "PNG"]) as im:
            if im.width * im.height > 12000000:
                raise ValueError()
            im = ImageOps.exif_transpose(im).convert("L")
            im.thumbnail((1400, 1400))
            a = np.asarray(im, dtype=float)
            report["blurry"] = bool(
                min(a.shape) < 200 or np.var(np.diff(a, n=2, axis=0)) < 40
            )
            out = io.BytesIO()
            im.save(out, format="PNG")
            if os.getenv("VISION_URL") and not report["blurry"]:
                try:
                    result = (
                        httpx.post(
                            os.environ["VISION_URL"],
                            files={"file": ("photo.png", out.getvalue(), "image/png")},
                            timeout=20,
                        )
                        .raise_for_status()
                        .json()["suggestion"]
                    )
                    if result in (
                        "possible damage",
                        "appears intact",
                        "unrelated",
                        "uncertain",
                    ):
                        report["visual_hint"] = result
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    report["visual_hint"] = "unavailable"
            text = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "eng+hin"],
                input=out.getvalue(),
                capture_output=True,
                check=True,
                timeout=12,
            ).stdout.decode()[:4000]
    elif kind == "pdf":
        pdf = PdfReader(io.BytesIO(b), strict=True)
        text = " ".join(p.extract_text()[:2000] for p in pdf.pages[:3])[:4000]
    else:
        wav = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-protocol_whitelist",
                "pipe",
                "-i",
                "pipe:0",
                "-t",
                "60",
                "-vn",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "wav",
                "pipe:1",
            ],
            input=b,
            capture_output=True,
            timeout=15,
            check=True,
        ).stdout
        text = (provider or Whisper()).transcribe(wav)
    if text.strip() and not unsafe(text):
        from .classifier import classify

        report["suggestion"] = classify([text[:2000]])[0]
    return dict(
        report, injection=unsafe(text), signal=intent(text), readable=bool(text.strip())
    )
