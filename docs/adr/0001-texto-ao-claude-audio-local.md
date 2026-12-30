# O texto pode ir ao Claude; o áudio nunca sai da máquina

A ferramenta nasceu com a regra de que nada sairia da máquina. Reconhecer qual NPC o Mestre interpreta exige entender a conversa, então o Enzo aceitou enviar o texto da sessão ao Claude, em quem confia, inclusive as conversas fora do jogo. Áudio e assinaturas de voz continuam só locais.

O acesso é pela assinatura já paga. API cobrada por uso está descartada, porque o Enzo não quer custo além do plano.

## Opções consideradas

- **LLM local desde o início**: preserva a regra original, mas disputa a GPU de 8 GB com a transcrição. Fica como alternativa se o Claude falhar em custo, velocidade ou qualidade, ou se a assinatura não puder ser usada.
- **API paga por uso**: descartada pelo custo adicional.
- **Sem LLM**: não reconhece o NPC. Continua disponível como opção em cada transcrição.

## Consequências

- O LLM só sugere o personagem interpretado e escolhe entre termos existentes no léxico. Ele nunca reescreve falas, e toda troca é relatada.
- A transcrição tem de terminar mesmo quando o LLM falha ou está desligado.
- Enviar texto a qualquer outro serviço exige nova decisão do Enzo.
