"""Hash de senhas/PIN, tokens e autenticação de sessão."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, Header, HTTPException, Query, status

from .config import config
from .db import buscar_um, transacao

ITERACOES = 240_000


def agora() -> datetime:
    return datetime.now(timezone.utc)


def iso(momento: datetime) -> str:
    return momento.isoformat(timespec="seconds")


def gerar_hash(segredo: str) -> str:
    sal = os.urandom(16)
    derivado = hashlib.pbkdf2_hmac("sha256", segredo.encode(), sal, ITERACOES)
    return f"pbkdf2_sha256${ITERACOES}${sal.hex()}${derivado.hex()}"


def conferir_hash(segredo: str, armazenado: str | None) -> bool:
    if not armazenado:
        return False
    try:
        _, iteracoes, sal_hex, esperado = armazenado.split("$")
        derivado = hashlib.pbkdf2_hmac(
            "sha256", segredo.encode(), bytes.fromhex(sal_hex), int(iteracoes)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derivado.hex(), esperado)


def novo_token(prefixo: str = "") -> str:
    return f"{prefixo}{secrets.token_urlsafe(24)}"


def abrir_sessao(operador_id: int) -> tuple[str, str]:
    token = novo_token()
    expira = iso(agora() + timedelta(seconds=config.duracao_sessao))
    with transacao() as conexao:
        conexao.execute(
            "INSERT INTO sessoes (token, operador_id, expira_em) VALUES (?, ?, ?)",
            (token, operador_id, expira),
        )
        conexao.execute("DELETE FROM sessoes WHERE expira_em < ?", (iso(agora()),))
    return token, expira


def encerrar_sessao(token: str) -> None:
    with transacao() as conexao:
        conexao.execute("DELETE FROM sessoes WHERE token = ?", (token,))


def resolver_token(token: str) -> dict[str, Any] | None:
    registro = buscar_um(
        """
        SELECT o.id, o.login, o.nome, o.papel, s.expira_em, s.token
          FROM sessoes s JOIN operadores o ON o.id = s.operador_id
         WHERE s.token = ? AND o.ativo = 1
        """,
        (token,),
    )
    if not registro or registro["expira_em"] < iso(agora()):
        return None
    return registro


def operador_atual(authorization: str = Header(default="")) -> dict[str, Any]:
    """Resolve o operador a partir do cabeçalho `Authorization: Bearer <token>`."""
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão ausente")
    registro = resolver_token(authorization[7:].strip())
    if not registro:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada")
    return registro


def operador_de_midia(
    authorization: str = Header(default=""),
    t: str = Query(default="", description="Token de sessão para uso em <img>/<a>"),
) -> dict[str, Any]:
    """Autentica recursos carregados por `<img>`/`<a>`, que não enviam cabeçalho."""
    bruto = authorization[7:].strip() if authorization.lower().startswith("bearer ") else t.strip()
    registro = resolver_token(bruto) if bruto else None
    if not registro:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada")
    return registro


def exigir_papel(*papeis: str):
    """Dependência que restringe a rota aos papéis informados."""

    def verificador(operador: dict[str, Any] = Depends(operador_atual)) -> dict[str, Any]:
        if operador["papel"] not in papeis:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"Ação restrita a: {', '.join(papeis)}",
            )
        return operador

    return verificador
