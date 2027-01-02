---
name: revisar-tela
description: Revisa uma tela web pronta do tibius, usando-a no navegador e lendo o código, e devolve os defeitos confirmados por gravidade. Use quando um ticket ou PR criar ou mudar uma tela da página, ou quando o Enzo pedir para revisar layout, tamanhos de janela ou comportamento da página.
---

# Revisar tela

Ache o que atrapalha o Enzo ao usar a tela. A revisão só lê: não altere arquivos do repo nem publique nada. O que não for reproduzido na tela nem apontado no código não é achado.

## Preparar

1. Leia o ticket ou o diff e anote o que a tela deve permitir fazer.
2. Abra a demonstração, com motores simulados e dados inventados. Nunca use gravações, nomes ou o vault reais.

   `uv run python tests/demo_page.py --cenario cheia --porta 8765 --segundos 25`

   Espere a linha "Página aberta em", que no cenário `cheia` pode levar mais de um minuto. Os outros cenários são `vazia` e `primeiro-uso`; `--segundos` muda a duração de cada transcrição. Se a demonstração não chega à tela a revisar, diga isso no relato.
3. Faça o caminho principal inteiro uma vez, com cliques e digitação de verdade. Estado criado por script não conta como uso.

## Usar a tela

Passe por todos os itens. Marque cada um como passou, falhou, não se aplica ou não conferido.

**Tamanhos.** Tela cheia (1920 × 1080), meia tela (960 × 1080) e meia tela estreita (768 × 1080), e uma janela baixa (960 × 500). Em cada uma, no topo e com a página rolada:
- nada cortado, sobreposto ou com rolagem horizontal;
- a ação principal aparece sem caçar;
- o mesmo ao mudar o tamanho com a tela aberta, com menu e diálogo abertos;
- o mesmo com zoom de 200%, que a página não pode bloquear. O navegador embutido não tem zoom: use metade da largura e da altura (960 × 540 e 480 × 540).

**Conteúdo.** Vazio, cheio, nome muito longo sem espaços, item com falha e mensagem de erro comprida.

**Foco e teclado.**
- O caminho principal funciona só com Tab, Shift+Tab, Enter, Espaço e Esc.
- O foco está sempre visível, sem ficar atrás de menu ou aviso nem fora da área rolada.
- Depois de remover, cancelar ou fechar algo, o foco fica perto de onde estava.
- A atualização automática da tela não rouba o foco, não o leva para longe e não apaga o que está sendo digitado.

**Campos e erros.**
- Texto digitado e não confirmado não some em silêncio ao avançar.
- O erro aparece perto do campo e diz como resolver.
- O erro some depois de corrigido, e não antes.

**Interrupções.**
- Dois cliques rápidos fazem a ação uma vez só, inclusive em listas em que a linha seguinte sobe para baixo do cursor.
- Recarregar no meio não perde trabalho sem aviso. O navegador embutido recarrega sem mostrar o aviso: confira se a página cancela o `beforeunload`.
- Voltar com um envio em andamento não duplica nem perde o envio. A demonstração responde na hora: atrase a resposta por script.
- Com o servidor encerrado, a tela avisa; com ele de volta, ela volta a funcionar sem perder o que estava preenchido. A fila da demonstração é temporária e não volta; isso não é defeito.

**Aparência.** Temas claro e escuro, com contraste de pelo menos 4,5:1 no texto comum e 3:1 no texto grande. Meça o que parecer fraco.

**Console.** Nenhum erro de script, e nenhuma falha além das que você provocou de propósito.

## Ler o código

Confira o código da tela contra [lista-vercel.md](lista-vercel.md). Ela cobre o que o uso não mostra, como rótulos e anúncios para leitor de tela. Aqui a página é HTML, CSS e JavaScript próprios, em pt-BR: leia os nomes de React e Tailwind como o equivalente em CSS e HTML.

Não são defeito nesta página:

- título focado por código sem contorno;
- falta de skip link, quando a troca de tela já leva o foco ao título;
- botão nativo sem tratador de teclado próprio;
- texto de espera no lugar de um spinner;
- nome de estado da fila sem "…";
- duração escrita em HH:MM:SS sem `Intl`;
- "Continuar" como botão entre perguntas.

## Relatar

Liste os defeitos por gravidade:

- **alta:** perde ou duplica trabalho, ou impede o caminho principal;
- **média:** confunde ou obriga a contornar;
- **baixa:** incomoda, mas não atrapalha.

Cada defeito leva `arquivo:linha`, os passos que o reproduzem, o que aconteceu e o que deveria acontecer. Separe os que foram vistos na tela dos que vêm só do código.

Termine com os itens que não foi possível conferir e o motivo. Encerre só o servidor e as abas que você abriu e restaure o tamanho da janela. Encerrar sem Ctrl+C deixa uma pasta `tibius-demo-*` no Temp: apague só a sua.
