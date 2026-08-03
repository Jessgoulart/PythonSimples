"""Popula o banco com dados iniciais realistas para demonstração e testes.

Uso:
    python -m scripts.seed              # cria admin + catálogo + colaboradores
    python -m scripts.seed --com-movimentos   # gera também histórico de entregas
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import buscar_um, migrar, transacao  # noqa: E402
from app.ledger import calcular_hash, conteudo_canonico, ultimo_hash  # noqa: E402
from app.security import agora, gerar_hash, iso, novo_token  # noqa: E402

SETORES = [
    ("UTI Adulto", "CC-101"),
    ("Centro Cirúrgico", "CC-102"),
    ("Pronto Socorro", "CC-103"),
    ("Enfermaria 3º andar", "CC-104"),
    ("Laboratório", "CC-105"),
]

# codigo, tipo, tamanho, cor, valor, sla_dias, estoque, minimo
CATALOGO = [
    ("JAL-BR-P",  "jaleco",            "P",  "branco", 89.90, 45, 40, 10),
    ("JAL-BR-M",  "jaleco",            "M",  "branco", 89.90, 45, 60, 15),
    ("JAL-BR-G",  "jaleco",            "G",  "branco", 89.90, 45, 45, 12),
    ("JAL-BR-GG", "jaleco",            "GG", "branco", 94.90, 45, 25, 8),
    ("PIJ-VD-P",  "pijama cirúrgico",  "P",  "verde",  74.50, 30, 50, 15),
    ("PIJ-VD-M",  "pijama cirúrgico",  "M",  "verde",  74.50, 30, 80, 20),
    ("PIJ-VD-G",  "pijama cirúrgico",  "G",  "verde",  74.50, 30, 65, 18),
    ("PIJ-AZ-M",  "pijama cirúrgico",  "M",  "azul",   74.50, 30, 40, 12),
    ("CAL-BR-M",  "calça",             "M",  "branco", 62.00, 45, 55, 15),
    ("CAL-BR-G",  "calça",             "G",  "branco", 62.00, 45, 48, 12),
    ("BLU-BR-M",  "blusa",             "M",  "branco", 48.00, 45, 70, 20),
    ("AVE-CH-U",  "avental de chumbo", "U",  "cinza", 1890.00, 180, 6, 2),
]

COLABORADORES = [
    ("10021", "Ana Beatriz Moreira",   0, "Enfermeira"),
    ("10022", "Carlos Eduardo Lima",   0, "Técnico de enfermagem"),
    ("10023", "Daniela Rocha Prado",   1, "Instrumentadora cirúrgica"),
    ("10024", "Eduardo Nunes Vieira",  1, "Cirurgião"),
    ("10025", "Fernanda Alves Costa",  2, "Enfermeira"),
    ("10026", "Gabriel Souza Martins", 2, "Técnico de enfermagem"),
    ("10027", "Helena Ribeiro Dias",   3, "Enfermeira"),
    ("10028", "Igor Fontes Barbosa",   3, "Auxiliar de enfermagem"),
    ("10029", "Juliana Peixoto Sá",    4, "Biomédica"),
    ("10030", "Marcelo Tavares Reis",  4, "Técnico de laboratório"),
]


def semear(com_movimentos: bool = False) -> None:
    migrar()
    momento = iso(agora())

    with transacao() as conexao:
        if not buscar_um("SELECT id FROM operadores WHERE login = 'admin'"):
            conexao.execute(
                """
                INSERT INTO operadores (login, nome, senha_hash, papel, criado_em)
                VALUES (?,?,?,?,?)
                """,
                ("admin", "Administrador", gerar_hash("uniformes2026"), "ADMIN", momento),
            )
            conexao.execute(
                """
                INSERT INTO operadores (login, nome, senha_hash, papel, criado_em)
                VALUES (?,?,?,?,?)
                """,
                ("rouparia", "Operador da Rouparia", gerar_hash("rouparia2026"), "OPERADOR", momento),
            )

        setor_ids: list[int] = []
        for nome, centro in SETORES:
            existente = conexao.execute("SELECT id FROM setores WHERE nome = ?", (nome,)).fetchone()
            if existente:
                setor_ids.append(existente["id"])
                continue
            cursor = conexao.execute(
                "INSERT INTO setores (nome, centro_custo) VALUES (?,?)", (nome, centro)
            )
            setor_ids.append(int(cursor.lastrowid))

        item_ids: dict[str, int] = {}
        for codigo, tipo, tamanho, cor, valor, sla, estoque, minimo in CATALOGO:
            existente = conexao.execute("SELECT id FROM itens WHERE codigo = ?", (codigo,)).fetchone()
            if existente:
                item_ids[codigo] = existente["id"]
                continue
            cursor = conexao.execute(
                """
                INSERT INTO itens (codigo, tipo, tamanho, cor, valor_unitario, sla_dias, rastreio_individual)
                VALUES (?,?,?,?,?,?,?)
                """,
                (codigo, tipo, tamanho, cor, valor, sla, int(valor > 500)),
            )
            item_id = int(cursor.lastrowid)
            item_ids[codigo] = item_id
            conexao.execute(
                "INSERT INTO estoque (item_id, disponivel, minimo) VALUES (?,?,?)",
                (item_id, estoque, minimo),
            )

        for matricula, nome, indice_setor, cargo in COLABORADORES:
            if conexao.execute(
                "SELECT id FROM colaboradores WHERE matricula = ?", (matricula,)
            ).fetchone():
                continue
            conexao.execute(
                """
                INSERT INTO colaboradores (matricula, nome, setor_id, cargo, pin_hash, qr_token, criado_em)
                VALUES (?,?,?,?,?,?,?)
                """,
                (
                    matricula,
                    nome,
                    setor_ids[indice_setor],
                    cargo,
                    gerar_hash(matricula[-4:]),  # PIN inicial = 4 últimos dígitos da matrícula
                    novo_token(),
                    momento,
                ),
            )

    print("✓ Operadores, setores, catálogo e colaboradores criados.")
    if com_movimentos:
        _gerar_historico()
        print("✓ Histórico de movimentações gerado.")


def _gerar_historico(dias: int = 75, entregas: int = 45) -> None:
    """Gera entregas passadas — inclusive vencidas, para acender os alertas."""
    aleatorio = random.Random(2026)

    with transacao() as conexao:
        colaboradores = [dict(l) for l in conexao.execute("SELECT id FROM colaboradores")]
        itens = [
            dict(l)
            for l in conexao.execute(
                "SELECT i.id, i.sla_dias, e.disponivel FROM itens i JOIN estoque e ON e.item_id = i.id"
            )
        ]
        operador = conexao.execute("SELECT id FROM operadores WHERE login = 'rouparia'").fetchone()
        if not colaboradores or not itens or not operador:
            return
        operador_id = operador["id"]

        for _ in range(entregas):
            colaborador = aleatorio.choice(colaboradores)
            escolhidos = aleatorio.sample(itens, k=aleatorio.randint(1, 3))
            lista = [
                {"item_id": item["id"], "quantidade": aleatorio.randint(1, 2)} for item in escolhidos
            ]
            if any(
                conexao.execute(
                    "SELECT disponivel FROM estoque WHERE item_id = ?", (i["item_id"],)
                ).fetchone()["disponivel"] < i["quantidade"]
                for i in lista
            ):
                continue

            quando = iso(agora() - timedelta(days=aleatorio.randint(1, dias), hours=aleatorio.randint(0, 23)))
            status_ia = aleatorio.choices(
                ["CONFERE", "DIVERGENTE", "INCONCLUSIVO"], weights=[86, 8, 6]
            )[0]

            anterior = ultimo_hash(conexao)
            conteudo = conteudo_canonico(
                tipo="ENTREGA",
                colaborador_id=colaborador["id"],
                operador_id=operador_id,
                itens=lista,
                foto_sha256=None,
                ia_status=status_ia,
                confirmacao="PIN",
                criado_em=quando,
            )
            digest = calcular_hash(conteudo, anterior)
            cursor = conexao.execute(
                """
                INSERT INTO movimentacoes (
                    tipo, colaborador_id, operador_id, ia_status, ia_confianca,
                    ia_provedor, confirmacao, observacao, criado_em, hash_anterior, hash
                ) VALUES ('ENTREGA',?,?,?,?,?,'PIN',?,?,?,?)
                """,
                (
                    colaborador["id"],
                    operador_id,
                    status_ia,
                    round(aleatorio.uniform(0.72, 0.99), 2),
                    "semente",
                    "Registro histórico de demonstração",
                    quando,
                    anterior,
                    digest,
                ),
            )
            movimentacao_id = int(cursor.lastrowid)

            for entrada in lista:
                conexao.execute(
                    "INSERT INTO movimentacao_itens (movimentacao_id, item_id, quantidade) VALUES (?,?,?)",
                    (movimentacao_id, entrada["item_id"], entrada["quantidade"]),
                )
                conexao.execute(
                    "UPDATE estoque SET disponivel = disponivel - ?, em_uso = em_uso + ? WHERE item_id = ?",
                    (entrada["quantidade"], entrada["quantidade"], entrada["item_id"]),
                )
                conexao.execute(
                    """
                    INSERT INTO posse (colaborador_id, item_id, quantidade, entregue_em)
                    VALUES (?,?,?,?)
                    ON CONFLICT(colaborador_id, item_id)
                    DO UPDATE SET quantidade = quantidade + excluded.quantidade,
                                  entregue_em = MIN(posse.entregue_em, excluded.entregue_em)
                    """,
                    (colaborador["id"], entrada["item_id"], entrada["quantidade"], quando),
                )


if __name__ == "__main__":
    analisador = argparse.ArgumentParser(description="Popula o banco do sistema de uniformes")
    analisador.add_argument(
        "--com-movimentos", action="store_true", help="gera histórico de entregas para o dashboard"
    )
    argumentos = analisador.parse_args()
    semear(com_movimentos=argumentos.com_movimentos)
    print("\nAcesso inicial:  admin / uniformes2026   |   rouparia / rouparia2026")
