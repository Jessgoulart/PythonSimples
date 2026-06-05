# Fase 3 — Fundamentos de IA e LLMs

> 🎯 **Meta da fase:** conversar com um modelo de IA pelo seu código, entender
> **tokens** e **custo**, e aprender a escrever bons prompts.

Aqui você sai de "usuária de ChatGPT" e vira "desenvolvedora que controla a IA por código".

---

## 📚 O que você vai aprender

### 1. O que é um LLM (de verdade, sem mistério)
- [ ] O que é um modelo de linguagem e como ele "prevê" texto
- [ ] A diferença entre usar pelo site (ChatGPT/Claude) e usar pela **API**
- [ ] Conceitos: **prompt** (o que você manda) e **completion/response** (o que volta)

### 2. Sua primeira chamada de IA por código
Usando a API de um LLM (ex.: Claude, da Anthropic):
```python
from anthropic import Anthropic

client = Anthropic(api_key="sua-chave-secreta")

resposta = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=300,
    messages=[
        {"role": "user", "content": "Explique RAG em uma frase simples."}
    ],
)
print(resposta.content[0].text)
```
- [ ] Instalar o SDK (`pip install anthropic`)
- [ ] Fazer sua primeira chamada e receber a resposta
- [ ] Entender `messages`, `role` (`user`/`assistant`/`system`) e `model`

> 🔗 Repara como tudo da Fase 2 aparece aqui: instalar pacote, API key no `.env`,
> ler a resposta. **Por isso a ordem importa.**

### 3. Tokens e custo — o "controle de custo por token" do anúncio
- [ ] O que é um **token** e como o texto vira tokens
- [ ] Como **contar tokens** antes de enviar
- [ ] Como funciona o **preço** (custo por milhão de tokens de entrada e de saída)
- [ ] Por que respostas longas e contextos grandes custam mais
- [ ] O parâmetro `max_tokens` para limitar o tamanho (e o gasto) da resposta

```python
# Exemplo de raciocínio de custo:
# entrada: 1.000 tokens  +  saída: 500 tokens
# se o modelo custa $3 por milhão (entrada) e $15 por milhão (saída):
#   (1000/1_000_000)*3 + (500/1_000_000)*15 = $0.0105 por chamada
```
> 💡 **Você acabou de tocar diretamente no "controle de custo por token" do anúncio.**
> Não era nenhum bicho de sete cabeças, era aritmética + um parâmetro.

### 4. Engenharia de prompt (prompt engineering)
- [ ] Como dar instruções claras ao modelo
- [ ] **System prompt** — definir o "papel" do modelo
- [ ] Dar exemplos no prompt (few-shot)
- [ ] Pedir saída em formato específico (ex.: JSON)
- [ ] Controlar criatividade com `temperature`

### 5. Limitações dos LLMs (por que RAG existe)
- [ ] **Alucinação** — quando o modelo inventa com confiança
- [ ] **Corte de conhecimento** — ele não sabe de fatos recentes nem dos seus documentos
- [ ] **Limite de contexto** — quanto texto cabe de uma vez

> 🎯 Entender essas 3 limitações é o que torna a **Fase 4 (RAG)** óbvia: RAG existe
> justamente para resolver "ele não conhece os meus documentos".

---

## ✅ Checklist de domínio da Fase 3

- [ ] Fiz pelo menos uma chamada de API a um LLM pelo meu código
- [ ] Entendo `role`, `system prompt` e `messages`
- [ ] Sei explicar o que é um token e estimar o custo de uma chamada
- [ ] Sei usar `max_tokens` e `temperature`
- [ ] Sei escrever um prompt claro e pedir saída em JSON
- [ ] Sei explicar alucinação, corte de conhecimento e limite de contexto
- [ ] Fiz os projetos da Fase 3

---

## 🎓 Recursos recomendados

- **Documentação da Anthropic** (Claude) — guia de primeiros passos e de prompt engineering
- Guias de **prompt engineering** (a própria Anthropic tem um excelente, gratuito)
- Brincar bastante: refazer o mesmo pedido mudando o prompt e observar a diferença

---

## ➡️ Próxima fase

[Fase 4 — RAG](./fase-04-rag.md) — a primeira palavra-chave do anúncio, na prática.
