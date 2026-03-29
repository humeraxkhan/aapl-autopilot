FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Create dirs
RUN mkdir -p data logs output

# Run pipeline then start API
EXPOSE 8000

CMD ["sh", "-c", "python pipeline.py && uvicorn api.main:app --host 0.0.0.0 --port 8000"]
