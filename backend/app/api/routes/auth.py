from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, ProfessorAtual
from app.core.permissoes import responsaveis_possiveis
from app.core.ratelimit import exigir_dentro_do_limite, falhas_login_email, falhas_login_ip, ip_do_cliente
from app.core.security import criar_token_professor, hash_senha, verificar_senha
from app.models import Professor
from app.schemas.auth import AlterarSenhaIn, LoginIn, PerfilIn, ProfessorOut, ResponsavelOut, TokenOut
from app.services.auditoria import registrar

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(dados: LoginIn, request: Request, db: DB) -> TokenOut:
    ip = ip_do_cliente(request)
    email = dados.email.strip().lower()
    # Limite por IP (força bruta) E por e-mail (credential stuffing distribuído).
    exigir_dentro_do_limite(falhas_login_ip, ip)
    exigir_dentro_do_limite(falhas_login_email, email)

    prof = db.scalar(select(Professor).where(Professor.email == email))
    # verificar_senha roda o Argon2 mesmo se o e-mail não existir (evita enumeração por tempo).
    ok = verificar_senha(dados.senha, prof.senha_hash if prof else None)
    if not ok or prof is None or not prof.ativo:
        falhas_login_ip.registrar(ip)
        falhas_login_email.registrar(email)
        motivo = "conta desativada" if ok and prof is not None else "e-mail ou senha inválidos"
        registrar(
            db,
            None,
            "login.falha",
            f"Tentativa de login recusada ({motivo})",
            nome_sem_usuario=email,
            alvo_tipo="usuario" if prof else None,
            alvo_id=prof.id if prof else None,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos")
    falhas_login_email.limpar(email)
    registrar(db, prof, "login", "Entrou no sistema")
    return TokenOut(access_token=criar_token_professor(prof.id))


@router.get("/me", response_model=ProfessorOut)
def me(prof: ProfessorAtual, db: DB) -> ProfessorOut:
    return ProfessorOut(
        id=prof.id,
        nome=prof.nome,
        email=prof.email,
        papel=prof.papel.value,
        responsaveis=[ResponsavelOut(id=p.id, nome=p.nome) for p in responsaveis_possiveis(db, prof)],
        auxilia=[
            ResponsavelOut(id=p.id, nome=p.nome) for p in sorted(prof.professores_auxiliados, key=lambda p: p.nome)
        ],
    )


@router.patch("/me", response_model=ProfessorOut)
def atualizar_perfil(dados: PerfilIn, prof: ProfessorAtual, db: DB) -> ProfessorOut:
    """Configurações do perfil: o próprio usuário muda nome e e-mail (o papel continua com o admin)."""
    mudancas: dict = {}
    if dados.nome and dados.nome != prof.nome:
        mudancas["nome"] = {"de": prof.nome, "para": dados.nome}
    if dados.email and dados.email != prof.email:
        # O e-mail é o login: exige a senha atual (quem pegou um computador logado não sequestra a conta).
        chave = f"senha:{prof.id}"
        exigir_dentro_do_limite(falhas_login_email, chave)
        if not dados.senha_atual or not verificar_senha(dados.senha_atual, prof.senha_hash):
            falhas_login_email.registrar(chave)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Para trocar o e-mail, informe a senha atual correta")
        if db.scalar(select(Professor.id).where(Professor.email == dados.email, Professor.id != prof.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Já existe um usuário com este e-mail")
        mudancas["email"] = {"de": prof.email, "para": dados.email}
    if not mudancas:
        return me(prof, db)
    if "nome" in mudancas:
        prof.nome = dados.nome
    if "email" in mudancas:
        prof.email = dados.email
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe um usuário com este e-mail") from None
    partes = " e ".join({"nome": "o nome", "email": "o e-mail"}[k] for k in mudancas)
    registrar(
        db,
        prof,
        "perfil.editar",
        f"Alterou {partes} do próprio perfil",
        alvo_tipo="usuario",
        alvo_id=prof.id,
        detalhes=mudancas,
    )
    return me(prof, db)


@router.post("/senha", status_code=status.HTTP_204_NO_CONTENT)
def alterar_senha(dados: AlterarSenhaIn, prof: ProfessorAtual, db: DB) -> None:
    """Troca a senha do professor logado (exige a senha atual; tentativas erradas contam no rate limit)."""
    chave = f"senha:{prof.id}"
    exigir_dentro_do_limite(falhas_login_email, chave)
    if not verificar_senha(dados.senha_atual, prof.senha_hash):
        falhas_login_email.registrar(chave)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Senha atual incorreta")
    if dados.nova_senha == dados.senha_atual:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A nova senha deve ser diferente da atual")
    prof.senha_hash = hash_senha(dados.nova_senha)
    db.commit()
    registrar(db, prof, "senha.alterar", "Alterou a própria senha")
