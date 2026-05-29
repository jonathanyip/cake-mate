FROM python:3.12-slim

RUN groupadd -r cakemate && useradd -r -g cakemate -d /app -s /sbin/nologin cakemate

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

RUN chown -R cakemate:cakemate /app
USER cakemate

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
