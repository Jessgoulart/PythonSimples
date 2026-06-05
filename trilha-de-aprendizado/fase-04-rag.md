# Fase 4 — RAG (Retrieval-Augmented Generation)

> 🎯 **Meta da fase:** construir um sistema que responde perguntas **com base nos
> seus próprios documentos** — a primeira palavra grande do anúncio, agora na sua mão.

Esta é a fase em que seu portfólio começa a impressionar. Um projeto de RAB
bem-feito já vale uma vaga júnior em IA.

---

## 🧩 A ideia em 4 passos

RAG = buscar a informação certa **antes** de perguntar ao modelo. O fluxo:

```
1. INDEXAR   -> Pego meus documentos, quebro em pedaços e guardo de forma "buscável"
2. BUSCAR    -> Quando chega uma pergunta, encontro os pedaços mais relevantes
3. MONTAR    -> Junto a pergunta + os pedaços encontrados num prompt
4. RESPONDER -> Mando pro LLM, que responde baseado naqueles pedaços
```

---

## 📚 O que você vai aprender

### 1. Embeddings (a mágica por trás da busca)
- [ ] O que é um **embedding**: transformar texto em uma lista de números que
      representa o **significado** dele
- [ ] Por que isso permite achar textos "parecidos em sentido", não só por palavra igual
- [ ] Gerar embeddings via API

> 🧲 **Analogia:** embeddings colocam cada trecho de texto num "mapa" onde coisas
> de significado parecido ficam perto. Buscar = achar os vizinhos da pergunta.

### 2. Chunking (quebrar documentos)
- [ ] Por que documentos grandes precisam ser quebrados em **pedaços (chunks)**
- [ ] Estratégias de chunking (tamanho, sobreposição)
- [ ] O equilíbrio: pedaço grande demais = caro e impreciso; pequeno demais = sem contexto

### 3. Banco de dados vetorial (vector database)
- [ ] O que é um **vector database** — guarda embeddings e faz busca por similaridade
- [ ] Ferramentas comuns: **Chroma** (ótima para começar), FAISS, Pinecone, pgvector
- [ ] Inserir documentos e buscar os top-N mais relevantes

### 4. Montar o pipeline de RAG completo
```python
# Pseudo-código do fluxo (você vai escrever de verdade nesta fase):
pergunta = "Qual a política de férias da empresa?"

trechos = vector_db.buscar(pergunta, top_n=3)        # BUSCAR
contexto = "\n".join(trechos)                         # MONTAR

prompt = f"""Responda usando APENAS o contexto abaixo.
Contexto:
{contexto}

Pergunta: {pergunta}"""

resposta = llm.perguntar(prompt)                      # RESPONDER
print(resposta)
```
- [ ] Conectar as peças: embeddings + vector db + LLM
- [ ] Instruir o modelo a responder **só** com base no contexto (reduz alucinação)
- [ ] Mostrar as **fontes** usadas na resposta

### 5. Frameworks que facilitam
- [ ] **LangChain** e/ou **LlamaIndex** — bibliotecas que já trazem as peças prontas
- [ ] Saber fazer "na mão" primeiro, depois usar o framework entendendo o que ele faz

### 6. Avaliar a qualidade
- [ ] Como saber se o RAG está respondendo bem
- [ ] Noções de avaliação: relevância dos trechos, fidelidade da resposta às fontes

---

## ✅ Checklist de domínio da Fase 4

- [ ] Entendo e sei gerar embeddings
- [ ] Sei quebrar documentos em chunks de forma sensata
- [ ] Sei inserir e buscar em um vector database (ex.: Chroma)
- [ ] Construí um pipeline de RAG ponta a ponta com meus próprios documentos
- [ ] Meu RAG cita as fontes e evita inventar
- [ ] Experimentei LangChain ou LlamaIndex
- [ ] Fiz o projeto "Chat com os seus PDFs" em [`projetos-praticos.md`](./projetos-praticos.md)

---

## 🎓 Recursos recomendados

- Documentação do **Chroma** (vector db amigável para iniciantes)
- Tutoriais de **LangChain** e **LlamaIndex** (ambos têm guias de "RAG em 5 minutos")
- Guia de RAG da Anthropic / cookbooks de exemplo

---

## ➡️ Próxima fase

[Fase 5 — Agentes](./fase-05-agentes.md) — fazer a IA **agir**, não só responder.
