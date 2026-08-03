# Rouparia — Controle de Uniformes Hospitalares (sem RFID)

Implementação do projeto de controle de entrega e devolução de uniformes com
evidência fotográfica, conferência por IA, rastreabilidade por QR Code e
auditoria à prova de adulteração — sem etiqueta RFID.

O fluxo do documento original está implementado ponta a ponta:

1. Identificação do colaborador por busca, matrícula ou QR Code do crachá.
2. Seleção das peças (tipo, tamanho e quantidade), com estoque em tempo real.
3. Fotografia obrigatória das peças na bancada padronizada.
4. Conferência visual automática da quantidade e do tipo das peças.
5. Confirmação do recebimento por PIN, assinatura ou leitura do crachá.
6. Registro da movimentação, baixa de estoque e histórico individual.

---

## Como rodar

```bash
cd uniformes
pip install -r requirements.txt

python -m scripts.seed --com-movimentos     # dados de demonstração
python -m uvicorn app.main:aplicacao --reload --port 8000
```

Abra <http://localhost:8000>.

| Usuário    | Senha           | Papel     |
| ---------- | --------------- | --------- |
| `admin`    | `uniformes2026` | ADMIN     |
| `rouparia` | `rouparia2026`  | OPERADOR  |

> Troque essas senhas antes de qualquer uso real: elas existem só para a demonstração.

Documentação interativa da API em `/docs`.

### Testes

```bash
python -m pytest tests -q     # 32 testes
```

---

## Conferência visual: dois provedores

O item 4 do projeto ("IA realiza conferência visual") tem duas implementações
por trás da mesma interface, escolhidas por variável de ambiente.

| Provedor  | Como funciona | O que entrega | Limite |
| --------- | ------------- | ------------- | ------ |
| `claude`  | Envia a foto e a lista declarada para a API da Anthropic com saída estruturada | Conta as peças **e classifica o tipo**, apontando divergências em texto | Precisa de rede e de `ANTHROPIC_API_KEY` |
| `offline` | Segmentação local (Otsu + componentes conexos, via Pillow) | Conta os volumes separados na bancada e **rejeita foto tremida ou mal enquadrada** | Não identifica o tipo da peça; peças dobradas juntas contam como uma |

O modo padrão é `auto`: usa Claude quando há credencial e cai no offline quando
não há. A rouparia nunca fica sem conferência — no pior caso o laudo sai como
`INCONCLUSIVO` e a decisão volta para o operador, registrada como tal.

```bash
export UNIFORMES_VISAO=auto          # auto | claude | offline
export ANTHROPIC_API_KEY=...         # habilita o provedor Claude
```

### Bancada padronizada

O provedor offline depende do que o próprio projeto já exige: fundo de cor
uniforme contrastante com as peças e volumes separados. A interface desenha uma
guia de enquadramento sobre a câmera para induzir esse padrão.

---

## Auditoria encadeada por hash

Cada movimentação grava o SHA-256 do próprio conteúdo somado ao hash da
movimentação anterior. Alterar um registro passado — inclusive direto no banco —
quebra a cadeia a partir dali.

`GET /api/auditoria/verificar` recalcula tudo e aponta o primeiro registro
divergente. É evidência de integridade para auditoria hospitalar sem custo de
infraestrutura. O teste `test_adulteracao_quebra_a_cadeia` prova o comportamento.

A foto é endereçada pelo próprio SHA-256, e esse hash entra no conteúdo assinado:
trocar a imagem de uma entrega também quebra a cadeia.

---

## Estoque e ciclo da peça

```
compra ──▶ disponível ──entrega──▶ em uso ──devolução──▶ lavanderia
              ▲                                              │
              └──────────────── reposição ───────────────────┘
```

A devolução pode ir direto para o estoque (`destino=ESTOQUE`) quando a peça não
precisa passar pela lavanderia. Os alertas de não devolução usam o SLA em dias
configurado por peça — um avental de chumbo tem SLA diferente de um pijama.

---

## Fases previstas

| Fase | Escopo | Situação |
| ---- | ------ | -------- |
| 1 | Controle por quantidade + foto + dashboard | Implementada |
| 2 | QR Code por kit de roupas | Implementada (`/api/qr/kits`) |
| 3 | QR Code individual nas peças de maior valor | Estrutura implementada (`/api/qr/pecas`, tabela `pecas` com patrimônio, situação e ciclos de lavagem) |
| 3 | Integração com lavanderia e RH | Estado `em_lavanderia` e reposição por origem já existem; falta o conector do sistema externo |

---

## Funcionamento sem rede

A interface é um PWA instalável. Quando o Wi-Fi da ala cai:

- O service worker mantém a interface no ar (a API nunca é servida de cache —
  estoque velho seria pior que erro).
- Entregas e devoluções vão para uma fila no IndexedDB, com foto e assinatura.
- Ao reconectar, a fila é reenviada. Cada registro carrega uma chave de
  idempotência, então reenvio não duplica movimentação nem baixa estoque duas vezes.
- Registro recusado pelo servidor (PIN errado, estoque insuficiente) sai da fila
  e avisa o operador em vez de tentar para sempre.

---

## Configuração

| Variável | Padrão | Para que serve |
| -------- | ------ | -------------- |
| `UNIFORMES_DATA_DIR` | `uniformes/dados` | Banco, fotos e assinaturas |
| `UNIFORMES_VISAO` | `auto` | Provedor de conferência visual |
| `UNIFORMES_MODELO` | `claude-opus-5` | Modelo usado no provedor Claude |
| `UNIFORMES_BLOQUEAR_DIVERGENCIA` | `0` | Se `1`, divergência da IA impede a gravação |
| `UNIFORMES_TOLERANCIA_IA` | `0` | Diferença de peças aceita antes de bloquear |
| `UNIFORMES_SESSAO` | `43200` | Duração da sessão do operador, em segundos |

`UNIFORMES_BLOQUEAR_DIVERGENCIA` vem desligado de propósito: numa rouparia, travar
a entrega por um laudo automático incorreto custa mais que registrar a divergência
e deixar a auditoria cobrar depois. Ligue quando a taxa de acerto do provedor
estiver medida na sua bancada.

---

## Estrutura

```
uniformes/
├── app/
│   ├── config.py        variáveis de ambiente
│   ├── db.py            conexão SQLite e transações
│   ├── schema.sql       esquema completo
│   ├── security.py      hash de senha/PIN, sessões, papéis
│   ├── ledger.py        cadeia de hashes e verificação
│   ├── services.py      regras de entrega, devolução e estoque
│   ├── qrcodes.py       geração e leitura dos QR Codes
│   ├── vision/          provedores de conferência visual
│   ├── routers/         rotas HTTP
│   └── static/          PWA (HTML, CSS, JS, service worker)
├── scripts/seed.py      dados de demonstração
└── tests/               testes de fluxo
```

---

## Segurança e dados pessoais

- Senhas e PINs guardados com PBKDF2-SHA256 (240 mil iterações), nunca em texto.
- O QR do crachá carrega um token aleatório opaco — fotografar o crachá não revela
  matrícula, nome nem setor.
- Fotos e assinaturas só são servidas com sessão válida, e o caminho é validado
  contra travessia de diretório.
- Papéis: `OPERADOR` movimenta; `GESTOR` e `ADMIN` cadastram e auditam.

Ponto em aberto para uso real: as fotos das entregas são dado pessoal do
colaborador. Defina retenção e base legal antes de implantar, e restrinja quem
acessa o histórico fotográfico.
