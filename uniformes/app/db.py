"""Acesso ao SQLite: conexão, migração do esquema e helpers de consulta."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import config

ESQUEMA = Path(__file__).resolve().parent / "schema.sql"


def conectar() -> sqlite3.Connection:
    config.preparar_diretorios()
    conexao = sqlite3.connect(config.banco, timeout=15, isolation_level=None)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def migrar() -> None:
    with conectar() as conexao:
        conexao.executescript(ESQUEMA.read_text(encoding="utf-8"))


@contextmanager
def transacao() -> Iterator[sqlite3.Connection]:
    """Abre uma conexão em transação imediata — serializa escritas concorrentes."""
    conexao = conectar()
    try:
        conexao.execute("BEGIN IMMEDIATE")
        yield conexao
        conexao.execute("COMMIT")
    except Exception:
        conexao.execute("ROLLBACK")
        raise
    finally:
        conexao.close()


def buscar_todos(sql: str, parametros: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    conexao = conectar()
    try:
        return [dict(linha) for linha in conexao.execute(sql, parametros)]
    finally:
        conexao.close()


def buscar_um(sql: str, parametros: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    linha = None
    conexao = conectar()
    try:
        cursor = conexao.execute(sql, parametros)
        linha = cursor.fetchone()
    finally:
        conexao.close()
    return dict(linha) if linha else None
