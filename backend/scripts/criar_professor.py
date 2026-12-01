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
from scripts.questao_padrao import garantir_boas_vindas

if __name__ == "__main__":
    papel = Papel.ADMIN if "--admin" in sys.argv else Papel.MONITOR if "--monitor" in sys.argv else Papel.PROFESSOR
    print(f"Criando usuário com papel: {papel.value}")
    nome = input("Nome: ").strip()
    email = input("E-mail: ").strip().lower()
    senha = getpass.getpass("Senha (mín. 8 caracteres): ")
    if len(senha) < 8:
        raise SystemExit("Senha muito curta.")
    if senha != getpass.getpass("Confirme a senha: "):
        raise SystemExit("As senhas não conferem.")
    with SessionLocal() as db:
        db.add(Professor(nome=nome, email=email, senha_hash=hash_senha(senha), papel=papel))
        db.commit()
        q = garantir_boas_vindas(db)  # banco zerado: a questão padrão nasce com o primeiro usuário
    print(f"Usuário criado ({papel.value}).")
    if q is not None:
        print(f'Questão padrão "{q.titulo}" disponível no banco de questões (#{q.id}).')
