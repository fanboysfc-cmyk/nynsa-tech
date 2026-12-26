FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY backend ./backend
COPY frontend ./frontend
COPY supabase ./supabase
RUN pip install --no-cache-dir -e .
EXPOSE 10000
CMD ["python","-m","uvicorn","backend.app:app","--host","0.0.0.0","--port","10000"]
