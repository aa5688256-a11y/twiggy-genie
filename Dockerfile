FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD uvicorn app.server:app --host 0.0.0.0 --port ${PORT:-8000}
