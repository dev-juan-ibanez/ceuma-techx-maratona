"""Cria um usuário da equipe (admin, professor ou monitor). Não há cadastro público.

Use para criar o PRIMEIRO administrador; depois, o admin gerencia os demais pelo painel.

Uso (a partir de backend/):  python -m scripts.criar_professor [--admin | --monitor]
No Docker:                   docker compose exec api python -m scripts.criar_professor --admin
"""

import getpass
import sys

from app.core.security import hash_senha
from app.db.session import SessionLocal
from app.models import Papel, Professor

if __name__ == "__main__":
    papel = Papel.ADMIN if "--admin" in sys.argv else Papel.MONITOR if "--monitor" in sys.argv else Papel.PROFESSOR
    print(f"Criando usuário com papel: {papel.value}")
    nome = input("Nome: ").strip()
    email = input("E-mail: ").strip().lower()
    senha = getpass.getpass("Senha (mín. 12 caracteres): ")
    if len(senha) < 12:
        raise SystemExit("Senha muito curta.")
    if senha != getpass.getpass("Confirme a senha: "):
        raise SystemExit("As senhas não conferem.")
    with SessionLocal() as db:
        db.add(Professor(nome=nome, email=email, senha_hash=hash_senha(senha), papel=papel))
        db.commit()
    print(f"Usuário criado ({papel.value}).")
