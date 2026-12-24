FROM python:3.15-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus-multiproc

COPY requirements.txt .

# Install the fixed setuptools release and application dependencies, then
# remove pip itself (including its vendored packages) from the runtime image.
# The running Flask/Gunicorn service does not install packages.
RUN python -m pip install --no-cache-dir "setuptools==84.1.0" -r requirements.txt \
    && python -m pip check \
    && python -m pip uninstall --yes pip

COPY app.py gunicorn.conf.py ./

RUN useradd --create-home --uid 10001 appuser

USER appuser

EXPOSE 5000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=3).close()"

CMD ["gunicorn", "--config", "gunicorn.conf.py", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "--error-logfile", "-", "--graceful-timeout", "20", "app:app"]
