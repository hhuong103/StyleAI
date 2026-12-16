FROM python:3.13-slim-bookworm

ENV PYTHONUNBUFFERED=1 CUDA_VISIBLE_DEVICES=""
WORKDIR /app/VTON_CPU_T14_2A
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libegl1 libgles2 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./
EXPOSE 8765
CMD ["python", "web_server.py", "--host", "0.0.0.0"]
