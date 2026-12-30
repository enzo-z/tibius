# O conjunto golden fica fora do git

O golden contém áudio e texto de sessões reais. Versioná-lo enviaria ambos ao GitHub, contra a regra do ADR 0001. Por isso os arquivos moram em `tests/golden/`, ignorados pelo git, e o repositório versiona só um manifesto com a impressão digital de cada um, que acusa qualquer alteração.

## Consequências

- As métricas do golden só rodam na máquina do Enzo, nunca no CI.
- O git não recupera um golden perdido. O backup é responsabilidade do Enzo.
- Um clone ou worktree novo não traz os arquivos. A medição tem de falhar com mensagem clara quando eles faltam, e não passar em silêncio.
