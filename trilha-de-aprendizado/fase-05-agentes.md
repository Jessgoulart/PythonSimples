# Fase 5 — Agentes e múltiplos agentes

> 🎯 **Meta da fase:** criar uma IA que **age** (usa ferramentas, decide em etapas)
> e fazer **vários agentes colaborarem** — o "múltiplos agentes" do anúncio.

Até aqui o modelo só respondia texto. Agora ele vai **fazer coisas**.

---

## 📚 O que você vai aprender

### 1. O que é um agente
- [ ] Um agente = LLM + **ferramentas** + capacidade de decidir o que fazer em loop
- [ ] O ciclo do agente: **pensar → escolher uma ação → executar → observar → repetir**
- [ ] A diferença entre um "chatbot" e um "agente"

> 🛠️ **Analogia:** um chatbot te dá uma receita. Um agente vai na cozinha,
> pega os ingredientes, liga o fogão e cozinha — ele **executa**.

### 2. Tool use / Function calling (a chave de tudo)
- [ ] Como dar **ferramentas** ao modelo (funções Python que ele pode pedir para chamar)
- [ ] Como o modelo decide *quando* e *com quais argumentos* usar uma ferramenta
```python
# Exemplo de ferramenta que o agente pode usar:
def buscar_clima(cidade: str) -> str:
    """Retorna o clima atual de uma cidade."""
    # ... chama uma API de clima ...
    return "26°C, ensolarado"

# Você descreve essa função para o LLM, e ele decide chamá-la quando precisar.
```
- [ ] Definir ferramentas, receber o pedido do modelo, executar e devolver o resultado

### 3. Loops de agente e raciocínio
- [ ] O padrão **ReAct** (Reasoning + Acting): o agente alterna raciocínio e ação
- [ ] **Memória** do agente (lembrar do que já fez na conversa)
- [ ] Controlar quando parar (evitar loops infinitos — e gasto infinito 💸)

### 4. Múltiplos agentes (multi-agente)
- [ ] **Orquestração**: um agente "gerente" distribui tarefas para agentes especializados
- [ ] Padrões comuns:
  - **Roteador** — decide qual agente atende cada pedido
  - **Pipeline** — agentes em sequência (pesquisar → escrever → revisar)
  - **Supervisor** — um coordena vários e junta os resultados
- [ ] Como os agentes trocam informação entre si
- [ ] Frameworks: **LangGraph**, **CrewAI**, **AutoGen** (e o Claude Agent SDK)

> 🏢 **Lembra do escritório da Fase 0?** Aqui você o constrói: pesquisador, redator,
> revisor — cada um um agente, coordenados por um supervisor.

### 5. Juntando com RAG
- [ ] Dar a um agente a ferramenta de **buscar nos documentos** (o RAG da Fase 4 vira
      uma ferramenta do agente!)
- [ ] Agora você tem **"RAG + múltiplos agentes"** — metade da frase do anúncio. 🎉

### 6. Riscos e controle
- [ ] Agentes podem errar, repetir ações e gastar muito — por que precisam de limites
- [ ] Validar o que o agente faz antes de ações sensíveis

---

## ✅ Checklist de domínio da Fase 5

- [ ] Entendo o ciclo pensar→agir→observar de um agente
- [ ] Sei dar ferramentas a um LLM (function calling) e executá-las
- [ ] Construí um agente que usa pelo menos 2 ferramentas
- [ ] Construí um sistema com 2+ agentes colaborando
- [ ] Transformei meu RAG da Fase 4 numa ferramenta de um agente
- [ ] Sei limitar passos/custo de um agente
- [ ] Fiz o projeto multi-agente em [`projetos-praticos.md`](./projetos-praticos.md)

---

## 🎓 Recursos recomendados

- Guia de **tool use / function calling** da Anthropic
- Documentação de **LangGraph** e **CrewAI**
- **Claude Agent SDK** (para construir agentes mais sérios)

---

## ➡️ Próxima fase

[Fase 6 — Produção](./fase-06-producao.md) — a fase que fecha **toda** a frase do anúncio.
