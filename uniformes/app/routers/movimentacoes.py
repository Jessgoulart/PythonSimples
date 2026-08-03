"""Entrega e devolução de uniformes — o fluxo operacional da rouparia."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from ..config import config
from ..db import buscar_todos, buscar_um, conectar
from ..security import operador_atual, operador_de_midia
from ..services import (
    avaliar_bloqueio,
    carregar_itens,
    conferir_com_ia,
    detalhar_movimentacao,
    guardar_assinatura,
    guardar_foto,
    normalizar_itens,
    registrar_movimentacao,
    resolver_colaborador,
    validar_confirmacao,
)
from ..vision import descrever_provedor

roteador = APIRouter(prefix="/api", tags=["movimentações"])


async def _ler_foto(foto: UploadFile) -> tuple[bytes, str, str]:
    conteudo = await foto.read()
    nome, digest = guardar_foto(conteudo, foto.content_type)
    return conteudo, nome, digest


def _catalogo(itens: list[dict[str, int]]) -> dict[int, dict[str, Any]]:
    conexao = conectar()
    try:
        return carregar_itens(conexao, itens)
    finally:
        conexao.close()


async def _processar(
    *,
    tipo: str,
    operador: dict[str, Any],
    colaborador_id: int | None,
    matricula: str | None,
    qr_colaborador: str | None,
    itens_json: str,
    confirmacao: str,
    pin: str | None,
    qr_confirmacao: str | None,
    observacao: str | None,
    chave_idempotencia: str | None,
    destino: str | None,
    foto: UploadFile,
    assinatura: UploadFile | None,
) -> dict[str, Any]:
    colaborador = resolver_colaborador(
        colaborador_id=colaborador_id, matricula=matricula, qr_token=qr_colaborador
    )
    itens = normalizar_itens(itens_json)
    catalogo = _catalogo(itens)

    conteudo_foto, foto_nome, foto_sha256 = await _ler_foto(foto)

    assinatura_nome = None
    if assinatura is not None:
        dados_assinatura = await assinatura.read()
        if dados_assinatura:
            assinatura_nome = guardar_assinatura(dados_assinatura)

    validar_confirmacao(
        colaborador,
        confirmacao,
        pin=pin,
        qr_token=qr_confirmacao,
        assinatura_nome=assinatura_nome,
    )

    conferencia = conferir_com_ia(conteudo_foto, itens, catalogo)
    avaliar_bloqueio(conferencia)

    movimentacao_id = registrar_movimentacao(
        tipo=tipo,
        colaborador=colaborador,
        operador=operador,
        itens=itens,
        foto_nome=foto_nome,
        foto_sha256=foto_sha256,
        conferencia=conferencia,
        confirmacao=confirmacao.upper(),
        assinatura_nome=assinatura_nome,
        destino=destino,
        observacao=observacao,
        chave_idempotencia=chave_idempotencia,
    )

    return {
        "movimentacao": detalhar_movimentacao(movimentacao_id),
        "conferencia": conferencia.como_dicionario(),
    }


@roteador.post("/movimentacoes/entrega", status_code=status.HTTP_201_CREATED)
async def registrar_entrega(
    operador: dict[str, Any] = Depends(operador_atual),
    colaborador_id: int | None = Form(default=None),
    matricula: str | None = Form(default=None),
    qr_colaborador: str | None = Form(default=None),
    itens: str = Form(..., description='JSON: [{"item_id": 1, "quantidade": 2}]'),
    confirmacao: str = Form(default="PIN"),
    pin: str | None = Form(default=None),
    qr_confirmacao: str | None = Form(default=None),
    observacao: str | None = Form(default=None),
    chave_idempotencia: str | None = Form(default=None),
    foto: UploadFile = File(..., description="Foto da bancada padronizada"),
    assinatura: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    return await _processar(
        tipo="ENTREGA",
        operador=operador,
        colaborador_id=colaborador_id,
        matricula=matricula,
        qr_colaborador=qr_colaborador,
        itens_json=itens,
        confirmacao=confirmacao,
        pin=pin,
        qr_confirmacao=qr_confirmacao,
        observacao=observacao,
        chave_idempotencia=chave_idempotencia,
        destino=None,
        foto=foto,
        assinatura=assinatura,
    )


@roteador.post("/movimentacoes/devolucao", status_code=status.HTTP_201_CREATED)
async def registrar_devolucao(
    operador: dict[str, Any] = Depends(operador_atual),
    colaborador_id: int | None = Form(default=None),
    matricula: str | None = Form(default=None),
    qr_colaborador: str | None = Form(default=None),
    itens: str = Form(...),
    confirmacao: str = Form(default="SEM_CONFIRMACAO"),
    pin: str | None = Form(default=None),
    qr_confirmacao: str | None = Form(default=None),
    destino: str = Form(default="LAVANDERIA"),
    observacao: str | None = Form(default=None),
    chave_idempotencia: str | None = Form(default=None),
    foto: UploadFile = File(...),
    assinatura: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    if destino.upper() not in {"LAVANDERIA", "ESTOQUE"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Destino deve ser LAVANDERIA ou ESTOQUE")
    return await _processar(
        tipo="DEVOLUCAO",
        operador=operador,
        colaborador_id=colaborador_id,
        matricula=matricula,
        qr_colaborador=qr_colaborador,
        itens_json=itens,
        confirmacao=confirmacao,
        pin=pin,
        qr_confirmacao=qr_confirmacao,
        observacao=observacao,
        chave_idempotencia=chave_idempotencia,
        destino=destino.upper(),
        foto=foto,
        assinatura=assinatura,
    )


@roteador.post("/visao/conferir")
async def pre_conferir(
    _: dict[str, Any] = Depends(operador_atual),
    itens: str = Form(...),
    foto: UploadFile = File(...),
) -> dict[str, Any]:
    """Confere a foto antes de gravar — deixa o operador corrigir a bancada."""
    lista = normalizar_itens(itens)
    catalogo = _catalogo(lista)
    conteudo = await foto.read()
    if not conteudo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Foto vazia")
    return conferir_com_ia(conteudo, lista, catalogo).como_dicionario()


@roteador.get("/visao/provedor")
def provedor_de_visao(_: dict[str, Any] = Depends(operador_atual)) -> dict[str, str]:
    return descrever_provedor()


@roteador.get("/movimentacoes")
def listar_movimentacoes(
    _: dict[str, Any] = Depends(operador_atual),
    tipo: str | None = Query(default=None, pattern="^(ENTREGA|DEVOLUCAO|BAIXA|REPOSICAO)$"),
    colaborador_id: int | None = None,
    setor_id: int | None = None,
    ia_status: str | None = Query(default=None, pattern="^(CONFERE|DIVERGENTE|INCONCLUSIVO)$"),
    de: str | None = None,
    ate: str | None = None,
    limite: int = Query(default=50, ge=1, le=500),
    deslocamento: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    condicoes = ["1=1"]
    parametros: list[Any] = []
    for campo, valor in (
        ("m.tipo = ?", tipo),
        ("m.colaborador_id = ?", colaborador_id),
        ("c.setor_id = ?", setor_id),
        ("m.ia_status = ?", ia_status),
        ("m.criado_em >= ?", de),
        ("m.criado_em <= ?", ate),
    ):
        if valor is not None:
            condicoes.append(campo)
            parametros.append(valor)
    filtro = " AND ".join(condicoes)

    total = buscar_um(
        f"""
        SELECT COUNT(*) AS total FROM movimentacoes m
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
         WHERE {filtro}
        """,
        tuple(parametros),
    )
    registros = buscar_todos(
        f"""
        SELECT m.id, m.tipo, m.criado_em, m.ia_status, m.ia_confianca, m.confirmacao,
               m.destino, m.foto_nome, m.observacao,
               c.nome AS colaborador, c.matricula, s.nome AS setor, o.nome AS operador,
               (SELECT SUM(quantidade) FROM movimentacao_itens mi WHERE mi.movimentacao_id = m.id) AS total_pecas
          FROM movimentacoes m
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
          LEFT JOIN setores s ON s.id = c.setor_id
          JOIN operadores o ON o.id = m.operador_id
         WHERE {filtro}
         ORDER BY m.id DESC
         LIMIT ? OFFSET ?
        """,
        (*parametros, limite, deslocamento),
    )
    return {"total": total["total"] if total else 0, "registros": registros}


@roteador.get("/movimentacoes/{movimentacao_id}")
def obter_movimentacao(
    movimentacao_id: int, _: dict[str, Any] = Depends(operador_atual)
) -> dict[str, Any]:
    return detalhar_movimentacao(movimentacao_id)


@roteador.get("/fotos/{nome}")
def obter_foto(nome: str, _: dict[str, Any] = Depends(operador_de_midia)) -> FileResponse:
    """Serve a evidência fotográfica registrada na movimentação."""
    caminho = (config.fotos / nome).resolve()
    if caminho.parent != config.fotos.resolve() or not caminho.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto não encontrada")
    return FileResponse(caminho)


@roteador.get("/assinaturas/{nome}")
def obter_assinatura(nome: str, _: dict[str, Any] = Depends(operador_de_midia)) -> FileResponse:
    caminho = (config.assinaturas / nome).resolve()
    if caminho.parent != config.assinaturas.resolve() or not caminho.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assinatura não encontrada")
    return FileResponse(caminho, media_type="image/png")
