"""Autenticação dos operadores da rouparia."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..db import buscar_um, transacao
from ..security import (
    abrir_sessao,
    conferir_hash,
    encerrar_sessao,
    exigir_papel,
    gerar_hash,
    iso,
    agora,
    operador_atual,
)

roteador = APIRouter(prefix="/api/auth", tags=["autenticação"])


class Credenciais(BaseModel):
    login: str = Field(min_length=3, max_length=60)
    senha: str = Field(min_length=4, max_length=128)


class NovoOperador(BaseModel):
    login: str = Field(min_length=3, max_length=60)
    nome: str = Field(min_length=2, max_length=120)
    senha: str = Field(min_length=8, max_length=128)
    papel: str = Field(default="OPERADOR", pattern="^(OPERADOR|GESTOR|ADMIN)$")


@roteador.post("/login")
def entrar(credenciais: Credenciais) -> dict[str, Any]:
    operador = buscar_um(
        "SELECT * FROM operadores WHERE login = ? AND ativo = 1", (credenciais.login.strip(),)
    )
    if not operador or not conferir_hash(credenciais.senha, operador["senha_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login ou senha inválidos")

    token, expira = abrir_sessao(operador["id"])
    return {
        "token": token,
        "expira_em": expira,
        "operador": {
            "id": operador["id"],
            "nome": operador["nome"],
            "login": operador["login"],
            "papel": operador["papel"],
        },
    }


@roteador.post("/logout")
def sair(operador: dict[str, Any] = Depends(operador_atual)) -> dict[str, str]:
    encerrar_sessao(operador["token"])
    return {"mensagem": "Sessão encerrada"}


@roteador.get("/eu")
def perfil(operador: dict[str, Any] = Depends(operador_atual)) -> dict[str, Any]:
    return {
        "id": operador["id"],
        "nome": operador["nome"],
        "login": operador["login"],
        "papel": operador["papel"],
        "expira_em": operador["expira_em"],
    }


@roteador.post("/operadores", status_code=status.HTTP_201_CREATED)
def criar_operador(
    dados: NovoOperador, _: dict[str, Any] = Depends(exigir_papel("ADMIN"))
) -> dict[str, Any]:
    if buscar_um("SELECT id FROM operadores WHERE login = ?", (dados.login.strip(),)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Login já existe")
    with transacao() as conexao:
        cursor = conexao.execute(
            """
            INSERT INTO operadores (login, nome, senha_hash, papel, criado_em)
            VALUES (?,?,?,?,?)
            """,
            (dados.login.strip(), dados.nome.strip(), gerar_hash(dados.senha), dados.papel, iso(agora())),
        )
        return {"id": cursor.lastrowid, "login": dados.login, "papel": dados.papel}
