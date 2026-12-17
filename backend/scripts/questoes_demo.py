"""10 questões fáceis para demonstração/teste. Cada uma traz a SOLUÇÃO DE REFERÊNCIA, que
tests/test_questoes_demo.py executa no sandbox real para garantir que os gabaritos estão corretos.

Casos: (entrada, saída esperada, é_exemplo). Exemplos aparecem para o aluno; os demais são ocultos.
"""

TUTORIAL = """\
Bem-vindo(a) à maratona! Esta é a **questão de aquecimento**: serve para você conhecer o sistema.

**Como resolver qualquer questão:**

1. Leia a entrada com `input()` — cada chamada lê **uma linha**.
2. Calcule a resposta.
3. Imprima com `print()` **exatamente** no formato pedido (espaços e pontuação contam; maiúsculas e minúsculas, não).
4. Clique em **▶ Executar** para rodar os **testes abertos** (os exemplos abaixo). É ilimitado e não gasta envio.
5. Quando os testes abertos derem *Accepted*, clique em **Enviar**. O juiz roda também os **testes fechados**: testes internos que você não vê. A questão só é aceita se passar em todos.

**A tarefa:** leia o nome de uma pessoa e cumprimente-a.

Dica — uma solução completa é:

```python
nome = input()
print(f"Ola, {nome}!")
```
"""

QUESTOES: list[dict] = [
    {
        "titulo": "Boas-vindas",
        "descricao": TUTORIAL,
        "formato_entrada": "Uma linha com um nome (pode ter espaços).",
        "formato_saida": "`Ola, NOME!` — sem acento em *Ola*.",
        "casos": [
            ("Ana\n", "Ola, Ana!\n", True),
            ("Maria\n", "Ola, Maria!\n", True),
            ("Joao Pedro\n", "Ola, Joao Pedro!\n", False),
            ("X\n", "Ola, X!\n", False),
            ("Python\n", "Ola, Python!\n", False),
        ],
        "solucao": 'nome = input().strip()\nprint(f"Ola, {nome}!")\n',
    },
    {
        "titulo": "Soma Simples",
        "descricao": "Leia dois inteiros A e B e imprima `SOMA = A+B`.",
        "formato_entrada": "Uma linha com dois inteiros A e B.",
        "formato_saida": "Uma linha no formato `SOMA = X`.",
        "casos": [
            ("30 10\n", "SOMA = 40\n", True),
            ("-30 10\n", "SOMA = -20\n", True),
            ("0 0\n", "SOMA = 0\n", False),
            ("1000000000 1000000000\n", "SOMA = 2000000000\n", False),
            ("-5 -7\n", "SOMA = -12\n", False),
        ],
        "solucao": 'a, b = map(int, input().split())\nprint(f"SOMA = {a + b}")\n',
    },
    {
        "titulo": "Dobro",
        "descricao": "Leia um inteiro **N** e imprima o **dobro** dele.",
        "formato_entrada": "Uma linha com um inteiro N.",
        "formato_saida": "Uma linha com o valor de 2 × N.",
        "casos": [
            ("4\n", "8\n", True),
            ("-7\n", "-14\n", True),
            ("0\n", "0\n", False),
            ("1000000\n", "2000000\n", False),
            ("123\n", "246\n", False),
        ],
        "solucao": "print(int(input()) * 2)\n",
    },
    {
        "titulo": "Par ou Ímpar",
        "descricao": "Leia um inteiro **N** e diga se ele é par ou ímpar.\n\nLembre: o operador `%` dá o resto da divisão.",
        "formato_entrada": "Uma linha com um inteiro N (pode ser negativo).",
        "formato_saida": "`PAR` ou `IMPAR` (sem acento).",
        "casos": [
            ("4\n", "PAR\n", True),
            ("7\n", "IMPAR\n", True),
            ("0\n", "PAR\n", False),
            ("-3\n", "IMPAR\n", False),
            ("1000001\n", "IMPAR\n", False),
            ("-10\n", "PAR\n", False),
        ],
        "solucao": 'n = int(input())\nprint("PAR" if n % 2 == 0 else "IMPAR")\n',
    },
    {
        "titulo": "Maior de Três",
        "descricao": "Leia três inteiros e imprima o **maior** deles.",
        "formato_entrada": "Uma linha com três inteiros separados por espaço.",
        "formato_saida": "`MAIOR = X`",
        "casos": [
            ("7 14 106\n", "MAIOR = 106\n", True),
            ("217 14 6\n", "MAIOR = 217\n", True),
            ("-5 -2 -9\n", "MAIOR = -2\n", False),
            ("5 5 5\n", "MAIOR = 5\n", False),
            ("0 100 50\n", "MAIOR = 100\n", False),
        ],
        "solucao": 'print(f"MAIOR = {max(map(int, input().split()))}")\n',
    },
    {
        "titulo": "Área do Retângulo",
        "descricao": 'Leia a **base** e a **altura** de um retângulo (números reais) e imprima a área com **duas** casas decimais.\n\nDica: `f"{valor:.2f}"` formata com 2 casas.',
        "formato_entrada": "Uma linha com dois números reais: base e altura.",
        "formato_saida": "`AREA = X` com duas casas decimais (sem acento em AREA).",
        "casos": [
            ("3 4\n", "AREA = 12.00\n", True),
            ("2.5 4.2\n", "AREA = 10.50\n", True),
            ("0 10\n", "AREA = 0.00\n", False),
            ("1.5 1.5\n", "AREA = 2.25\n", False),
            ("100 0.01\n", "AREA = 1.00\n", False),
        ],
        "solucao": 'b, h = map(float, input().split())\nprint(f"AREA = {b * h:.2f}")\n',
    },
    {
        "titulo": "Média e Situação",
        "descricao": "Leia as **três notas** de um aluno, calcule a média aritmética e diga se ele foi aprovado.\n\nO aluno é aprovado se a média for **maior ou igual a 6**.",
        "formato_entrada": "Uma linha com três números reais (as notas).",
        "formato_saida": "Duas linhas: `MEDIA = X` (uma casa decimal) e depois `APROVADO` ou `REPROVADO`.",
        "casos": [
            ("7 8 9\n", "MEDIA = 8.0\nAPROVADO\n", True),
            ("5 4 6\n", "MEDIA = 5.0\nREPROVADO\n", True),
            ("6 6 6\n", "MEDIA = 6.0\nAPROVADO\n", False),
            ("10 10 9.5\n", "MEDIA = 9.8\nAPROVADO\n", False),
            ("0 0 0\n", "MEDIA = 0.0\nREPROVADO\n", False),
        ],
        "solucao": (
            "notas = list(map(float, input().split()))\n"
            "media = sum(notas) / 3\n"
            'print(f"MEDIA = {media:.1f}")\n'
            'print("APROVADO" if media >= 6 else "REPROVADO")\n'
        ),
    },
    {
        "titulo": "Tabuada",
        "descricao": "Leia um inteiro **N** e imprima a tabuada de N, de 1 a 10.\n\nDica: use um laço `for i in range(1, 11):`.",
        "formato_entrada": "Uma linha com um inteiro N.",
        "formato_saida": "Dez linhas no formato `N x I = R`.",
        "casos": [
            ("5\n", "".join(f"5 x {i} = {5 * i}\n" for i in range(1, 11)), True),
            ("1\n", "".join(f"1 x {i} = {i}\n" for i in range(1, 11)), False),
            ("12\n", "".join(f"12 x {i} = {12 * i}\n" for i in range(1, 11)), False),
            ("-3\n", "".join(f"-3 x {i} = {-3 * i}\n" for i in range(1, 11)), False),
        ],
        "solucao": 'n = int(input())\nfor i in range(1, 11):\n    print(f"{n} x {i} = {n * i}")\n',
    },
    {
        "titulo": "Contagem Regressiva",
        "descricao": "Leia um inteiro **N** (1 ≤ N ≤ 100) e faça uma contagem regressiva de N até 1, uma linha por número. No final, imprima `FOGO!`.",
        "formato_entrada": "Uma linha com um inteiro N.",
        "formato_saida": "N linhas com os números (de N até 1) e, por último, `FOGO!`.",
        "casos": [
            ("3\n", "3\n2\n1\nFOGO!\n", True),
            ("1\n", "1\nFOGO!\n", False),
            ("10\n", "".join(f"{i}\n" for i in range(10, 0, -1)) + "FOGO!\n", False),
            ("5\n", "5\n4\n3\n2\n1\nFOGO!\n", False),
        ],
        "solucao": 'n = int(input())\nfor i in range(n, 0, -1):\n    print(i)\nprint("FOGO!")\n',
    },
    {
        "titulo": "Palavra Invertida",
        "descricao": "Leia uma linha de texto e imprima-a **de trás para frente**.\n\nDica: em Python, `texto[::-1]` inverte uma string.",
        "formato_entrada": "Uma linha de texto (pode ter espaços).",
        "formato_saida": "A mesma linha, invertida.",
        "casos": [
            ("python\n", "nohtyp\n", True),
            ("maratona\n", "anotaram\n", True),
            ("a\n", "a\n", False),
            ("arara\n", "arara\n", False),
            ("Ola Mundo\n", "odnuM alO\n", False),
        ],
        "solucao": "print(input()[::-1])\n",
    },
]


# Organização no banco de questões (todas as de demonstração são fáceis).
TEMAS_DEMO: dict[str, list[str]] = {
    "Boas-vindas": ["entrada e saída", "strings"],
    "Soma Simples": ["entrada e saída", "aritmética"],
    "Dobro": ["aritmética"],
    "Par ou Ímpar": ["condicionais", "aritmética"],
    "Maior de Três": ["condicionais"],
    "Área do Retângulo": ["aritmética", "números reais"],
    "Média e Situação": ["condicionais", "números reais"],
    "Tabuada": ["laços"],
    "Contagem Regressiva": ["laços"],
    "Palavra Invertida": ["strings"],
}
