FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --uid 10001 --create-home iris
COPY iris ./iris
COPY tests ./tests
USER iris
ENTRYPOINT ["python", "-m", "iris"]
CMD ["--help"]
