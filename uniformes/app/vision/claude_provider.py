"""Conferência visual com Claude (visão + saída estruturada).

A foto padronizada da bancada é enviada junto com a lista declarada; o modelo
devolve um JSON validado por schema com contagem, tipos e divergências.
"""
from __future__ import annotations

import base64
import logging
from typing import Any

from pydantic import BaseModel, Field

from ..config import config
from .base import CONFERE, DIVERGENTE, INCONCLUSIVO, Conferencia, ItemDetectado, ItemEsperado

logger = logging.getLogger(__name__)

INSTRUCOES = """Você é o conferente visual de uma rouparia hospitalar.

Recebe a foto de uma bancada padronizada com peças de uniforme e a lista que o
operador declarou estar entregando. Sua tarefa é contar e classificar as peças
visíveis e apontar divergências em relação à lista.

Regras:
- Conte peças individuais, não pilhas. Uma pilha de 3 jalecos conta como 3.
- Se a foto estiver desfocada, escura, cortada ou com peças sobrepostas a ponto
  de impedir a contagem, use status INCONCLUSIVO — não chute.
- Classifique o tipo com o vocabulário da lista declarada quando reconhecível
  (jaleco, calça, blusa, pijama cirúrgico, avental, touca, propé).
- Tamanho normalmente não é legível na foto: só informe se houver etiqueta nítida.
- confianca vai de 0 a 1 e reflete o quanto você confia na própria contagem.
- Use status CONFERE apenas quando o total e os tipos batem com o declarado.
"""


class _ItemVisto(BaseModel):
    tipo: str = Field(description="Tipo da peça em português, minúsculo")
    quantidade: int = Field(ge=0, description="Quantidade contada deste tipo")
    confianca: float = Field(ge=0, le=1, description="Confiança na contagem deste tipo")


class _Laudo(BaseModel):
    status: str = Field(description="CONFERE, DIVERGENTE ou INCONCLUSIVO")
    total_detectado: int = Field(ge=0, description="Total de peças contadas na foto")
    confianca: float = Field(ge=0, le=1, description="Confiança geral do laudo")
    itens: list[_ItemVisto] = Field(default_factory=list)
    divergencias: list[str] = Field(
        default_factory=list,
        description="Diferenças entre a foto e o declarado, uma frase por divergência",
    )
    observacoes: str = Field(default="", description="Observações sobre a qualidade da foto")


class ClaudeVisao:
    """Provedor de visão baseado na API da Anthropic."""

    nome = "claude"

    def __init__(self, cliente: Any | None = None, modelo: str | None = None) -> None:
        self._cliente = cliente
        self.modelo = modelo or config.modelo_visao

    @property
    def cliente(self) -> Any:
        if self._cliente is None:
            import anthropic  # importado sob demanda: o modo offline não precisa da lib

            self._cliente = anthropic.Anthropic()
        return self._cliente

    def conferir(self, imagem: bytes, esperados: list[ItemEsperado]) -> Conferencia:
        total_declarado = sum(item.quantidade for item in esperados)
        declarado = "\n".join(
            f"- {item.quantidade}x {item.tipo} (tamanho {item.tamanho})" for item in esperados
        )

        try:
            resposta = self.cliente.messages.parse(
                model=self.modelo,
                max_tokens=8000,
                system=INSTRUCOES,
                output_config={"effort": "low"},
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": base64.standard_b64encode(imagem).decode(),
                                },
                            },
                            {
                                "type": "text",
                                "text": (
                                    f"Peças declaradas pelo operador ({total_declarado} no total):\n"
                                    f"{declarado}\n\nConfira a foto contra essa lista."
                                ),
                            },
                        ],
                    }
                ],
                output_format=_Laudo,
            )
        except Exception as erro:  # rede, cota, credencial — a entrega não pode parar
            logger.warning("Conferência por IA indisponível: %s", erro)
            return Conferencia(
                status=INCONCLUSIVO,
                confianca=0.0,
                total_declarado=total_declarado,
                total_detectado=None,
                provedor=self.nome,
                observacoes=f"Serviço de visão indisponível ({type(erro).__name__}). Conferência manual necessária.",
            )

        if getattr(resposta, "stop_reason", None) == "refusal":
            return Conferencia(
                status=INCONCLUSIVO,
                confianca=0.0,
                total_declarado=total_declarado,
                total_detectado=None,
                provedor=self.nome,
                observacoes="O modelo recusou analisar esta imagem. Conferência manual necessária.",
            )

        laudo: _Laudo = resposta.parsed_output
        status = laudo.status.upper()
        if status not in {CONFERE, DIVERGENTE, INCONCLUSIVO}:
            status = INCONCLUSIVO

        # A contagem manda: se o total não bate, o laudo é divergente por definição.
        if status == CONFERE and laudo.total_detectado != total_declarado:
            status = DIVERGENTE
            laudo.divergencias.append(
                f"Total declarado ({total_declarado}) difere do contado na foto ({laudo.total_detectado})."
            )

        return Conferencia(
            status=status,
            confianca=laudo.confianca,
            total_declarado=total_declarado,
            total_detectado=laudo.total_detectado,
            provedor=f"{self.nome}:{self.modelo}",
            itens_detectados=[
                ItemDetectado(tipo=i.tipo, quantidade=i.quantidade, confianca=i.confianca)
                for i in laudo.itens
            ],
            divergencias=laudo.divergencias,
            observacoes=laudo.observacoes,
        )
