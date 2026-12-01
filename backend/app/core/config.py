import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: no Docker, JUDGE_TOKEN="" (não definido) não deve esconder o segredo gerado em arquivo.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    app_name: str = "Maratona Python"
    debug: bool = False

    # Banco: SQLite para desenvolvimento, PostgreSQL em produção.
    # Ex.: postgresql+psycopg://maratona:senha@localhost:5432/maratona
    database_url: str = "sqlite:///./maratona.db"

    # Auth do professor (JWT). OBRIGATÓRIO na API (mínimo 32 caracteres aleatórios).
    # Fica vazio no serviço do juiz, que não precisa dele (menor privilégio).
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # JSON no .env: CORS_ORIGINS=["http://localhost:3000"]
    cors_origins: list[str] = ["http://localhost:3000"]

    # Confiar no último valor de X-Forwarded-For (só ative atrás de um proxy seu: Next.js, nginx).
    trust_proxy: bool = False

    # --- Juiz remoto ---
    # Se definido, a API NÃO fala com o Docker: envia o código ao serviço do juiz (app.judge.server),
    # que roda isolado, numa rede interna, e é o único com acesso ao docker.sock.
    judge_url: str | None = None  # ex.: http://judge:9000
    judge_token: str = ""  # segredo compartilhado API <-> juiz (mín. 32 caracteres)

    # --- Sandbox Docker ---
    sandbox_image: str = "maratona-runner:py3.11"
    sandbox_runtime: str | None = None  # "runsc" para gVisor (recomendado em produção)
    sandbox_cpus: float = 0.5
    sandbox_pids_limit: int = 64
    sandbox_tmpfs_mb: int = 16
    sandbox_overhead_memory_mb: int = 64  # memória do runner além do limite da questão
    # Containers simultâneos. Vazio = automático (nº de CPUs da máquina do juiz, entre 2 e 16).
    # Medido: com 4 fixos, a rajada de 50 envios no fim da prova levou ~30 s para drenar.
    sandbox_max_concurrent: int | None = None
    sandbox_queue_timeout_s: float = 60.0  # espera máxima por um slot (depois: 503, o front reenvia)

    @property
    def sandbox_slots(self) -> int:
        if self.sandbox_max_concurrent:
            return self.sandbox_max_concurrent
        return min(16, max(2, os.cpu_count() or 2))

    sandbox_startup_grace_s: float = 10.0  # folga p/ criação/início do container
    sandbox_output_limit_kb: int = 256
    sandbox_max_code_kb: int = 64
    sandbox_max_input_kb: int = 1024

    # --- Regras da prova ---
    executar_intervalo_min_s: float = 2.0  # rate limit do botão "Executar"

    # --- Rate limits (janela deslizante, em memória por processo) ---
    login_max_falhas_ip: int = 10  # por IP a cada 15 min
    login_max_falhas_email: int = 5  # por e-mail a cada 15 min
    # Códigos de sala inválidos por IP por minuto. Uma turma inteira costuma sair pelo MESMO IP
    # (NAT do laboratório), então o limite precisa absorver erros de digitação de todos.
    # Força bruta continua inviável: 31^6 ≈ 887 milhões de códigos.
    entrar_max_falhas_ip: int = 60


@lru_cache
def get_settings() -> Settings:
    # SECRETS_DIR="/a:/b": cada arquivo é um campo (ex.: /a/jwt_secret). Usado no Docker, onde o
    # serviço secrets-init gera segredos aleatórios. Variáveis de ambiente têm prioridade.
    dirs = [d for d in os.environ.get("SECRETS_DIR", "").split(":") if d and os.path.isdir(d)]
    return Settings(_secrets_dir=dirs or None)  # type: ignore[call-arg]
