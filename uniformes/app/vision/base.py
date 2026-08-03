"""Contrato comum dos provedores de conferência visual."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

# Resultados possíveis da conferência automática.
CONFERE = "CONFERE"          # a foto bate com o que foi declarado
DIVERGENTE = "DIVERGENTE"    # a foto contradiz o declarado
INCONCLUSIVO = "INCONCLUSIVO"  # não deu para afirmar (foto ruim, provedor limitado)


@dataclass
class ItemEsperado:
    tipo: str
    tamanho: str
    quantidade: int


@dataclass
class ItemDetectado:
    tipo: str
    quantidade: int
    confianca: float = 0.0


@dataclass
class Conferencia:
    status: str
    confianca: float
    total_declarado: int
    total_detectado: int | None
    provedor: str
    itens_detectados: list[ItemDetectado] = field(default_factory=list)
    divergencias: list[str] = field(default_factory=list)
    observacoes: str = ""

    def como_dicionario(self) -> dict[str, Any]:
        return asdict(self)


class ProvedorVisao(Protocol):
    nome: str

    def conferir(self, imagem: bytes, esperados: list[ItemEsperado]) -> Conferencia:
        """Compara a foto da bancada com as peças declaradas na entrega."""
        ...
