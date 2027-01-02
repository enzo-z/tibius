# tibius

Transcrição de sessões de RPG de mesa de uma campanha em Exandria, com cada fala atribuída a quem falou e os termos do mundo grafados corretamente.

## Campanha e gravações

**Sessão**:
Um encontro numerado da campanha. Pode ter uma ou mais gravações.
_Avoid_: Episódio, jogo

**Gravação**:
Um arquivo de áudio ou vídeo de uma sessão. A minutagem é sempre relativa à gravação, nunca à sessão.
_Avoid_: Parte, vídeo, áudio

**Trecho**:
Um intervalo de uma gravação, definido por minutagem de início e fim.
_Avoid_: Corte, recorte, clipe

**Acervo**:
O conjunto das gravações de sessões passadas.
_Avoid_: Backlog, arquivo

**Arco**:
Um grupo de sessões consecutivas que compartilham lugar ou enredo, como Berleben.
_Avoid_: Capítulo, temporada

## Processamento

**Fila**:
As transcrições pedidas, processadas uma por vez na ordem em que estão. Pode ser pausada e retomada, e continua de onde parou depois de fechar a ferramenta.
_Avoid_: Lista de tarefas, lote

**Item**:
Uma entrada da fila: uma sessão, com uma ou mais gravações na ordem dela.
_Avoid_: Trabalho, tarefa, job

**Etapa**:
Um passo do processamento de uma gravação, como a extração do áudio ou a transcrição. Concluída, não é refeita na retomada.
_Avoid_: Fase, passo

## Quem fala

**Participante**:
Uma pessoa real presente numa sessão. O conjunto varia de uma sessão para outra, por faltas e convidados.
_Avoid_: Usuário, membro

**Participante habitual**:
Um participante que costuma estar nas sessões. Já vem marcado na presença, e quem falta é desmarcado e fica como ausente.
_Avoid_: Membro, jogador fixo

**Convidado**:
Um participante de uma sessão que não é habitual.
_Avoid_: Visitante, extra

**Mestre**:
O participante que narra e interpreta os NPCs. Também interpreta o personagem de um jogador ausente.
_Avoid_: DM, GM, narrador

**Jogador**:
Um participante que interpreta o próprio personagem.
_Avoid_: Player

**Personagem**:
Uma figura da ficção, seja de um jogador ou NPC. Nunca é sinônimo de participante.
_Avoid_: Char, PC

**NPC**:
Um personagem que não pertence a nenhum jogador.
_Avoid_: Figurante

**Voz**:
Um agrupamento de falas que soam como a mesma pessoa, ainda sem nome. Leva um número, como em "Voz 1", que só vale dentro do trecho transcrito: a Voz 1 de outro trecho, mesmo da mesma gravação, pode ser outra pessoa.
_Avoid_: Speaker, Falante 1

**Voz desconhecida**:
A marca de uma fala cuja voz não pôde ser identificada. Duas falas assim não são necessariamente da mesma pessoa.
_Avoid_: Voz 0, falante não identificado

**Falante**:
O participante a quem uma fala é atribuída. É sempre a pessoa; o personagem que ela interpreta aparece entre parênteses, como em "Mestre (Pumat Sol)".
_Avoid_: Speaker, locutor

**Presença**:
A lista de participantes de uma sessão. Determina quais personagens o Mestre pode ter assumido por ausência.
_Avoid_: Elenco, lista de falantes

**Assinatura de voz**:
O registro que permite reconhecer a voz de um participante em outras sessões. Só existe depois que o Enzo confirma a quem a voz pertence.
_Avoid_: Perfil, impressão vocal

**Palpite de personagem**:
A sugestão de qual personagem o Mestre interpreta numa fala. Quando incerto, leva interrogação, como em "Mestre (Pumat Sol?)".
_Avoid_: Detecção, identificação

## Texto

**Revisão**:
A etapa em que o Enzo confirma as vozes e, se quiser, resolve termos duvidosos e palpites de personagem.
_Avoid_: Edição, validação

**Publicação**:
A criação da nota de transcrição no vault, por decisão explícita do Enzo e só depois de confirmadas as vozes.
_Avoid_: Exportação, salvamento

**Conjunto golden**:
Os trechos corrigidos de ouvido pelo Enzo, usados como referência para medir a qualidade.
_Avoid_: Gabarito, dataset

**Transcrição**:
O registro fiel do que foi dito numa sessão, sem cortes nem reescrita, com os termos corrigidos.
_Avoid_: Resumo, ata

**Fala inaudível**:
Uma fala que se ouve na gravação mas que não pôde ser transcrita. Quando dura 2 segundos ou mais, aparece marcada na transcrição, para não se confundir com silêncio.
_Avoid_: Trecho inaudível, silêncio, lacuna

**Nota de sessão**:
A nota do Mestre sobre uma sessão, com preparação e cenas narradas. É distinta da transcrição e pertence só a ele.
_Avoid_: Transcrição, recap

## Termos do mundo

**Léxico**:
O conjunto de termos da campanha com suas grafias corretas.
_Avoid_: Dicionário, vocabulário

**Termo**:
Uma entrada do léxico: um personagem, lugar, facção, item ou conceito. Pode ter uma forma canônica em cada idioma, como "Alma de Cobalto" e "Cobalt Soul".
_Avoid_: Palavra, nome

**Forma canônica**:
A grafia correta de um termo num idioma. Quando o termo tem nota no vault, o título dela prevalece, menos sobre uma decisão registrada do Enzo. Duas notas com títulos que só se parecem, como "Ana" e "Anna", são dois termos. Caixa, hífen e palavras coladas no nome do arquivo, como em "ShadycreekRun", não viram grafia.
_Avoid_: Tradução, forma oficial

**Forma aceita**:
Outro nome correto de um termo, como a forma curta "Ludinus" para "Ludinus Da'leth". É reconhecida e fica como foi dita.
_Avoid_: Variante, sinônimo

**Variante**:
Uma grafia errada conhecida de um termo, como "Belkin" para "Belkian". O nome do mesmo termo em outro idioma não é variante.
_Avoid_: Sinônimo, alias

**Variante ambígua**:
Uma variante que também é palavra ou nome comum, como "Caio" para "Kairo". Nunca é corrigida sem olhar o contexto.
_Avoid_: Variante perigosa, falso positivo

**Correção**:
A troca de uma variante pela forma canônica no idioma em que a pessoa falou.
_Avoid_: Tradução, revisão

**Dúvida**:
Uma variante encontrada na transcrição e deixada como estava, com os termos que ela pode representar, por ser ambígua ou por servir a mais de um termo. É resolvida na revisão.
_Avoid_: Erro, pendência

**Divergência de grafia**:
Um mesmo nome escrito de formas diferentes em duas fontes do léxico, como "Siif Duthar" no título da nota e "Siff Duthar" na decisão do Enzo. Aparece numa lista com as origens, para o Enzo decidir.
_Avoid_: Conflito, duplicata
