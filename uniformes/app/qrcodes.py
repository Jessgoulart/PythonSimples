"""Geração de QR Codes (crachá do colaborador, kit e peça individual).

O conteúdo do QR é uma URI curta `uniforme://<escopo>/<token>`; o token é opaco
e sorteado, então o código não expõe matrícula nem dado pessoal se for fotografado.
"""
from __future__ import annotations

import io

import segno

ESCOPOS = {"colaborador": "c", "kit": "k", "peca": "p"}


def montar_conteudo(escopo: str, token: str) -> str:
    if escopo not in ESCOPOS:
        raise ValueError(f"Escopo de QR desconhecido: {escopo}")
    return f"uniforme://{ESCOPOS[escopo]}/{token}"


def interpretar_conteudo(conteudo: str) -> tuple[str, str]:
    """Recebe o texto lido do QR e devolve (escopo, token)."""
    texto = conteudo.strip()
    if not texto.startswith("uniforme://"):
        raise ValueError("QR Code não pertence ao sistema de uniformes")
    corpo = texto[len("uniforme://"):]
    sigla, _, token = corpo.partition("/")
    for escopo, letra in ESCOPOS.items():
        if letra == sigla and token:
            return escopo, token
    raise ValueError("QR Code inválido")


def svg(escopo: str, token: str, escala: int = 6) -> bytes:
    """QR em SVG — nítido em qualquer impressora, sem dependência de raster."""
    buffer = io.BytesIO()
    segno.make(montar_conteudo(escopo, token), error="m").save(
        buffer, kind="svg", scale=escala, border=2, dark="#0b1f33"
    )
    return buffer.getvalue()


def png(escopo: str, token: str, escala: int = 8) -> bytes:
    buffer = io.BytesIO()
    segno.make(montar_conteudo(escopo, token), error="m").save(
        buffer, kind="png", scale=escala, border=2, dark="#0b1f33"
    )
    return buffer.getvalue()
