FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
# Agent-only Windows packages are skipped automatically by the platform markers.
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Train the AI model at build time so the image is self-contained.
RUN python ai_model/dataset_gen.py && python ai_model/train.py

EXPOSE 5000
ENV HOST_IP=0.0.0.0
CMD ["python", "backend/app.py"]
