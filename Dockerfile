FROM python:3.9-slim

WORKDIR /app

COPY app.py .

RUN pip install flask

ENV PYTHONUNBUFFERED=1

CMD ["python", "-u", "app.py"]