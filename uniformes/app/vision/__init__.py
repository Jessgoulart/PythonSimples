"""Seleção do provedor de conferência visual.

`UNIFORMES_VISAO` aceita:
  auto    -> Claude quando há credencial da Anthropic; senão, offline (padrão)
  claude  -> força a IA de visão
  offline -> força a segmentação local
"""
from __future__ import annotations

import os
from functools import lru_cache

from ..config import config
from .base import (
    CONFERE,
    DIVERGENTE,
    INCONCLUSIVO,
    Conferencia,
    ItemDetectado,
    ItemEsperado,
    ProvedorVisao,
)
from .claude_provider import ClaudeVisao
from .offline_provider import VisaoOffline

__all__ = [
    "CONFERE",
    "DIVERGENTE",
    "INCONCLUSIVO",
    "Conferencia",
    "ItemDetectado",
    "ItemEsperado",
    "ProvedorVisao",
    "ClaudeVisao",
    "VisaoOffline",
    "obter_provedor",
    "descrever_provedor",
]


def _tem_credencial_anthropic() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


@lru_cache(maxsize=1)
def obter_provedor() -> ProvedorVisao:
    escolha = config.provedor_visao.strip().lower()
    if escolha == "claude":
        return ClaudeVisao()
    if escolha == "offline":
        return VisaoOffline()
    return ClaudeVisao() if _tem_credencial_anthropic() else VisaoOffline()


def descrever_provedor() -> dict[str, str]:
    provedor = obter_provedor()
    return {
        "provedor": provedor.nome,
        "modo": config.provedor_visao,
        "modelo": getattr(provedor, "modelo", ""),
    }
