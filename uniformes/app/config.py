"""Configuração central do sistema, lida de variáveis de ambiente."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("UNIFORMES_DATA_DIR", BASE_DIR.parent / "dados"))


def _flag(nome: str, padrao: bool = False) -> bool:
    valor = os.getenv(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


@dataclass(frozen=True)
class Config:
    banco: Path = field(default_factory=lambda: DATA_DIR / "uniformes.db")
    fotos: Path = field(default_factory=lambda: DATA_DIR / "fotos")
    assinaturas: Path = field(default_factory=lambda: DATA_DIR / "assinaturas")

    # Visão computacional: "auto" usa Claude quando há chave, senão cai no offline.
    provedor_visao: str = field(default_factory=lambda: os.getenv("UNIFORMES_VISAO", "auto"))
    modelo_visao: str = field(default_factory=lambda: os.getenv("UNIFORMES_MODELO", "claude-opus-5"))

    # Tolerância da conferência automática: divergência aceita sem travar a entrega.
    tolerancia_ia: int = field(default_factory=lambda: int(os.getenv("UNIFORMES_TOLERANCIA_IA", "0")))

    # Sessões de operador (segundos).
    duracao_sessao: int = field(default_factory=lambda: int(os.getenv("UNIFORMES_SESSAO", str(12 * 3600))))

    # Bloqueia a entrega quando a IA acusa divergência acima da tolerância.
    bloquear_divergencia: bool = field(default_factory=lambda: _flag("UNIFORMES_BLOQUEAR_DIVERGENCIA", False))

    def preparar_diretorios(self) -> None:
        for caminho in (self.banco.parent, self.fotos, self.assinaturas):
            caminho.mkdir(parents=True, exist_ok=True)


config = Config()
