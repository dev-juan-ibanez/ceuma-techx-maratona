FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 app
COPY . .
# A mesma imagem roda a API (usuário sem privilégios) e o juiz (precisa do docker.sock;
# o usuário é definido no compose). Comandos distintos por serviço.
USER app
CMD ["sh", "/app/docker-entrypoint.sh"]
