FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8000 DB=/var/data/twiggy.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY seed.py .
RUN python seed.py && useradd -u 10001 -m twiggy && mkdir -p /var/data && chown twiggy /var/data
COPY commerce.py server.py genie.py index.html ./
USER twiggy
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=4)"
CMD ["sh","-c","exec python -m uvicorn server:app --host 0.0.0.0 --port $PORT"]
