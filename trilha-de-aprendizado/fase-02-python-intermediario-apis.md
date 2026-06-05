# Fase 2 — Python intermediário + APIs

> 🎯 **Meta da fase:** organizar projetos como gente grande, manipular dados e
> conversar com a internet via **APIs** — a porta de entrada para usar IA por código.

A Fase 1 te deu a lógica. A Fase 2 te dá as ferramentas profissionais.

---

## 📚 O que você vai aprender

### 1. Ambientes virtuais e pacotes
Programas de verdade usam **bibliotecas** (código pronto de outras pessoas).
```bash
python -m venv venv          # cria um ambiente isolado
pip install requests          # instala uma biblioteca
```
- [ ] Criar e ativar um **ambiente virtual** (`venv`)
- [ ] Instalar pacotes com `pip`
- [ ] Entender o arquivo `requirements.txt`

### 2. Trabalhar com arquivos
- [ ] Ler e escrever arquivos de texto (`open`, `with`)
- [ ] Manipular **JSON** (o formato universal de dados na web):
```python
import json
dados = {"nome": "Jess", "skills": ["python"]}
texto = json.dumps(dados)      # dicionário -> texto JSON
de_volta = json.loads(texto)   # texto JSON -> dicionário
```
> 💡 JSON é **o** formato que as IAs e APIs usam para conversar. Domine bem.

### 3. Programação orientada a objetos (POO) — o básico
Você já criou um arquivo `classe1.py`. Agora aprenda o que é uma **classe** de verdade:
```python
class Pessoa:
    def __init__(self, nome):
        self.nome = nome
    def cumprimentar(self):
        return f"Oi, sou {self.nome}"

jess = Pessoa("Jess")
print(jess.cumprimentar())
```
- [ ] Classes, objetos, `__init__`, `self`, métodos
- [ ] Por que isso importa: bibliotecas de IA são todas baseadas em classes

### 4. APIs — conversar com outros sistemas
Uma **API** é a forma de um programa pedir dados a outro pela internet.
```python
import requests
resposta = requests.get("https://api.exemplo.com/dados")
print(resposta.json())
```
- [ ] O que é uma API e o que são requisições `GET` / `POST`
- [ ] Usar a biblioteca **`requests`**
- [ ] Ler respostas em JSON
- [ ] Entender **chaves de API** (API keys) e por que são secretas

> 🔑 **IMPORTANTE:** usar IA por código = chamar a **API** de um LLM (Claude, etc).
> Esta fase é literalmente o pré-requisito direto da Fase 3.

### 5. Boas práticas de projeto
- [ ] Organizar código em vários arquivos/módulos (`import`)
- [ ] Variáveis de ambiente e o arquivo `.env` (para guardar segredos como API keys)
- [ ] O básico de **Git e GitHub** (você já está usando este repositório! 🎉)

---

## ✅ Checklist de domínio da Fase 2

- [ ] Sei criar um `venv` e instalar pacotes
- [ ] Sei ler/escrever arquivos e manipular JSON
- [ ] Entendo classes e objetos
- [ ] Sei fazer uma requisição a uma API com `requests` e ler o JSON
- [ ] Sei guardar uma API key em segurança com `.env`
- [ ] Sei fazer commit e push no Git
- [ ] Fiz os projetos da Fase 2

---

## 🎓 Recursos recomendados

- **`requests`** — documentação oficial (tem exemplos simples)
- Qualquer API pública gratuita para treinar (ex.: PokéAPI, ViaCEP para CEPs)
- Curso de Git/GitHub básico (freeCodeCamp ou o próprio guia do GitHub)

---

## ➡️ Próxima fase

[Fase 3 — Fundamentos de IA e LLMs](./fase-03-ia-llms-fundamentos.md) — aqui começa a IA de verdade.
