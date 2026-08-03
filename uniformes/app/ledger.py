"""Livro-razão encadeado por hash.

Cada movimentação guarda o SHA-256 do seu conteúdo canônico somado ao hash da
movimentação anterior. Alterar qualquer registro passado quebra a cadeia inteira,
o que dá evidência de integridade para auditoria hospitalar sem custo extra.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

GENESIS = "0" * 64


def calcular_hash(conteudo: dict[str, Any], hash_anterior: str) -> str:
    canonico = json.dumps(conteudo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{hash_anterior}|{canonico}".encode("utf-8")).hexdigest()


def ultimo_hash(conexao: sqlite3.Connection) -> str:
    linha = conexao.execute(
        "SELECT hash FROM movimentacoes ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return linha["hash"] if linha else GENESIS


def conteudo_canonico(
    *,
    tipo: str,
    colaborador_id: int | None,
    operador_id: int,
    itens: list[dict[str, Any]],
    foto_sha256: str | None,
    ia_status: str | None,
    confirmacao: str,
    criado_em: str,
) -> dict[str, Any]:
    """Campos que compõem a assinatura de integridade da movimentação."""
    return {
        "tipo": tipo,
        "colaborador_id": colaborador_id,
        "operador_id": operador_id,
        "itens": sorted(
            ({"item_id": i["item_id"], "quantidade": i["quantidade"]} for i in itens),
            key=lambda i: i["item_id"],
        ),
        "foto_sha256": foto_sha256,
        "ia_status": ia_status,
        "confirmacao": confirmacao,
        "criado_em": criado_em,
    }


def verificar_cadeia(conexao: sqlite3.Connection) -> dict[str, Any]:
    """Recalcula a cadeia inteira e aponta o primeiro registro divergente."""
    movimentacoes = conexao.execute(
        """
        SELECT id, tipo, colaborador_id, operador_id, foto_sha256, ia_status,
               confirmacao, criado_em, hash_anterior, hash
          FROM movimentacoes ORDER BY id
        """
    ).fetchall()

    anterior = GENESIS
    for movimentacao in movimentacoes:
        itens = [
            dict(linha)
            for linha in conexao.execute(
                "SELECT item_id, quantidade FROM movimentacao_itens WHERE movimentacao_id = ?",
                (movimentacao["id"],),
            )
        ]
        conteudo = conteudo_canonico(
            tipo=movimentacao["tipo"],
            colaborador_id=movimentacao["colaborador_id"],
            operador_id=movimentacao["operador_id"],
            itens=itens,
            foto_sha256=movimentacao["foto_sha256"],
            ia_status=movimentacao["ia_status"],
            confirmacao=movimentacao["confirmacao"],
            criado_em=movimentacao["criado_em"],
        )
        esperado = calcular_hash(conteudo, anterior)
        if movimentacao["hash_anterior"] != anterior or movimentacao["hash"] != esperado:
            return {
                "integra": False,
                "total_verificado": len(movimentacoes),
                "quebra_em": movimentacao["id"],
                "hash_esperado": esperado,
                "hash_registrado": movimentacao["hash"],
            }
        anterior = movimentacao["hash"]

    return {
        "integra": True,
        "total_verificado": len(movimentacoes),
        "quebra_em": None,
        "hash_final": anterior,
    }
