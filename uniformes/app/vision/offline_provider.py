"""Conferência visual offline, sem depender de nenhum serviço externo.

Funciona porque o fluxo do projeto exige *bancada padronizada*: fundo de cor
uniforme e contrastante com as peças. Com isso dá para segmentar a foto por
limiar de Otsu e contar os volumes separados por componentes conexos.

Limite honesto: conta volumes, não reconhece o tipo da peça. Serve como rede de
segurança quando a IA de visão está indisponível — e como verificação de
qualidade da foto (nitidez, enquadramento), que sozinha já barra registro ruim.
"""
from __future__ import annotations

import io
import logging
from collections import deque

from PIL import Image, ImageFilter, ImageStat

from .base import CONFERE, DIVERGENTE, INCONCLUSIVO, Conferencia, ItemDetectado, ItemEsperado

logger = logging.getLogger(__name__)

LARGURA_ANALISE = 640
AREA_MINIMA_RELATIVA = 0.004   # volumes menores que 0,4% da foto são ruído
AREA_MAXIMA_RELATIVA = 0.55    # um volume ocupando mais da metade = peças sobrepostas
NITIDEZ_MINIMA = 6.0           # desvio padrão das bordas; abaixo disso a foto está tremida


def _limiar_otsu(histograma: list[int], total: int) -> int:
    soma_total = sum(i * h for i, h in enumerate(histograma))
    soma_fundo = 0.0
    peso_fundo = 0
    melhor_variancia = -1.0
    limiar = 127
    for tom in range(256):
        peso_fundo += histograma[tom]
        if peso_fundo == 0:
            continue
        peso_frente = total - peso_fundo
        if peso_frente == 0:
            break
        soma_fundo += tom * histograma[tom]
        media_fundo = soma_fundo / peso_fundo
        media_frente = (soma_total - soma_fundo) / peso_frente
        variancia = peso_fundo * peso_frente * (media_fundo - media_frente) ** 2
        if variancia > melhor_variancia:
            melhor_variancia = variancia
            limiar = tom
    return limiar


def _media_das_bordas(pixels: bytes, largura: int, altura: int) -> float:
    """Intensidade média da moldura da imagem — assume-se que ali só há bancada."""
    faixa = max(1, min(largura, altura) // 20)
    amostras: list[int] = []
    for y in range(altura):
        if y < faixa or y >= altura - faixa:
            amostras.extend(pixels[y * largura:(y + 1) * largura])
        else:
            linha = y * largura
            amostras.extend(pixels[linha:linha + faixa])
            amostras.extend(pixels[linha + largura - faixa:linha + largura])
    return sum(amostras) / len(amostras)


def _componentes(mascara: bytearray, largura: int, altura: int) -> list[int]:
    """Áreas dos componentes conexos (4-vizinhança) da máscara binária."""
    visitado = bytearray(len(mascara))
    areas: list[int] = []
    for inicio in range(len(mascara)):
        if not mascara[inicio] or visitado[inicio]:
            continue
        area = 0
        fila = deque([inicio])
        visitado[inicio] = 1
        while fila:
            posicao = fila.popleft()
            area += 1
            y, x = divmod(posicao, largura)
            if x > 0:
                vizinho = posicao - 1
                if mascara[vizinho] and not visitado[vizinho]:
                    visitado[vizinho] = 1
                    fila.append(vizinho)
            if x < largura - 1:
                vizinho = posicao + 1
                if mascara[vizinho] and not visitado[vizinho]:
                    visitado[vizinho] = 1
                    fila.append(vizinho)
            if y > 0:
                vizinho = posicao - largura
                if mascara[vizinho] and not visitado[vizinho]:
                    visitado[vizinho] = 1
                    fila.append(vizinho)
            if y < altura - 1:
                vizinho = posicao + largura
                if mascara[vizinho] and not visitado[vizinho]:
                    visitado[vizinho] = 1
                    fila.append(vizinho)
        areas.append(area)
    return areas


class VisaoOffline:
    """Contagem de volumes por segmentação — roda em qualquer máquina, sem rede."""

    nome = "offline"

    def conferir(self, imagem: bytes, esperados: list[ItemEsperado]) -> Conferencia:
        total_declarado = sum(item.quantidade for item in esperados)

        def inconclusivo(motivo: str) -> Conferencia:
            return Conferencia(
                status=INCONCLUSIVO,
                confianca=0.0,
                total_declarado=total_declarado,
                total_detectado=None,
                provedor=self.nome,
                observacoes=motivo,
            )

        try:
            foto = Image.open(io.BytesIO(imagem))
            foto.load()
        except Exception as erro:
            return inconclusivo(f"Não foi possível ler a imagem ({type(erro).__name__}).")

        cinza = foto.convert("L")
        proporcao = LARGURA_ANALISE / max(cinza.width, 1)
        if proporcao < 1:
            cinza = cinza.resize(
                (LARGURA_ANALISE, max(1, int(cinza.height * proporcao))), Image.BILINEAR
            )

        nitidez = ImageStat.Stat(cinza.filter(ImageFilter.FIND_EDGES)).stddev[0]
        if nitidez < NITIDEZ_MINIMA:
            return inconclusivo(
                f"Foto sem nitidez suficiente para conferência (índice {nitidez:.1f}). Refaça o registro."
            )

        # Suaviza antes de segmentar: tira textura do tecido sem apagar o contorno.
        suave = cinza.filter(ImageFilter.MedianFilter(5))
        largura, altura = suave.size
        pixels = suave.tobytes()  # modo "L": um byte por pixel, em ordem de linha
        total_pixels = len(pixels)

        limiar = _limiar_otsu(suave.histogram(), total_pixels)
        fundo_claro = _media_das_bordas(pixels, largura, altura) > limiar
        mascara = bytearray(
            1 if ((valor < limiar) if fundo_claro else (valor > limiar)) else 0 for valor in pixels
        )

        # Abertura morfológica: remove respingos e fecha frestas dentro da peça.
        binaria = Image.frombytes("L", (largura, altura), bytes(255 if m else 0 for m in mascara))
        binaria = binaria.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))
        mascara = bytearray(1 if valor > 127 else 0 for valor in binaria.tobytes())

        ocupacao = sum(mascara) / total_pixels
        if ocupacao < 0.01:
            return inconclusivo("Nenhuma peça identificada na bancada — verifique o enquadramento.")
        if ocupacao > 0.92:
            return inconclusivo("A bancada não aparece na foto — fundo padronizado não identificado.")

        area_minima = AREA_MINIMA_RELATIVA * total_pixels
        area_maxima = AREA_MAXIMA_RELATIVA * total_pixels
        areas = [a for a in _componentes(mascara, largura, altura) if a >= area_minima]

        if not areas:
            return inconclusivo("Nenhum volume com tamanho de peça foi identificado.")
        if any(area > area_maxima for area in areas):
            return inconclusivo(
                "Peças sobrepostas ou amontoadas: separe os volumes na bancada e refaça a foto."
            )

        detectado = len(areas)
        # A confiança cai quando os volumes têm tamanhos muito díspares — sinal de
        # que uma peça pode ter sido partida em dois ou duas fundidas em uma.
        media = sum(areas) / detectado
        dispersao = (sum((a - media) ** 2 for a in areas) / detectado) ** 0.5 / media
        confianca = round(max(0.25, min(0.75, 0.75 - dispersao * 0.4)), 2)

        if detectado == total_declarado:
            return Conferencia(
                status=CONFERE,
                confianca=confianca,
                total_declarado=total_declarado,
                total_detectado=detectado,
                provedor=self.nome,
                itens_detectados=[
                    ItemDetectado(tipo="volume não classificado", quantidade=detectado, confianca=confianca)
                ],
                observacoes=(
                    "Contagem por segmentação confere com o declarado. "
                    "O modo offline não identifica o tipo da peça."
                ),
            )

        return Conferencia(
            status=DIVERGENTE,
            confianca=confianca,
            total_declarado=total_declarado,
            total_detectado=detectado,
            provedor=self.nome,
            itens_detectados=[
                ItemDetectado(tipo="volume não classificado", quantidade=detectado, confianca=confianca)
            ],
            divergencias=[
                f"Foram declaradas {total_declarado} peças, mas a foto mostra {detectado} volumes separados."
            ],
            observacoes="O modo offline conta volumes; peças dobradas juntas contam como uma.",
        )
