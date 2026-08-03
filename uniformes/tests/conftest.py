"""Fixtures compartilhadas: banco isolado por sessão de teste e cliente autenticado."""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


@pytest.fixture(scope="session", autouse=True)
def ambiente(tmp_path_factory):
    """Aponta o app para um diretório temporário antes de qualquer import."""
    dados = tmp_path_factory.mktemp("dados")
    os.environ["UNIFORMES_DATA_DIR"] = str(dados)
    os.environ["UNIFORMES_VISAO"] = "offline"
    os.environ["UNIFORMES_BLOQUEAR_DIVERGENCIA"] = "0"
    yield dados


@pytest.fixture(scope="session")
def cliente(ambiente):
    from fastapi.testclient import TestClient

    from scripts.seed import semear

    semear()
    from app.main import aplicacao

    with TestClient(aplicacao) as testador:
        yield testador


@pytest.fixture(scope="session")
def cabecalhos_admin(cliente):
    resposta = cliente.post("/api/auth/login", json={"login": "admin", "senha": "uniformes2026"})
    assert resposta.status_code == 200
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


@pytest.fixture(scope="session")
def cabecalhos_operador(cliente):
    resposta = cliente.post("/api/auth/login", json={"login": "rouparia", "senha": "rouparia2026"})
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


@pytest.fixture
def foto_bancada():
    """Gera a foto sintética de uma bancada padronizada com N peças separadas."""
    from PIL import Image, ImageDraw

    def construir(quantidade: int) -> bytes:
        imagem = Image.new("RGB", (900, 620), (28, 34, 44))
        desenho = ImageDraw.Draw(imagem)
        for indice in range(quantidade):
            x = 55 + (indice % 4) * 212
            y = 70 + (indice // 4) * 250
            desenho.rounded_rectangle([x, y, x + 165, y + 185], radius=18, fill=(238, 240, 245))
        buffer = io.BytesIO()
        imagem.save(buffer, "JPEG", quality=92)
        return buffer.getvalue()

    return construir
