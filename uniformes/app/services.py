"""Regras de negócio da movimentação de uniformes.

Concentra o fluxo do projeto: identificar colaborador -> declarar peças ->
foto obrigatória -> conferência por IA -> confirmação do recebimento ->
registro no ledger com baixa de estoque, tudo em uma única transação.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status

from .config import config
from .db import buscar_todos, buscar_um, transacao
from .ledger import calcular_hash, conteudo_canonico, ultimo_hash
from .security import agora, conferir_hash, iso
from .vision import DIVERGENTE, Conferencia, ItemEsperado, obter_provedor

EXTENSOES_IMAGEM = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
TAMANHO_MAXIMO_FOTO = 12 * 1024 * 1024  # 12 MB


# --------------------------------------------------------------------------- #
# Identificação e validação
# --------------------------------------------------------------------------- #
def resolver_colaborador(
    *,
    colaborador_id: int | None = None,
    matricula: str | None = None,
    qr_token: str | None = None,
) -> dict[str, Any]:
    """Aceita as três formas de identificação previstas: id, matrícula ou QR."""
    if colaborador_id is not None:
        criterio, valor = "id = ?", colaborador_id
    elif matricula:
        criterio, valor = "matricula = ?", matricula.strip()
    elif qr_token:
        criterio, valor = "qr_token = ?", qr_token.strip()
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Informe colaborador, matrícula ou QR Code")

    colaborador = buscar_um(
        f"""
        SELECT c.*, s.nome AS setor
          FROM colaboradores c LEFT JOIN setores s ON s.id = c.setor_id
         WHERE c.{criterio}
        """,
        (valor,),
    )
    if not colaborador:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Colaborador não encontrado")
    if not colaborador["ativo"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Colaborador inativo — movimentação bloqueada")
    return colaborador


def normalizar_itens(bruto: Any) -> list[dict[str, int]]:
    """Valida a lista `[{item_id, quantidade}]` e soma duplicatas do mesmo SKU."""
    if isinstance(bruto, str):
        try:
            bruto = json.loads(bruto)
        except json.JSONDecodeError as erro:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Lista de itens inválida: {erro}") from erro
    if not isinstance(bruto, list) or not bruto:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Informe ao menos uma peça")

    agrupados: dict[int, int] = {}
    for entrada in bruto:
        try:
            item_id = int(entrada["item_id"])
            quantidade = int(entrada["quantidade"])
        except (KeyError, TypeError, ValueError) as erro:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Cada peça precisa de item_id e quantidade inteiros"
            ) from erro
        if quantidade <= 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Quantidade deve ser maior que zero")
        agrupados[item_id] = agrupados.get(item_id, 0) + quantidade

    return [{"item_id": i, "quantidade": q} for i, q in sorted(agrupados.items())]


def carregar_itens(conexao: sqlite3.Connection, itens: list[dict[str, int]]) -> dict[int, dict[str, Any]]:
    marcadores = ",".join("?" * len(itens))
    encontrados = {
        linha["id"]: dict(linha)
        for linha in conexao.execute(
            f"""
            SELECT i.*, COALESCE(e.disponivel, 0) AS disponivel,
                   COALESCE(e.em_uso, 0) AS em_uso,
                   COALESCE(e.em_lavanderia, 0) AS em_lavanderia
              FROM itens i LEFT JOIN estoque e ON e.item_id = i.id
             WHERE i.id IN ({marcadores})
            """,
            tuple(item["item_id"] for item in itens),
        )
    }
    faltantes = [item["item_id"] for item in itens if item["item_id"] not in encontrados]
    if faltantes:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Peças inexistentes no catálogo: {faltantes}"
        )
    inativas = [i["codigo"] for i in encontrados.values() if not i["ativo"]]
    if inativas:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Peças desativadas: {', '.join(inativas)}")
    return encontrados


# --------------------------------------------------------------------------- #
# Foto e conferência por IA
# --------------------------------------------------------------------------- #
def guardar_foto(conteudo: bytes, tipo_mime: str | None) -> tuple[str, str]:
    """Salva a foto endereçada pelo próprio hash e devolve (nome, sha256)."""
    if not conteudo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Foto da bancada é obrigatória")
    if len(conteudo) > TAMANHO_MAXIMO_FOTO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Foto acima de 12 MB")

    extensao = EXTENSOES_IMAGEM.get((tipo_mime or "").lower())
    if not extensao:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Envie a foto em JPEG, PNG ou WebP"
        )

    digest = hashlib.sha256(conteudo).hexdigest()
    nome = f"{digest}{extensao}"
    config.preparar_diretorios()
    caminho = config.fotos / nome
    if not caminho.exists():  # mesma foto, mesmo arquivo — sem duplicar em disco
        caminho.write_bytes(conteudo)
    return nome, digest


def conferir_com_ia(
    foto: bytes, itens: list[dict[str, int]], catalogo: dict[int, dict[str, Any]]
) -> Conferencia:
    esperados = [
        ItemEsperado(
            tipo=catalogo[item["item_id"]]["tipo"],
            tamanho=catalogo[item["item_id"]]["tamanho"],
            quantidade=item["quantidade"],
        )
        for item in itens
    ]
    return obter_provedor().conferir(foto, esperados)


def avaliar_bloqueio(conferencia: Conferencia) -> None:
    """Interrompe a movimentação quando a divergência excede a tolerância configurada."""
    if not config.bloquear_divergencia or conferencia.status != DIVERGENTE:
        return
    if conferencia.total_detectado is None:
        return
    diferenca = abs(conferencia.total_detectado - conferencia.total_declarado)
    if diferenca > config.tolerancia_ia:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {
                "erro": "Conferência visual divergente",
                "declarado": conferencia.total_declarado,
                "detectado": conferencia.total_detectado,
                "divergencias": conferencia.divergencias,
                "orientacao": "Ajuste a bancada e refaça a foto, ou corrija a lista declarada.",
            },
        )


# --------------------------------------------------------------------------- #
# Confirmação de recebimento pelo colaborador
# --------------------------------------------------------------------------- #
def validar_confirmacao(
    colaborador: dict[str, Any],
    confirmacao: str,
    *,
    pin: str | None,
    qr_token: str | None,
    assinatura_nome: str | None,
) -> None:
    confirmacao = confirmacao.upper()
    if confirmacao == "PIN":
        if not colaborador["pin_hash"]:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Colaborador ainda não cadastrou PIN — use assinatura ou crachá"
            )
        if not pin or not conferir_hash(pin, colaborador["pin_hash"]):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "PIN incorreto")
    elif confirmacao == "CRACHA":
        if not qr_token or qr_token.strip() != colaborador["qr_token"]:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Crachá lido não corresponde ao colaborador selecionado"
            )
    elif confirmacao == "ASSINATURA":
        if not assinatura_nome:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Assinatura não capturada")
    elif confirmacao != "SEM_CONFIRMACAO":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Confirmação inválida: {confirmacao}")


def guardar_assinatura(conteudo: bytes) -> str:
    digest = hashlib.sha256(conteudo).hexdigest()
    nome = f"{digest}.png"
    config.preparar_diretorios()
    caminho = config.assinaturas / nome
    if not caminho.exists():
        caminho.write_bytes(conteudo)
    return nome


# --------------------------------------------------------------------------- #
# Registro da movimentação
# --------------------------------------------------------------------------- #
def _movimentacao_existente(chave: str | None) -> dict[str, Any] | None:
    if not chave:
        return None
    return buscar_um("SELECT id FROM movimentacoes WHERE chave_idempotencia = ?", (chave,))


def registrar_movimentacao(
    *,
    tipo: str,
    colaborador: dict[str, Any] | None,
    operador: dict[str, Any],
    itens: list[dict[str, int]],
    foto_nome: str | None,
    foto_sha256: str | None,
    conferencia: Conferencia | None,
    confirmacao: str,
    assinatura_nome: str | None = None,
    destino: str | None = None,
    observacao: str | None = None,
    chave_idempotencia: str | None = None,
) -> int:
    """Grava a movimentação, encadeia o hash e move o estoque — tudo atômico."""
    duplicada = _movimentacao_existente(chave_idempotencia)
    if duplicada:
        return duplicada["id"]

    criado_em = iso(agora())
    colaborador_id = colaborador["id"] if colaborador else None

    with transacao() as conexao:
        catalogo = carregar_itens(conexao, itens)
        _aplicar_estoque(conexao, tipo, colaborador_id, itens, catalogo, destino, criado_em)

        anterior = ultimo_hash(conexao)
        conteudo = conteudo_canonico(
            tipo=tipo,
            colaborador_id=colaborador_id,
            operador_id=operador["id"],
            itens=itens,
            foto_sha256=foto_sha256,
            ia_status=conferencia.status if conferencia else None,
            confirmacao=confirmacao,
            criado_em=criado_em,
        )
        digest = calcular_hash(conteudo, anterior)

        cursor = conexao.execute(
            """
            INSERT INTO movimentacoes (
                tipo, colaborador_id, operador_id, foto_nome, foto_sha256,
                ia_status, ia_confianca, ia_payload, ia_provedor,
                confirmacao, assinatura_nome, destino, observacao,
                chave_idempotencia, criado_em, hash_anterior, hash
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                tipo,
                colaborador_id,
                operador["id"],
                foto_nome,
                foto_sha256,
                conferencia.status if conferencia else None,
                conferencia.confianca if conferencia else None,
                json.dumps(conferencia.como_dicionario(), ensure_ascii=False) if conferencia else None,
                conferencia.provedor if conferencia else None,
                confirmacao,
                assinatura_nome,
                destino,
                observacao,
                chave_idempotencia,
                criado_em,
                anterior,
                digest,
            ),
        )
        movimentacao_id = int(cursor.lastrowid)
        conexao.executemany(
            "INSERT INTO movimentacao_itens (movimentacao_id, item_id, quantidade) VALUES (?,?,?)",
            [(movimentacao_id, item["item_id"], item["quantidade"]) for item in itens],
        )

    return movimentacao_id


def _aplicar_estoque(
    conexao: sqlite3.Connection,
    tipo: str,
    colaborador_id: int | None,
    itens: list[dict[str, int]],
    catalogo: dict[int, dict[str, Any]],
    destino: str | None,
    criado_em: str,
) -> None:
    for item in itens:
        item_id, quantidade = item["item_id"], item["quantidade"]
        dados = catalogo[item_id]
        conexao.execute("INSERT OR IGNORE INTO estoque (item_id) VALUES (?)", (item_id,))

        if tipo == "ENTREGA":
            if dados["disponivel"] < quantidade:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Estoque insuficiente de {dados['codigo']}: "
                    f"disponível {dados['disponivel']}, solicitado {quantidade}",
                )
            conexao.execute(
                "UPDATE estoque SET disponivel = disponivel - ?, em_uso = em_uso + ? WHERE item_id = ?",
                (quantidade, quantidade, item_id),
            )
            conexao.execute(
                """
                INSERT INTO posse (colaborador_id, item_id, quantidade, entregue_em)
                VALUES (?,?,?,?)
                ON CONFLICT(colaborador_id, item_id)
                DO UPDATE SET quantidade = quantidade + excluded.quantidade,
                              entregue_em = excluded.entregue_em
                """,
                (colaborador_id, item_id, quantidade, criado_em),
            )

        elif tipo == "DEVOLUCAO":
            posse = conexao.execute(
                "SELECT quantidade FROM posse WHERE colaborador_id = ? AND item_id = ?",
                (colaborador_id, item_id),
            ).fetchone()
            em_posse = posse["quantidade"] if posse else 0
            if em_posse < quantidade:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Colaborador possui apenas {em_posse} de {dados['codigo']}; "
                    f"devolução de {quantidade} recusada",
                )
            conexao.execute(
                "UPDATE posse SET quantidade = quantidade - ? WHERE colaborador_id = ? AND item_id = ?",
                (quantidade, colaborador_id, item_id),
            )
            conexao.execute(
                "DELETE FROM posse WHERE colaborador_id = ? AND item_id = ? AND quantidade <= 0",
                (colaborador_id, item_id),
            )
            if destino == "ESTOQUE":
                conexao.execute(
                    "UPDATE estoque SET em_uso = em_uso - ?, disponivel = disponivel + ? WHERE item_id = ?",
                    (quantidade, quantidade, item_id),
                )
            else:  # segue para a lavanderia e só volta com uma REPOSICAO
                conexao.execute(
                    "UPDATE estoque SET em_uso = em_uso - ?, em_lavanderia = em_lavanderia + ? WHERE item_id = ?",
                    (quantidade, quantidade, item_id),
                )

        elif tipo == "REPOSICAO":
            if destino == "LAVANDERIA":  # retorno da lavanderia para a prateleira
                if dados["em_lavanderia"] < quantidade:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        f"Lavanderia não tem {quantidade} unidades de {dados['codigo']} "
                        f"(registradas: {dados['em_lavanderia']})",
                    )
                conexao.execute(
                    "UPDATE estoque SET em_lavanderia = em_lavanderia - ?, disponivel = disponivel + ? WHERE item_id = ?",
                    (quantidade, quantidade, item_id),
                )
            else:  # compra nova
                conexao.execute(
                    "UPDATE estoque SET disponivel = disponivel + ? WHERE item_id = ?",
                    (quantidade, item_id),
                )

        elif tipo == "BAIXA":
            if dados["disponivel"] < quantidade:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Baixa de {quantidade} unidades excede o disponível de {dados['codigo']}",
                )
            conexao.execute(
                "UPDATE estoque SET disponivel = disponivel - ? WHERE item_id = ?",
                (quantidade, item_id),
            )


# --------------------------------------------------------------------------- #
# Consultas derivadas
# --------------------------------------------------------------------------- #
def detalhar_movimentacao(movimentacao_id: int) -> dict[str, Any]:
    movimentacao = buscar_um(
        """
        SELECT m.*, c.nome AS colaborador, c.matricula, o.nome AS operador
          FROM movimentacoes m
          LEFT JOIN colaboradores c ON c.id = m.colaborador_id
          JOIN operadores o ON o.id = m.operador_id
         WHERE m.id = ?
        """,
        (movimentacao_id,),
    )
    if not movimentacao:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movimentação não encontrada")

    movimentacao["itens"] = buscar_todos(
        """
        SELECT mi.item_id, mi.quantidade, i.codigo, i.tipo, i.tamanho, i.cor
          FROM movimentacao_itens mi JOIN itens i ON i.id = mi.item_id
         WHERE mi.movimentacao_id = ?
        """,
        (movimentacao_id,),
    )

    if movimentacao.get("ia_payload"):
        movimentacao["ia_payload"] = json.loads(movimentacao["ia_payload"])
    return movimentacao


def calcular_alertas() -> list[dict[str, Any]]:
    """Peças em posse além do SLA do item — base do alerta de não devolução."""
    pendentes = buscar_todos(
        """
        SELECT p.colaborador_id, p.item_id, p.quantidade, p.entregue_em,
               c.nome AS colaborador, c.matricula, s.nome AS setor,
               i.codigo, i.tipo, i.tamanho, i.sla_dias, i.valor_unitario
          FROM posse p
          JOIN colaboradores c ON c.id = p.colaborador_id
          JOIN itens i ON i.id = p.item_id
          LEFT JOIN setores s ON s.id = c.setor_id
         WHERE p.quantidade > 0
        """
    )

    agora_utc = agora()
    alertas: list[dict[str, Any]] = []
    for pendente in pendentes:
        if not pendente["entregue_em"]:
            continue
        try:
            entregue = datetime.fromisoformat(pendente["entregue_em"])
        except ValueError:
            continue
        if entregue.tzinfo is None:
            entregue = entregue.replace(tzinfo=timezone.utc)

        vencimento = entregue + timedelta(days=pendente["sla_dias"])
        dias_de_atraso = (agora_utc - vencimento).days
        if dias_de_atraso < 0:
            continue
        alertas.append(
            {
                **pendente,
                "vencimento": iso(vencimento),
                "dias_atraso": dias_de_atraso,
                "valor_exposto": round(pendente["quantidade"] * pendente["valor_unitario"], 2),
                "severidade": "critico" if dias_de_atraso >= pendente["sla_dias"] else "atencao",
            }
        )

    alertas.sort(key=lambda a: (-a["dias_atraso"], -a["valor_exposto"]))
    return alertas
