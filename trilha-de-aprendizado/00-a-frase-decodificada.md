# Fase 0 — A frase do anúncio, decodificada

Antes de aprender a *fazer*, vamos entender o que a frase **quer dizer**. Quando
você entende as palavras, o medo some e vira um mapa.

A frase era:

> *"Como você arquitetaria um sistema **RAG** em **produção** com **múltiplos
> agentes**, **controle de custo por token** e **fallback** quando o modelo
> principal cai?"*

Vamos por partes — em português de gente normal.

---

## 🧠 Primeiro: o que é um "modelo" / LLM?

Um **LLM** (Large Language Model — "Grande Modelo de Linguagem") é o cérebro por
trás de ferramentas como o ChatGPT e o Claude. É um programa gigante que aprendeu
a prever e gerar texto. Você manda uma pergunta, ele devolve uma resposta.

No seu código, conversar com um LLM vai ser parecido com isso (você aprende na Fase 3):

```python
resposta = modelo.perguntar("Qual a capital da França?")
print(resposta)  # -> "Paris"
```

Guarde essa ideia: **tudo gira em torno de mandar texto para um modelo e receber texto de volta.**

---

## 📖 RAG — "Retrieval-Augmented Generation"

Tradução: **Geração Aumentada por Recuperação.**

O problema que ele resolve: um LLM sozinho só sabe o que aprendeu no treino. Ele
**não conhece os SEUS documentos** (o manual da sua empresa, seus PDFs, suas notas).

RAG é a técnica de, antes de perguntar ao modelo, **buscar** os trechos relevantes
nos seus documentos e **entregar junto** com a pergunta. Tipo dar uma "cola" para o
modelo responder com base na sua informação.

> 🍳 **Analogia:** é a diferença entre um cozinheiro respondendo de cabeça
> ("acho que leva 200g de farinha") e o mesmo cozinheiro **com a receita na mão**.
> RAG é entregar a receita certa antes de perguntar.

➡️ Você constrói isso na **Fase 4**.

---

## 🏭 "Em produção"

**Produção** = o sistema rodando **de verdade, para usuários reais**, num servidor
na internet, 24 horas por dia — e não só no seu computador para você testar.

A diferença entre "funciona na minha máquina" e "funciona em produção" é enorme:
em produção precisa aguentar muita gente, não pode cair, precisa ser seguro e barato.

➡️ Você aprende isso na **Fase 6**.

---

## 🤖 "Múltiplos agentes"

Um **agente** é um LLM que, além de responder, consegue **agir**: usar ferramentas,
buscar na web, consultar um banco de dados, chamar outra função, tomar decisões em etapas.

**Múltiplos agentes** = vários desses trabalhando juntos, cada um especializado.

> 🏢 **Analogia:** um escritório. Um agente "pesquisador" busca a informação, um
> agente "redator" escreve, um agente "revisor" confere. Eles se coordenam para
> entregar um resultado melhor do que um só faria.

➡️ Você constrói isso na **Fase 5**.

---

## 💰 "Controle de custo por token"

Cada palavra que você manda e recebe de um LLM é cobrada. A unidade de cobrança é o
**token** (um pedaço de palavra — mais ou menos ¾ de uma palavra em inglês).

Mais texto = mais tokens = mais dinheiro. Em produção, com milhares de usuários,
isso vira uma conta importante. **Controle de custo por token** é o conjunto de
técnicas para gastar menos: medir, limitar, usar modelos mais baratos quando dá, etc.

> 🚕 **Analogia:** é o taxímetro. Você quer chegar no destino gastando o mínimo,
> sem dar voltas desnecessárias.

➡️ Você entende tokens na **Fase 3** e controla custo na **Fase 6**.

---

## 🪂 "Fallback quando o modelo principal cai"

**Fallback** = plano B automático.

Às vezes o modelo principal (digamos, o mais potente) fica **indisponível** ou dá
erro. Um sistema profissional não pode simplesmente parar. O fallback é: *"se o
modelo principal falhar, troca automaticamente por outro modelo e continua atendendo."*

> 🔦 **Analogia:** o gerador de energia de um hospital. Faltou luz da rua? O gerador
> liga sozinho e ninguém percebe. O atendimento não para.

➡️ Você implementa isso na **Fase 6**.

---

## ✅ Resumindo a frase em uma linha

> "Como você montaria um sistema que **responde com base nos documentos da empresa**
> (RAG), **rodando de verdade na internet** (produção), com **vários assistentes
> especializados** (múltiplos agentes), **gastando o mínimo possível** (custo por
> token) e que **nunca para, mesmo se o modelo principal falhar** (fallback)?"

Viu? Não é mágica. São **5 habilidades** que você vai construir uma de cada vez.

---

## 📌 Sua única tarefa na Fase 0

- [ ] Ler este arquivo até entender a frase com suas próprias palavras
- [ ] Tentar explicar para alguém (ou pra você mesma, em voz alta) o que é RAG e o que é fallback
- [ ] Seguir para a [Fase 1 — Fundamentos de Python](./fase-01-fundamentos-python.md)

Quando conseguir explicar a frase sem olhar, você já passou da fase que o anúncio
quis te assustar. 😉
