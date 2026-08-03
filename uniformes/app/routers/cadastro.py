"""Cadastros: setores, colaboradores, catálogo de peças e estoque."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from ..db import buscar_todos, buscar_um, transacao
from ..security import agora, exigir_papel, gerar_hash, iso, novo_token, operador_atual

roteador = APIRouter(prefix="/api", tags=["cadastros"])


# --------------------------------------------------------------------------- #
# Setores
# --------------------------------------------------------------------------- #
class NovoSetor(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    centro_custo: str | None = Field(default=None, max_length=40)


@roteador.get("/setores")
def listar_setores(_: dict[str, Any] = Depends(operador_atual)) -> list[dict[str, Any]]:
    return buscar_todos("SELECT * FROM setores ORDER BY nome")


@roteador.post("/setores", status_code=status.HTTP_201_CREATED)
def criar_setor(
    dados: NovoSetor, _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))
) -> dict[str, Any]:
    if buscar_um("SELECT id FROM setores WHERE nome = ?", (dados.nome.strip(),)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Setor já cadastrado")
    with transacao() as conexao:
        cursor = conexao.execute(
            "INSERT INTO setores (nome, centro_custo) VALUES (?,?)",
            (dados.nome.strip(), dados.centro_custo),
        )
        return {"id": cursor.lastrowid, **dados.model_dump()}


# --------------------------------------------------------------------------- #
# Colaboradores
# --------------------------------------------------------------------------- #
class NovoColaborador(BaseModel):
    matricula: str = Field(min_length=1, max_length=40)
    nome: str = Field(min_length=2, max_length=140)
    setor_id: int | None = None
    cargo: str | None = Field(default=None, max_length=80)
    pin: str | None = Field(default=None, min_length=4, max_length=12)


class AtualizarColaborador(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=140)
    setor_id: int | None = None
    cargo: str | None = Field(default=None, max_length=80)
    ativo: bool | None = None


class DefinirPin(BaseModel):
    pin: str = Field(min_length=4, max_length=12, pattern=r"^\d+$")


@roteador.get("/colaboradores")
def listar_colaboradores(
    busca: str = Query(default="", max_length=80),
    setor_id: int | None = None,
    apenas_ativos: bool = True,
    _: dict[str, Any] = Depends(operador_atual),
) -> list[dict[str, Any]]:
    condicoes = ["1=1"]
    parametros: list[Any] = []
    if apenas_ativos:
        condicoes.append("c.ativo = 1")
    if setor_id:
        condicoes.append("c.setor_id = ?")
        parametros.append(setor_id)
    if busca.strip():
        condicoes.append("(c.nome LIKE ? OR c.matricula LIKE ?)")
        alvo = f"%{busca.strip()}%"
        parametros.extend([alvo, alvo])

    return buscar_todos(
        f"""
        SELECT c.id, c.matricula, c.nome, c.cargo, c.ativo, c.qr_token,
               s.nome AS setor, c.setor_id,
               (c.pin_hash IS NOT NULL) AS tem_pin,
               COALESCE((SELECT SUM(quantidade) FROM posse p WHERE p.colaborador_id = c.id), 0) AS pecas_em_posse
          FROM colaboradores c LEFT JOIN setores s ON s.id = c.setor_id
         WHERE {' AND '.join(condicoes)}
         ORDER BY c.nome
         LIMIT 300
        """,
        tuple(parametros),
    )


@roteador.post("/colaboradores", status_code=status.HTTP_201_CREATED)
def criar_colaborador(
    dados: NovoColaborador, _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))
) -> dict[str, Any]:
    matricula = dados.matricula.strip()
    if buscar_um("SELECT id FROM colaboradores WHERE matricula = ?", (matricula,)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Matrícula já cadastrada")

    token = novo_token()
    with transacao() as conexao:
        cursor = conexao.execute(
            """
            INSERT INTO colaboradores (matricula, nome, setor_id, cargo, pin_hash, qr_token, criado_em)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                matricula,
                dados.nome.strip(),
                dados.setor_id,
                dados.cargo,
                gerar_hash(dados.pin) if dados.pin else None,
                token,
                iso(agora()),
            ),
        )
        return {"id": cursor.lastrowid, "matricula": matricula, "nome": dados.nome, "qr_token": token}


@roteador.patch("/colaboradores/{colaborador_id}")
def atualizar_colaborador(
    colaborador_id: int,
    dados: AtualizarColaborador,
    _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN")),
) -> dict[str, Any]:
    campos = {k: v for k, v in dados.model_dump(exclude_unset=True).items() if v is not None}
    if not campos:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nada a atualizar")
    if "ativo" in campos:
        campos["ativo"] = int(campos["ativo"])

    atribuicoes = ", ".join(f"{campo} = ?" for campo in campos)
    with transacao() as conexao:
        cursor = conexao.execute(
            f"UPDATE colaboradores SET {atribuicoes} WHERE id = ?",
            (*campos.values(), colaborador_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Colaborador não encontrado")
    return {"id": colaborador_id, **campos}


@roteador.put("/colaboradores/{colaborador_id}/pin")
def definir_pin(
    colaborador_id: int,
    dados: DefinirPin,
    _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN")),
) -> dict[str, str]:
    with transacao() as conexao:
        cursor = conexao.execute(
            "UPDATE colaboradores SET pin_hash = ? WHERE id = ?",
            (gerar_hash(dados.pin), colaborador_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Colaborador não encontrado")
    return {"mensagem": "PIN atualizado"}


@roteador.get("/colaboradores/{colaborador_id}/posse")
def posse_do_colaborador(
    colaborador_id: int, _: dict[str, Any] = Depends(operador_atual)
) -> dict[str, Any]:
    colaborador = buscar_um(
        """
        SELECT c.id, c.nome, c.matricula, c.cargo, s.nome AS setor
          FROM colaboradores c LEFT JOIN setores s ON s.id = c.setor_id
         WHERE c.id = ?
        """,
        (colaborador_id,),
    )
    if not colaborador:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Colaborador não encontrado")

    return {
        "colaborador": colaborador,
        "pecas": buscar_todos(
            """
            SELECT p.item_id, p.quantidade, p.entregue_em,
                   i.codigo, i.tipo, i.tamanho, i.cor, i.sla_dias, i.valor_unitario,
                   CAST(julianday('now') - julianday(p.entregue_em) AS INTEGER) AS dias_em_posse
              FROM posse p JOIN itens i ON i.id = p.item_id
             WHERE p.colaborador_id = ? AND p.quantidade > 0
             ORDER BY i.tipo, i.tamanho
            """,
            (colaborador_id,),
        ),
        "historico": buscar_todos(
            """
            SELECT m.id, m.tipo, m.criado_em, m.ia_status, m.confirmacao, m.destino,
                   (SELECT SUM(quantidade) FROM movimentacao_itens mi WHERE mi.movimentacao_id = m.id) AS total_pecas
              FROM movimentacoes m
             WHERE m.colaborador_id = ?
             ORDER BY m.id DESC LIMIT 50
            """,
            (colaborador_id,),
        ),
    }


# --------------------------------------------------------------------------- #
# Catálogo de peças e estoque
# --------------------------------------------------------------------------- #
class NovoItem(BaseModel):
    codigo: str = Field(min_length=1, max_length=40)
    tipo: str = Field(min_length=2, max_length=60)
    tamanho: str = Field(min_length=1, max_length=12)
    cor: str = Field(default="branco", max_length=30)
    valor_unitario: float = Field(default=0, ge=0)
    sla_dias: int = Field(default=30, ge=1, le=3650)
    rastreio_individual: bool = False
    estoque_inicial: int = Field(default=0, ge=0)
    minimo: int = Field(default=0, ge=0)


class MovimentoEstoque(BaseModel):
    item_id: int
    quantidade: int = Field(gt=0)
    origem: str = Field(default="COMPRA", pattern="^(COMPRA|LAVANDERIA)$")
    observacao: str | None = Field(default=None, max_length=280)


@roteador.get("/itens")
def listar_itens(_: dict[str, Any] = Depends(operador_atual)) -> list[dict[str, Any]]:
    return buscar_todos(
        """
        SELECT i.*, COALESCE(e.disponivel, 0) AS disponivel,
               COALESCE(e.em_uso, 0) AS em_uso,
               COALESCE(e.em_lavanderia, 0) AS em_lavanderia,
               COALESCE(e.minimo, 0) AS minimo,
               (COALESCE(e.disponivel, 0) <= COALESCE(e.minimo, 0)) AS abaixo_do_minimo
          FROM itens i LEFT JOIN estoque e ON e.item_id = i.id
         WHERE i.ativo = 1
         ORDER BY i.tipo, i.tamanho
        """
    )


@roteador.post("/itens", status_code=status.HTTP_201_CREATED)
def criar_item(
    dados: NovoItem, _: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))
) -> dict[str, Any]:
    codigo = dados.codigo.strip().upper()
    if buscar_um("SELECT id FROM itens WHERE codigo = ?", (codigo,)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Código de peça já existe")

    with transacao() as conexao:
        cursor = conexao.execute(
            """
            INSERT INTO itens (codigo, tipo, tamanho, cor, valor_unitario, sla_dias, rastreio_individual)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                codigo,
                dados.tipo.strip().lower(),
                dados.tamanho.strip().upper(),
                dados.cor.strip().lower(),
                dados.valor_unitario,
                dados.sla_dias,
                int(dados.rastreio_individual),
            ),
        )
        item_id = int(cursor.lastrowid)
        conexao.execute(
            "INSERT INTO estoque (item_id, disponivel, minimo) VALUES (?,?,?)",
            (item_id, dados.estoque_inicial, dados.minimo),
        )
    return {"id": item_id, "codigo": codigo, "disponivel": dados.estoque_inicial}


@roteador.post("/estoque/reposicao", status_code=status.HTTP_201_CREATED)
def repor_estoque(
    dados: MovimentoEstoque, operador: dict[str, Any] = Depends(exigir_papel("GESTOR", "ADMIN"))
) -> dict[str, Any]:
    """Entrada de peças: compra nova ou retorno da lavanderia."""
    from ..services import registrar_movimentacao

    movimentacao_id = registrar_movimentacao(
        tipo="REPOSICAO",
        colaborador=None,
        operador=operador,
        itens=[{"item_id": dados.item_id, "quantidade": dados.quantidade}],
        foto_nome=None,
        foto_sha256=None,
        conferencia=None,
        confirmacao="SEM_CONFIRMACAO",
        destino="LAVANDERIA" if dados.origem == "LAVANDERIA" else "ESTOQUE",
        observacao=dados.observacao or f"Reposição ({dados.origem.lower()})",
    )
    return {"movimentacao_id": movimentacao_id, "origem": dados.origem}
