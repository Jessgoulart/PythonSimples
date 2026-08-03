"""Testes do fluxo operacional: entrega, devolução, estoque, IA e auditoria."""
from __future__ import annotations

import json

import pytest


def item_por_codigo(cliente, cabecalhos, codigo: str) -> dict:
    itens = cliente.get("/api/itens", headers=cabecalhos).json()
    return next(i for i in itens if i["codigo"] == codigo)


def colaborador_por_matricula(cliente, cabecalhos, matricula: str) -> dict:
    lista = cliente.get(f"/api/colaboradores?busca={matricula}", headers=cabecalhos).json()
    return lista[0]


# --------------------------------------------------------------------- Saúde
def test_saude_responde(cliente):
    corpo = cliente.get("/api/saude").json()
    assert corpo["status"] == "ok"
    assert corpo["visao"]["provedor"] == "offline"


def test_rota_protegida_exige_sessao(cliente):
    assert cliente.get("/api/itens").status_code == 401


def test_login_invalido(cliente):
    resposta = cliente.post("/api/auth/login", json={"login": "admin", "senha": "errada"})
    assert resposta.status_code == 401


def test_operador_nao_cria_colaborador(cliente, cabecalhos_operador):
    resposta = cliente.post(
        "/api/colaboradores",
        headers=cabecalhos_operador,
        json={"matricula": "99999", "nome": "Teste Papel"},
    )
    assert resposta.status_code == 403


# ------------------------------------------------------------------ Entrega
def test_entrega_completa_move_estoque_e_posse(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-M")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10021")
    disponivel_antes = item["disponivel"]

    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 2}]),
            "confirmacao": "PIN",
            "pin": "0021",
            "chave_idempotencia": "teste-entrega-basica",
        },
        files={"foto": ("bancada.jpg", foto_bancada(2), "image/jpeg")},
    )
    assert resposta.status_code == 201, resposta.text

    corpo = resposta.json()
    assert corpo["conferencia"]["status"] == "CONFERE"
    assert corpo["conferencia"]["total_detectado"] == 2
    assert corpo["movimentacao"]["foto_sha256"]

    depois = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-M")
    assert depois["disponivel"] == disponivel_antes - 2
    assert depois["em_uso"] == item["em_uso"] + 2

    posse = cliente.get(f"/api/colaboradores/{colaborador['id']}/posse", headers=cabecalhos_admin).json()
    assert any(p["item_id"] == item["id"] and p["quantidade"] >= 2 for p in posse["pecas"])


def test_entrega_e_idempotente(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-G")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10022")
    dados = {
        "colaborador_id": colaborador["id"],
        "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
        "confirmacao": "PIN",
        "pin": "0022",
        "chave_idempotencia": "chave-repetida-001",
    }

    primeira = cliente.post(
        "/api/movimentacoes/entrega", headers=cabecalhos_admin, data=dados,
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )
    segunda = cliente.post(
        "/api/movimentacoes/entrega", headers=cabecalhos_admin, data=dados,
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )

    assert primeira.json()["movimentacao"]["id"] == segunda.json()["movimentacao"]["id"]
    # O estoque só pode ter sido debitado uma vez.
    depois = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-G")
    assert depois["disponivel"] == item["disponivel"] - 1


def test_pin_incorreto_bloqueia_entrega(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "CAL-BR-M")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10023")

    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "PIN",
            "pin": "9999",
        },
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )
    assert resposta.status_code == 401
    assert item_por_codigo(cliente, cabecalhos_admin, "CAL-BR-M")["disponivel"] == item["disponivel"]


def test_confirmacao_por_cracha(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "BLU-BR-M")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10024")

    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "CRACHA",
            "qr_confirmacao": colaborador["qr_token"],
        },
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )
    assert resposta.status_code == 201

    errado = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "CRACHA",
            "qr_confirmacao": "token-de-outra-pessoa",
        },
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )
    assert errado.status_code == 401


def test_estoque_insuficiente_recusa(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "AVE-CH-U")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10025")

    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 999}]),
            "confirmacao": "PIN",
            "pin": "0025",
        },
        files={"foto": ("b.jpg", foto_bancada(3), "image/jpeg")},
    )
    assert resposta.status_code == 409
    assert "Estoque insuficiente" in resposta.json()["detail"]


def test_foto_e_obrigatoria(cliente, cabecalhos_admin):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10021")
    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "PIN",
            "pin": "0021",
        },
    )
    assert resposta.status_code == 422  # campo obrigatório ausente


def test_arquivo_nao_imagem_recusado(cliente, cabecalhos_admin):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10021")
    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "PIN",
            "pin": "0021",
        },
        files={"foto": ("planilha.pdf", b"%PDF-1.4 nao sou imagem", "application/pdf")},
    )
    assert resposta.status_code == 415


# ---------------------------------------------------------------- Devolução
def test_devolucao_para_lavanderia(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-G")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10026")

    cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 2}]),
            "confirmacao": "PIN", "pin": "0026",
        },
        files={"foto": ("b.jpg", foto_bancada(2), "image/jpeg")},
    )
    antes = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-G")

    resposta = cliente.post(
        "/api/movimentacoes/devolucao",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 2}]),
            "destino": "LAVANDERIA",
            "confirmacao": "SEM_CONFIRMACAO",
        },
        files={"foto": ("b.jpg", foto_bancada(2), "image/jpeg")},
    )
    assert resposta.status_code == 201

    depois = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-G")
    assert depois["em_uso"] == antes["em_uso"] - 2
    assert depois["em_lavanderia"] == antes["em_lavanderia"] + 2
    assert depois["disponivel"] == antes["disponivel"]  # só volta com a reposição


def test_retorno_da_lavanderia_repoe_prateleira(cliente, cabecalhos_admin):
    item = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-G")
    assert item["em_lavanderia"] >= 2

    resposta = cliente.post(
        "/api/estoque/reposicao",
        headers=cabecalhos_admin,
        json={"item_id": item["id"], "quantidade": 2, "origem": "LAVANDERIA"},
    )
    assert resposta.status_code == 201

    depois = item_por_codigo(cliente, cabecalhos_admin, "PIJ-VD-G")
    assert depois["disponivel"] == item["disponivel"] + 2
    assert depois["em_lavanderia"] == item["em_lavanderia"] - 2


def test_devolucao_acima_da_posse_recusada(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-P")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10027")

    resposta = cliente.post(
        "/api/movimentacoes/devolucao",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 5}]),
            "confirmacao": "SEM_CONFIRMACAO",
        },
        files={"foto": ("b.jpg", foto_bancada(5), "image/jpeg")},
    )
    assert resposta.status_code == 409


# ------------------------------------------------------- Conferência visual
def test_ia_detecta_divergencia_de_contagem(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    resposta = cliente.post(
        "/api/visao/conferir",
        headers=cabecalhos_admin,
        data={"itens": json.dumps([{"item_id": item["id"], "quantidade": 6}])},
        files={"foto": ("b.jpg", foto_bancada(2), "image/jpeg")},
    )
    laudo = resposta.json()
    assert laudo["status"] == "DIVERGENTE"
    assert laudo["total_detectado"] == 2
    assert laudo["total_declarado"] == 6
    assert laudo["divergencias"]


def test_ia_rejeita_foto_sem_nitidez(cliente, cabecalhos_admin):
    import io

    from PIL import Image

    liso = Image.new("RGB", (800, 600), (120, 120, 120))
    buffer = io.BytesIO()
    liso.save(buffer, "JPEG")

    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    resposta = cliente.post(
        "/api/visao/conferir",
        headers=cabecalhos_admin,
        data={"itens": json.dumps([{"item_id": item["id"], "quantidade": 1}])},
        files={"foto": ("liso.jpg", buffer.getvalue(), "image/jpeg")},
    )
    assert resposta.json()["status"] == "INCONCLUSIVO"


@pytest.mark.parametrize("quantidade", [1, 3, 5, 8])
def test_contagem_offline_acompanha_a_bancada(cliente, cabecalhos_admin, foto_bancada, quantidade):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    resposta = cliente.post(
        "/api/visao/conferir",
        headers=cabecalhos_admin,
        data={"itens": json.dumps([{"item_id": item["id"], "quantidade": quantidade}])},
        files={"foto": ("b.jpg", foto_bancada(quantidade), "image/jpeg")},
    )
    corpo = resposta.json()
    assert corpo["total_detectado"] == quantidade
    assert corpo["status"] == "CONFERE"


# --------------------------------------------------------- Ledger/auditoria
def test_cadeia_de_hash_integra(cliente, cabecalhos_admin):
    resultado = cliente.get("/api/auditoria/verificar", headers=cabecalhos_admin).json()
    assert resultado["integra"] is True
    assert resultado["total_verificado"] > 0


def test_adulteracao_quebra_a_cadeia(cliente, cabecalhos_admin):
    """Altera um registro direto no banco e confirma que a auditoria acusa."""
    from app.db import transacao

    alvo = cliente.get("/api/movimentacoes?limite=1", headers=cabecalhos_admin).json()["registros"][0]
    with transacao() as conexao:
        original = conexao.execute(
            "SELECT confirmacao FROM movimentacoes WHERE id = ?", (alvo["id"],)
        ).fetchone()["confirmacao"]
        adulterado = "ASSINATURA" if original != "ASSINATURA" else "PIN"
        conexao.execute(
            "UPDATE movimentacoes SET confirmacao = ? WHERE id = ?", (adulterado, alvo["id"])
        )

    resultado = cliente.get("/api/auditoria/verificar", headers=cabecalhos_admin).json()
    assert resultado["integra"] is False
    assert resultado["quebra_em"] == alvo["id"]

    with transacao() as conexao:  # restaura para não contaminar os demais testes
        conexao.execute(
            "UPDATE movimentacoes SET confirmacao = ? WHERE id = ?", (original, alvo["id"])
        )
    assert cliente.get("/api/auditoria/verificar", headers=cabecalhos_admin).json()["integra"] is True


def test_exportacao_csv(cliente, cabecalhos_admin):
    resposta = cliente.get("/api/auditoria/exportar.csv", headers=cabecalhos_admin)
    assert resposta.status_code == 200
    linhas = resposta.text.splitlines()
    assert linhas[0].startswith("id,criado_em,tipo")
    assert len(linhas) > 1


def test_operador_nao_audita(cliente, cabecalhos_operador):
    assert cliente.get("/api/auditoria/verificar", headers=cabecalhos_operador).status_code == 403


# -------------------------------------------------------------- Indicadores
def test_resumo_do_painel(cliente, cabecalhos_admin):
    resumo = cliente.get("/api/dashboard/resumo", headers=cabecalhos_admin).json()
    assert resumo["estoque"]["disponivel"] > 0
    assert "ENTREGA" in resumo["movimentos_30d"]
    assert "total" in resumo["alertas"]


def test_consumo_agrupado(cliente, cabecalhos_admin):
    for agrupamento in ("setor", "tipo", "colaborador", "item"):
        corpo = cliente.get(
            f"/api/dashboard/consumo?agrupar={agrupamento}", headers=cabecalhos_admin
        ).json()
        assert corpo["agrupado_por"] == agrupamento
        assert isinstance(corpo["linhas"], list)


def test_alertas_de_atraso(cliente, cabecalhos_admin):
    """O SLA vence com base na data de entrega; peças recém-entregues não alertam."""
    corpo = cliente.get("/api/alertas", headers=cabecalhos_admin).json()
    assert corpo["total"] >= 0
    for alerta in corpo["alertas"]:
        assert alerta["dias_atraso"] >= 0
        assert alerta["severidade"] in {"atencao", "critico"}


# ---------------------------------------------------------------- QR Codes
def test_qr_do_cracha_resolve_o_colaborador(cliente, cabecalhos_admin):
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10028")

    svg = cliente.get(f"/api/qr/colaborador/{colaborador['id']}.svg", headers=cabecalhos_admin)
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")

    leitura = cliente.post(
        "/api/qr/resolver",
        headers=cabecalhos_admin,
        json={"conteudo": f"uniforme://c/{colaborador['qr_token']}"},
    )
    assert leitura.status_code == 200
    assert leitura.json()["registro"]["matricula"] == "10028"


def test_qr_invalido(cliente, cabecalhos_admin):
    assert cliente.post(
        "/api/qr/resolver", headers=cabecalhos_admin, json={"conteudo": "https://exemplo.com"}
    ).status_code == 400
    assert cliente.post(
        "/api/qr/resolver", headers=cabecalhos_admin, json={"conteudo": "uniforme://c/inexistente"}
    ).status_code == 404


def test_kit_e_pecas_individuais(cliente, cabecalhos_admin):
    jaleco = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-M")
    calca = item_por_codigo(cliente, cabecalhos_admin, "CAL-BR-M")

    kit = cliente.post(
        "/api/qr/kits",
        headers=cabecalhos_admin,
        json={
            "nome": "Kit enfermagem M",
            "itens": [
                {"item_id": jaleco["id"], "quantidade": 2},
                {"item_id": calca["id"], "quantidade": 2},
            ],
        },
    )
    assert kit.status_code == 201

    leitura = cliente.post(
        "/api/qr/resolver", headers=cabecalhos_admin, json={"conteudo": f"uniforme://k/{kit.json()['token']}"}
    )
    assert leitura.json()["escopo"] == "kit"
    assert len(leitura.json()["registro"]["itens"]) == 2

    avental = item_por_codigo(cliente, cabecalhos_admin, "AVE-CH-U")
    pecas = cliente.post(
        "/api/qr/pecas", headers=cabecalhos_admin, json={"item_id": avental["id"], "quantidade": 3}
    )
    assert pecas.status_code == 201
    assert len(pecas.json()["pecas"]) == 3
    assert pecas.json()["pecas"][0]["patrimonio"].startswith("AVE-CH-U-")


# ----------------------------------------------------------------- Evidência
def test_foto_exige_token_de_sessao(cliente, cabecalhos_admin, foto_bancada):
    item = item_por_codigo(cliente, cabecalhos_admin, "JAL-BR-GG")
    colaborador = colaborador_por_matricula(cliente, cabecalhos_admin, "10029")
    resposta = cliente.post(
        "/api/movimentacoes/entrega",
        headers=cabecalhos_admin,
        data={
            "colaborador_id": colaborador["id"],
            "itens": json.dumps([{"item_id": item["id"], "quantidade": 1}]),
            "confirmacao": "PIN", "pin": "0029",
        },
        files={"foto": ("b.jpg", foto_bancada(1), "image/jpeg")},
    )
    nome = resposta.json()["movimentacao"]["foto_nome"]

    assert cliente.get(f"/api/fotos/{nome}").status_code == 401
    token = cabecalhos_admin["Authorization"].split()[1]
    assert cliente.get(f"/api/fotos/{nome}?t={token}").status_code == 200


def test_travessia_de_caminho_na_foto(cliente, cabecalhos_admin):
    token = cabecalhos_admin["Authorization"].split()[1]
    resposta = cliente.get(f"/api/fotos/..%2F..%2Funiformes.db?t={token}")
    assert resposta.status_code in {400, 404}
