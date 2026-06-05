# Fase 6 — Produção: custo, fallback e o resto da frase

> 🎯 **Meta da fase:** subir seu sistema para rodar de verdade na internet, com
> **controle de custo**, **fallback** e **monitoramento**. Aqui você fecha a frase
> inteira do anúncio.

Esta é a fase que separa "fiz um projetinho" de "construí um sistema profissional".

---

## 📚 O que você vai aprender

### 1. Transformar seu código em um serviço (API)
- [ ] Criar uma **API web** com **FastAPI** (o padrão da indústria em Python para IA)
- [ ] Endpoints, requisições e respostas
- [ ] Validação de dados de entrada (Pydantic)

### 2. "Em produção" — colocar no ar
- [ ] **Variáveis de ambiente** e segredos em produção (nunca expor API keys)
- [ ] **Docker** — empacotar o app para rodar em qualquer lugar
- [ ] Fazer **deploy** num serviço de nuvem (Render, Railway, AWS, etc.)
- [ ] Noções de **escalabilidade** (aguentar muitos usuários ao mesmo tempo)

### 3. ⭐ Controle de custo por token (em produção)
A parte do anúncio, agora completa:
- [ ] **Medir** tokens e custo de cada requisição e somar por usuário/dia
- [ ] **Limites** (rate limiting) por usuário para evitar gastos absurdos
- [ ] **Cache** — guardar respostas repetidas para não pagar duas vezes
- [ ] **Roteamento por custo**: usar um modelo **barato** para tarefas simples e o
      **caro** só quando necessário
- [ ] **Prompt caching** — reaproveitar partes fixas do prompt para pagar menos
- [ ] Dashboards de custo para acompanhar o gasto

```python
# Ideia central do controle de custo:
if tarefa_e_simples(pergunta):
    modelo = "modelo-barato"   # ex.: Haiku
else:
    modelo = "modelo-potente"  # ex.: Opus
```

### 4. ⭐ Fallback (quando o modelo principal cai)
A última parte do anúncio:
- [ ] Detectar quando o modelo principal **falha** (erro, timeout, indisponível)
- [ ] **Trocar automaticamente** para um modelo reserva e continuar atendendo
- [ ] **Retry com backoff** — tentar de novo esperando um pouco mais a cada vez
- [ ] Múltiplos provedores como reserva (ex.: cai um, usa outro)

```python
# A essência do fallback (lembra do try/except da Fase 1?):
modelos = ["modelo-principal", "modelo-reserva-1", "modelo-reserva-2"]
for modelo in modelos:
    try:
        return chamar(modelo, prompt)   # deu certo? retorna e para
    except ModeloIndisponivel:
        continue                        # falhou? tenta o próximo
raise Exception("Todos os modelos falharam")
```
> 🪂 **Olha que lindo:** o `try/except` que você aprendeu lá na **Fase 1** é
> *exatamente* a base do fallback que o anúncio usou para te impressionar. Você
> fechou o círculo.

### 5. Observabilidade e monitoramento
- [ ] **Logs** — registrar o que acontece
- [ ] **Métricas** — latência, erros, custo, uso
- [ ] **Tracing de LLM** — ferramentas como LangSmith/Langfuse para ver o que cada
      agente fez e quanto custou
- [ ] Alertas quando algo dá errado

### 6. Qualidade e segurança
- [ ] **Testes automatizados** do seu sistema
- [ ] **Avaliação contínua** da qualidade das respostas (evals)
- [ ] Proteção contra **prompt injection** (usuário tentando burlar seu sistema)
- [ ] Privacidade e tratamento de dados sensíveis

---

## ✅ Checklist de domínio da Fase 6

- [ ] Transformei meu sistema numa API com FastAPI
- [ ] Empacotei com Docker e fiz deploy na nuvem
- [ ] Meço e limito custo por token, com cache e roteamento por modelo
- [ ] Implementei fallback automático entre modelos com retry
- [ ] Tenho logs, métricas e tracing do meu sistema
- [ ] Tenho testes e cuidados básicos de segurança
- [ ] Fiz o projeto final em [`projetos-praticos.md`](./projetos-praticos.md)

---

## 🏆 Ao terminar esta fase

Você consegue olhar para a frase do anúncio:

> *"Como você arquitetaria um sistema RAG em produção com múltiplos agentes,
> controle de custo por token e fallback quando o modelo principal cai?"*

...e **responder cada pedaço com um projeto seu na mão.** Não porque decorou —
porque construiu. Esse é o nível profissional que o anúncio vendia. E você chegou
nele pela trilha, não pelo atalho.

---

## 🎓 Recursos recomendados

- Documentação do **FastAPI** (excelente e didática)
- Guias de **Docker para iniciantes**
- **Langfuse** / **LangSmith** para observabilidade de LLM
- Guias de **deploy** do serviço de nuvem que você escolher
