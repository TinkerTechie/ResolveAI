FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir 'transformers>=4.53,<5' 'faster-whisper>=1.1,<2' pillow fastapi uvicorn python-multipart
RUN mkdir -p /tmp/hf && chown 10001 /tmp/hf
COPY service.py .
ENV HF_HOME=/tmp/hf
USER 10001
CMD ["uvicorn","service:api","--host","0.0.0.0","--port","8100","--no-access-log"]
