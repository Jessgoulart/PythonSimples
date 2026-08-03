"""Indicadores, alertas de não devolução e auditoria da cadeia de registros."""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from ..db import buscar_todos, buscar_um, conectar
from ..ledger import verificar_cadeia
from ..security import exigir_papel, operador_atual
from ..services import calcular_alertas

roteador = APIRouter(prefix="/api", tags=["indicadores"])

AGRUPAMENTOS = {
    "setor": "COALESCE(s.nome, 'Sem setor')",
    "colaborador": "c.nome",
    "tipo": "i.tipo",
    "item": "i.codigo",
}


@roteador.get("/dashboard/resumo")
def resumo(_: dict[str, Any] = Depends(operador_atual)) -> dict[str, Any]:
    estoque = buscar_um(
        """
        SELECT COALESCE(SUM(disponivel), 0) AS disponivel,
               COALESCE(SUM(em_uso), 0) AS em_uso,
               COALESCE(SUM(em_lavanderia), 0) AS em_lavanderia
          FROM estoque
        """
    ) or {"disponivel": 0, "em_uso": 0, "em_lavanderia": 0}

    movimentos_30d = buscar_todos(
        """
        SELECT m.tipo, COUNT(*) AS movimentos,
               COALESCE(SUM(mi.quantidade), 0) AS pecas
          FROM movimentacoes m
          LEFT JOIN movimentacao_itens mi ON mi.movimentacao_id = m.id
         WHERE m.criado_em >= datetime('now', '-30 days')
         GROUP BY m.tipo
        """
    )

    qualidade_ia = buscar_todos(
        """
        SELECT COALESCE(ia_status, 'SEM_ANALISE') AS status, COUNT(*) AS total
          FROM movimentacoes
         WHERE criado_em >= datetime('now', '-30 days')
         GROUP BY COALESCE(ia_status, 'SEM_ANALISE')
        """
    )

    alertas = calcular_alertas()
    return {
        "estoque": estoque,
        "total_pecas": estoque["disponivel"] + estoque["em_uso"] + estoque["em_lavanderia"],
        "colaboradores_ativos": (buscar_um("SELECT COUNT(*) AS n FROM colaboradores WHERE ativo = 1") or {"n": 0})["n"],
        "movimentos_30d": {m["tipo"]: {"movimentos": m["movimentos"], "pecas": m["pecas"]} for m in movimentos_30d},
        "qualidade_ia_30d": {q["status"]: q["total"] for q in qualidade_ia},
        "alertas": {
            "total": len(alertas),
            "criticos": sum(1 for a in alertas if a["severidade"] == "critico"),
            "valor_exposto": round(sum(a["valor_exposto"] for a in alertas), 2),
        },
        "itens_abaixo_do_minimo": buscar_todos(
            """
            SELECT i.codigo, i.tipo, i.tamanho, e.disponivel, e.minimo
              FROM estoque e JOIN itens i ON i.id = e.item_id
             WHERE i.ativo = 1 AND e.disponivel <= e.minimo AND e.minimo > 0
             ORDER BY (e.minimo - e.disponivel) DESC
            """
        ),
    }


@roteador.get("/dashboard/consumo")
def consumo(
    _: dict[str, Any] = Depends(operador_atual),
    agrupar: str = Query(default="setor", pattern="^(setor|colaborador|tipo|item)$"),
    de: str | None = None,
    ate: str | None = None,
    limite: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Consumo de peças entregues por setor, colaborador, tipo ou SKU."""
    condicoes = ["m.tipo = 'ENTREGA'"]
    parametros: list[Any] = []
    if de:
        condicoes.append("m.criado_em >= ?")
        parametros.append(de)
    if ate:
        condicoes.append("m.criado_em <= ?")
        parametros.append(ate)

    coluna = AGRUPAMENTOS[agrupar]
    linhas = buscar_todos(
        f"""
        SELECT {coluna} AS rotulo,
               SUM(mi.quantidade) AS pecas,
               COUNT(DISTINCT m.id) AS entregas,
               ROUND(SUM(mi.quantidade * i.valor_unitario), 2) AS valor
          FROM movimentacoes m
          JOIN movimentacao_itens mi ON mi.movimentacao_id = m.id
          JOIN itens i ON i.id = mi.item_id
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
          LEFT JOIN setores s ON s.id = c.setor_id
         WHERE {' AND '.join(condicoes)}
         GROUP BY rotulo
         ORDER BY pecas DESC
         LIMIT ?
        """,
        (*parametros, limite),
    )

    serie = buscar_todos(
        f"""
        SELECT date(m.criado_em) AS dia, SUM(mi.quantidade) AS pecas
          FROM movimentacoes m
          JOIN movimentacao_itens mi ON mi.movimentacao_id = m.id
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
         WHERE {' AND '.join(condicoes)}
         GROUP BY dia ORDER BY dia
        """,
        tuple(parametros),
    )
    return {"agrupado_por": agrupar, "linhas": linhas, "serie_diaria": serie}


@roteador.get("/alertas")
def alertas(_: dict[str, Any] = Depends(operador_atual)) -> dict[str, Any]:
    """Peças não devolvidas além do SLA — o alerta pedido no projeto."""
    lista = calcular_alertas()
    return {
        "total": len(lista),
        "valor_exposto": round(sum(a["valor_exposto"] for a in lista), 2),
        "alertas": lista,
    }


@roteador.get("/auditoria/verificar")
def verificar_integridade(_: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))) -> dict[str, Any]:
    """Recalcula a cadeia de hashes e prova que nenhum registro foi adulterado."""
    conexao = conectar()
    try:
        return verificar_cadeia(conexao)
    finally:
        conexao.close()


@roteador.get("/auditoria/exportar.csv")
def exportar_csv(_: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))) -> StreamingResponse:
    """Exporta o livro-razão completo para auditoria externa."""
    registros = buscar_todos(
        """
        SELECT m.id, m.criado_em, m.tipo, c.matricula, c.nome AS colaborador,
               COALESCE(s.nome, '') AS setor, o.nome AS operador,
               i.codigo, i.tipo AS peca, i.tamanho, mi.quantidade,
               COALESCE(m.ia_status, '') AS ia_status,
               COALESCE(m.ia_confianca, '') AS ia_confianca,
               m.confirmacao, COALESCE(m.destino, '') AS destino,
               COALESCE(m.foto_sha256, '') AS foto_sha256, m.hash
          FROM movimentacoes m
          JOIN movimentacao_itens mi ON mi.movimentacao_id = m.id
          JOIN itens i ON i.id = mi.item_id
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
          LEFT JOIN setores s ON s.id = c.setor_id
          JOIN operadores o ON o.id = m.operador_id
         ORDER BY m.id
        """
    )

    buffer = io.StringIO()
    colunas = [
        "id", "criado_em", "tipo", "matricula", "colaborador", "setor", "operador",
        "codigo", "peca", "tamanho", "quantidade", "ia_status", "ia_confianca",
        "confirmacao", "destino", "foto_sha256", "hash",
    ]
    escritor = csv.DictWriter(buffer, fieldnames=colunas, extrasaction="ignore")
    escritor.writeheader()
    escritor.writerows(registros)
    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="auditoria-uniformes.csv"'},
    )
