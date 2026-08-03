"""QR Codes das fases 2 e 3: crachá do colaborador, kit e peça individual."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from .. import qrcodes
from ..db import buscar_todos, buscar_um, transacao
from ..security import agora, exigir_papel, iso, novo_token, operador_atual, operador_de_midia

roteador = APIRouter(prefix="/api/qr", tags=["QR Code"])


class NovoKit(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    descricao: str | None = Field(default=None, max_length=280)
    itens: list[dict[str, int]] = Field(min_length=1)


class GerarPecas(BaseModel):
    item_id: int
    quantidade: int = Field(gt=0, le=500)
    prefixo_patrimonio: str = Field(default="", max_length=20)


class LeituraQR(BaseModel):
    conteudo: str = Field(min_length=3, max_length=300)


@roteador.get("/colaborador/{colaborador_id}.svg")
def qr_colaborador(colaborador_id: int, _: dict[str, Any] = Depends(operador_de_midia)) -> Response:
    colaborador = buscar_um("SELECT qr_token FROM colaboradores WHERE id = ?", (colaborador_id,))
    if not colaborador:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Colaborador não encontrado")
    return Response(qrcodes.svg("colaborador", colaborador["qr_token"]), media_type="image/svg+xml")


@roteador.get("/kit/{kit_id}.svg")
def qr_kit(kit_id: int, _: dict[str, Any] = Depends(operador_de_midia)) -> Response:
    kit = buscar_um("SELECT token FROM kits WHERE id = ?", (kit_id,))
    if not kit:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kit não encontrado")
    return Response(qrcodes.svg("kit", kit["token"]), media_type="image/svg+xml")


@roteador.get("/peca/{peca_id}.svg")
def qr_peca(peca_id: int, _: dict[str, Any] = Depends(operador_de_midia)) -> Response:
    peca = buscar_um("SELECT token FROM pecas WHERE id = ?", (peca_id,))
    if not peca:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Peça não encontrada")
    return Response(qrcodes.svg("peca", peca["token"]), media_type="image/svg+xml")


@roteador.post("/resolver")
def resolver_leitura(leitura: LeituraQR, _: dict[str, Any] = Depends(operador_atual)) -> dict[str, Any]:
    """Traduz o texto lido pela câmera no objeto correspondente."""
    try:
        escopo, token = qrcodes.interpretar_conteudo(leitura.conteudo)
    except ValueError as erro:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(erro)) from erro

    if escopo == "colaborador":
        registro = buscar_um(
            """
            SELECT c.id, c.nome, c.matricula, c.cargo, c.ativo, c.qr_token, s.nome AS setor
              FROM colaboradores c LEFT JOIN setores s ON s.id = c.setor_id
             WHERE c.qr_token = ?
            """,
            (token,),
        )
    elif escopo == "kit":
        registro = buscar_um("SELECT id, nome, descricao FROM kits WHERE token = ?", (token,))
        if registro:
            registro["itens"] = buscar_todos(
                """
                SELECT ki.item_id, ki.quantidade, i.codigo, i.tipo, i.tamanho
                  FROM kit_itens ki JOIN itens i ON i.id = ki.item_id
                 WHERE ki.kit_id = ?
                """,
                (registro["id"],),
            )
    else:
        registro = buscar_um(
            """
            SELECT p.id, p.patrimonio, p.situacao, p.ciclos_lavagem, p.colaborador_id,
                   i.codigo, i.tipo, i.tamanho, c.nome AS colaborador
              FROM pecas p JOIN itens i ON i.id = p.item_id
              LEFT JOIN colaboradores c ON c.id = p.colaborador_id
             WHERE p.token = ?
            """,
            (token,),
        )

    if not registro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "QR Code não corresponde a nenhum registro")
    return {"escopo": escopo, "registro": registro}


@roteador.get("/kits")
def listar_kits(_: dict[str, Any] = Depends(operador_atual)) -> list[dict[str, Any]]:
    kits = buscar_todos("SELECT * FROM kits WHERE ativo = 1 ORDER BY nome")
    for kit in kits:
        kit["itens"] = buscar_todos(
            """
            SELECT ki.item_id, ki.quantidade, i.codigo, i.tipo, i.tamanho
              FROM kit_itens ki JOIN itens i ON i.id = ki.item_id
             WHERE ki.kit_id = ?
            """,
            (kit["id"],),
        )
    return kits


@roteador.post("/kits", status_code=status.HTTP_201_CREATED)
def criar_kit(dados: NovoKit, _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))) -> dict[str, Any]:
    """Fase 2: um QR por kit de roupas, para entregar o conjunto em uma leitura."""
    token = novo_token()
    with transacao() as conexao:
        cursor = conexao.execute(
            "INSERT INTO kits (token, nome, descricao, criado_em) VALUES (?,?,?,?)",
            (token, dados.nome.strip(), dados.descricao, iso(agora())),
        )
        kit_id = int(cursor.lastrowid)
        for item in dados.itens:
            if int(item.get("quantidade", 0)) <= 0:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Quantidade inválida no kit")
            conexao.execute(
                "INSERT INTO kit_itens (kit_id, item_id, quantidade) VALUES (?,?,?)",
                (kit_id, int(item["item_id"]), int(item["quantidade"])),
            )
    return {"id": kit_id, "token": token, "nome": dados.nome}


@roteador.post("/pecas", status_code=status.HTTP_201_CREATED)
def gerar_pecas(
    dados: GerarPecas, _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))
) -> dict[str, Any]:
    """Fase 3: etiquetas individuais para as peças de maior valor."""
    item = buscar_um("SELECT id, codigo FROM itens WHERE id = ?", (dados.item_id,))
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Peça não encontrada no catálogo")

    criadas: list[dict[str, Any]] = []
    with transacao() as conexao:
        proximo = conexao.execute(
            "SELECT COUNT(*) AS n FROM pecas WHERE item_id = ?", (dados.item_id,)
        ).fetchone()["n"]
        for indice in range(dados.quantidade):
            token = novo_token()
            prefixo = dados.prefixo_patrimonio or item["codigo"]
            patrimonio = f"{prefixo}-{proximo + indice + 1:04d}"
            cursor = conexao.execute(
                """
                INSERT INTO pecas (token, item_id, patrimonio, criado_em) VALUES (?,?,?,?)
                """,
                (token, dados.item_id, patrimonio, iso(agora())),
            )
            criadas.append({"id": cursor.lastrowid, "patrimonio": patrimonio, "token": token})
    return {"item": item["codigo"], "quantidade": len(criadas), "pecas": criadas}


@roteador.get("/pecas")
def listar_pecas(
    item_id: int | None = None,
    situacao: str | None = None,
    _: dict[str, Any] = Depends(operador_atual),
) -> list[dict[str, Any]]:
    condicoes = ["1=1"]
    parametros: list[Any] = []
    if item_id:
        condicoes.append("p.item_id = ?")
        parametros.append(item_id)
    if situacao:
        condicoes.append("p.situacao = ?")
        parametros.append(situacao.upper())
    return buscar_todos(
        f"""
        SELECT p.id, p.patrimonio, p.situacao, p.ciclos_lavagem, p.token,
               i.codigo, i.tipo, i.tamanho, c.nome AS colaborador
          FROM pecas p JOIN itens i ON i.id = p.item_id
          LEFT JOIN colaboradores c ON c.id = p.colaborador_id
         WHERE {' AND '.join(condicoes)}
         ORDER BY p.patrimonio LIMIT 500
        """,
        tuple(parametros),
    )
