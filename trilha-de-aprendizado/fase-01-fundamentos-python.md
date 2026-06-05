# Fase 1 — Fundamentos de Python

> 🎯 **Meta da fase:** sair do `print("Hello World")` e conseguir escrever programas
> com lógica, repetição, funções e organização de dados.

Esta é a base de tudo. **Não pule.** Toda IA, todo RAG, todo agente é, no fundo,
código Python bem escrito. Se a base for sólida, o resto fica fácil.

---

## 📚 O que você vai aprender (em ordem)

### 1. Tipos de dados e variáveis
Você já viu variáveis (`idade = 25`). Agora entenda os **tipos**:
```python
nome = "Jess"        # str  -> texto
idade = 25           # int  -> número inteiro
altura = 1.65        # float -> número com vírgula
estuda = True        # bool -> verdadeiro/falso
```
- [ ] Entender `str`, `int`, `float`, `bool`
- [ ] Saber converter entre eles: `int("25")`, `str(25)`

### 2. Entrada e saída
```python
nome = input("Qual seu nome? ")
print(f"Olá, {nome}!")   # f-string: junta texto com variável
```
- [ ] Usar `input()` para receber dados do usuário
- [ ] Dominar **f-strings** (`f"..."`) — você vai usar o tempo todo

### 3. Operadores e condições (a "tomada de decisão")
```python
idade = 18
if idade >= 18:
    print("Maior de idade")
else:
    print("Menor de idade")
```
- [ ] `if`, `elif`, `else`
- [ ] Comparações: `==`, `!=`, `>`, `<`, `>=`, `<=`
- [ ] Lógica: `and`, `or`, `not`

### 4. Estruturas de dados (guardar muitas coisas)
```python
frutas = ["maçã", "banana", "uva"]        # lista
pessoa = {"nome": "Jess", "idade": 25}     # dicionário (chave: valor)
```
- [ ] **Listas** — coleção ordenada de itens
- [ ] **Dicionários** — pares chave/valor (essencial para IA depois!)
- [ ] **Tuplas** e **sets** (o básico)

### 5. Repetição (loops)
```python
for fruta in frutas:
    print(fruta)

contador = 0
while contador < 3:
    print(contador)
    contador += 1
```
- [ ] `for` (repetir sobre uma lista)
- [ ] `while` (repetir enquanto uma condição for verdadeira)
- [ ] `range()`

### 6. Funções (empacotar lógica para reusar)
```python
def saudacao(nome):
    return f"Olá, {nome}!"

print(saudacao("Jess"))
```
- [ ] Criar funções com `def`
- [ ] Parâmetros e `return`
- [ ] Por que funções deixam o código organizado

### 7. Tratamento de erros
```python
try:
    numero = int(input("Digite um número: "))
except ValueError:
    print("Isso não é um número!")
```
- [ ] `try` / `except` — **isso é a semente do "fallback"!**

> 💡 Repara: o `try/except` é o embrião da ideia de *fallback* do anúncio.
> "Tenta isso; se der erro, faz aquilo." Você já está mais perto do que imagina.

---

## ✅ Checklist de domínio da Fase 1

- [ ] Sei criar variáveis dos 4 tipos básicos e converter entre eles
- [ ] Sei usar `if/elif/else` com operadores lógicos
- [ ] Sei criar e percorrer listas e dicionários
- [ ] Sei usar `for` e `while`
- [ ] Sei escrever funções com parâmetros e `return`
- [ ] Sei tratar erros com `try/except`
- [ ] Fiz os projetos da Fase 1 em [`projetos-praticos.md`](./projetos-praticos.md)

---

## 🎓 Recursos recomendados (gratuitos)

- **Python para Zumbis** (curso clássico em português, gratuito)
- **freeCodeCamp** — "Python for Beginners" (YouTube, com legendas)
- **Documentação oficial** + o tutorial do Python (em pt-br)
- **Exercícios:** exercism.org, ou peça exercícios aqui pra mim 😉

---

## ➡️ Próxima fase

Quando marcar todos os itens acima, siga para a
[Fase 2 — Python intermediário + APIs](./fase-02-python-intermediario-apis.md).
