# Conflitos entre os dicionários antigos

Lista para o Enzo decidir. Nada aqui bloqueia a transcrição: enquanto não houver decisão, vale a coluna "Por enquanto".

Para registrar uma decisão, edite o termo em `src/tibius/data/lexicon.json` e mova a linha para "Já decididos". Nenhuma transcrição é refeita, só a correção.

- **Grafia certa:** mude `forms` e ponha `"enzo"` em `sources` do termo. A marca vale pelo termo inteiro: protege também a forma do outro idioma e as variantes que já estão nele.
- **Nome que deve ser trocado:** tire-o de `accepted` e ponha-o em `variants`, com `"enzo"` em `sources` da própria variante. É essa a origem que aparece no relatório de trocas; a do termo não aparece. Se a decisão muda a grafia certa, ponha `"enzo"` também nas variantes que já existem.
- **Nome que deve ficar como foi dito:** ponha-o em `accepted` e tire-o de `variants`, se estiver lá.
- **Nome que também é fala comum:** deixe-o em `variants` com `"ambiguous": true` e com `"enzo"` em `sources` da variante. Ele não é trocado e entra nas dúvidas.

Sem a marca `"enzo"`, o título de uma nota do vault prevalece sobre a decisão.

Um erro no arquivo, como um nome nos dois lugares, é avisado antes de qualquer trabalho.

Dicionários: **campanha** é `transcriber/dicionarios_campanha`; **wildemount A** é `tibius-main/dicionario_wildemount`; **wildemount B** é `transcriber/dicionario_wildemount`. Os dois `dicionario_dnd` não divergem entre si.

## Divergências com as notas do vault

Os títulos das notas de `Characters` e `Lore` são relidos a cada transcrição, e o comando lista no fim os que divergem das outras fontes. Esta página não repete essa lista. Enquanto não houver decisão:

- **Muda só acento, sinal, letra dobrada ou "m" e "n" no fim de uma palavra:** é o mesmo nome, e vale o título, menos sobre uma decisão do Enzo. Vale também para o nome entre parênteses, quando escreve errado uma forma que o Enzo decidiu. Números, como em "Otto I" e "Otto II", são nomes diferentes. Se um dicionário já tinha o título como erro, as duas grafias ficam como foram ditas.
- **Duas notas com títulos parecidos:** são dois termos, e cada nome fica como foi dito, mesmo que só mude o acento ou o artigo, como em "Ana" e "Anna" ou "O Regente" e "A Regente". Só não é assim quando um dos títulos é erro de uma forma que o Enzo decidiu: aí vale a decisão.
- **O título parece um nome que o Enzo mandou trocar:** só é esse nome se estiver escrito igual, ou mudando só caixa, espaço, hífen e "_". "Killian" vira "Cillian", mas "Kilian" pode ser outra pessoa: é um termo próprio e fica como foi dito.
- **Muda só hífen, "_" ou palavras coladas:** é mania de nome de arquivo, e vale o léxico. Se só a caixa muda, também vale o léxico, e nem é listado.
- **Muda uma letra:** podem ser duas pessoas, como "Lillian Seelie" e "Cillian Seelie". Cada nome fica como foi dito.
- **Há no título uma palavra que o Enzo já decidiu trocar:** a decisão vale dentro dele. "Família Zentorin" vira "Família Zentarin".
- **Há no título um nome em dúvida, como "Caio":** ele só fica em dúvida sozinho. "Caio Torto" fica como no título.

Para decidir cada uma:

- **O título está errado:** renomeie a nota no Obsidian. Para manter o nome do arquivo, ponha o título em `variants` do termo certo, com `"enzo"` em `sources` da variante. Ele passa a ser trocado, e a divergência continua na lista.
- **O título está certo:** mude `forms` do termo para a grafia do título.
- **São coisas diferentes:** crie no arquivo um termo com o título da nota e tire o título de `variants`, se estiver lá.
- **A nota não é um termo:** acrescente uma linha em `src/tibius/data/notas-fora-do-lexico.txt`. O próprio arquivo explica o formato.

## Para decidir

### O mesmo nome com valores diferentes

| Nome | O que cada dicionário diz | Por enquanto |
|---|---|---|
| `The Traveler` | wildemount A: `The Traveler`; wildemount B: `the Traveler`; campanha: `o Viajante` | "The Traveler" em inglês e "o Viajante" em português. As duas grafias do artigo são aceitas |
| `Luxon beacon` | wildemount A: `Luxon beacon`; wildemount B e campanha: `Luxon Beacon` | "Luxon Beacon". A outra grafia é aceita e não é trocada |
| `Beacon` | wildemount A: `beacon`; wildemount B: `Beacon` | "Beacon". A outra grafia é aceita e não é trocada |

### O mesmo termo com nomes diferentes

| Nomes | Onde | Por enquanto |
|---|---|---|
| `Da'leysen` e `da'leysen` | wildemount A; wildemount B | "Da'leysen". A outra é aceita |
| `The Myriad` e `Myriad` | wildemount A; wildemount B | "Myriad" em inglês. A outra é aceita |
| `The Revelry` e `Revelry` | wildemount A; wildemount B e campanha | "Revelry" em inglês. A outra é aceita |

"Aceita" quer dizer que o nome é reconhecido e fica como foi dito.

### Formas curtas que antes eram expandidas

Agora ficam como foram ditas, porque a transcrição não acrescenta palavras.

| Forma curta | Virava | Dicionário |
|---|---|---|
| `Ludinus` | `Ludinus Da'leth` | wildemount A |
| `Tibius` | `Tibius Mish` | campanha |
| `Soltryce` | `Soltryce Academy` | campanha |
| `Shadycreek` | `Shadycreek Run` | campanha |
| `Bright Queen Leylas` | `Bright Queen Leylas Kryn` | wildemount A |

### Artigo, plural e adaptação ao português

Também são aceitos e ficam como foram ditos.

| Nomes aceitos | Forma canônica | Dicionário |
|---|---|---|
| `o Gentleman`, `The Gentleman` | `Gentleman` | campanha; wildemount A |
| `Traveler`, `the Traveler` | `The Traveler` | wildemount B |
| `The Ruby of the Sea`, `the Ruby of the Sea` | `Ruby of the Sea` | wildemount B |
| `The Luxon`, `the Luxon` | `Luxon` | wildemount B |
| `The Mighty Nein`, `the Mighty Nein` | `Mighty Nein` | wildemount B |
| `The Nonagon`, `the Nonagon` | `Nonagon` | wildemount B |
| `The Somnovem`, `the Somnovem` | `Somnovem` | wildemount B |
| `The Beacon`, `the Beacon` | `Beacon` | wildemount B |
| `The Calamity` | `Calamity` | campanha |
| `Luxon beacons` | `Luxon Beacon` | wildemount A |
| `Volstruckers` | `Volstrucker` | wildemount B |
| `Charmado` | `Charmed` | os dois `dicionario_dnd` |
| `Grapplado` | `Grappled` | os dois `dicionario_dnd` |
| `Dexteridade` | `Dexterity` | os dois `dicionario_dnd` |
| `Polimorfe` | `Polymorph` | os dois `dicionario_dnd` |

### Outros pontos encontrados

- Seis formas em português só existiam sem acento e viravam a forma em inglês. Por enquanto, ganham o acento e continuam em português: `Bônus Ação`, `Exaustão`, `Caído`, `Inteligência`, `Anão` e `Divergência`.
- `Rei` virava `Raei` (wildemount A). Foi descartado; ver `lexico-descartes.md`.

## Já decididos

A spec manda manter o idioma falado, então pares que só traduzem viraram as duas formas do mesmo termo. Nenhuma é trocada pela outra.

| Nome | wildemount A ou B | campanha |
|---|---|---|
| `Age of Arcanum` | `Age of Arcanum` | `Era do Arcanismo` |
| `Cerberus Assembly` | `Cerberus Assembly` | `Assembleia Cerberus` |
| `Cobalt Soul` | `Cobalt Soul` | `Alma de Cobalto` |
| `Divine Gate` | `Divine Gate` | `Portão Divino` |
| `Dwendalian Empire` | `Dwendalian Empire` | `Império Dwendaliano` |
| `Greying Wildlands` | `Greying Wildlands` | `Terras Selvagens Cinzentas` |
| `Port Damali` | `Port Damali` | `Porto Damali` |
| `Raven Queen` | `Raven Queen` | `Rainha dos Corvos` |
| `Revelry` | `Revelry` | `Revelia` |
| `Righteous Brand` | `Righteous Brand` | `Marca Justa` |

Grafias decididas pelo Enzo na spec:

- "Zentarin" é a forma canônica. O dicionário da campanha se contradizia: `Laxus Zentarin`, mas `Odo Zentorin`.
- "Siff Duthar" é a forma canônica. O dicionário da campanha já concordava, então as trocas citam as duas origens.

### Decididos pelo Enzo em 2027-01-01

Pela página "Decisões do léxico". As outras variantes da lista foram confirmadas como estavam.

| Nomes | Onde | Decisão |
|---|---|---|
| `Cobalt Reserve` e `Cobalt Soul` | wildemount A; wildemount B trocava a primeira pela segunda | São coisas diferentes |
| `Cobalt Reserva` | wildemount B: `Cobalt Soul` | É trocada por "Cobalt Reserve" |
| `Merrow's Valley` e `Marrow Valley` | campanha; wildemount A e B | Sempre "Merrow's Valley", o nome da pasta no vault |
| `Beacon de Luxon`, `Baliza de Luxon` e `Luxon Beacon` | campanha, que trocava as duas primeiras pela última | Sempre "Beacon de Luxon" em português e "Luxon Beacon" em inglês |
| `Clovis Concord` e `Clovian Concordance` | wildemount A e B; campanha | Sempre "Clovis Concord" em inglês |
| `Costa Selvagem` e `Costa Menagerie` | campanha; wildemount A | Sempre "Costa Selvagem" em português |
| `Iothia Moorlands` e `Iothia Moorland` | wildemount B; campanha | Sempre "Iothia Moorlands" |
| `Antiga Toca Lamacenta` e `Antiga Toca Lamaçenta` | campanha só tinha a segunda | Sempre "Antiga Toca Lamacenta" |
| `Starosta Wyatt Fedar`, `Starosta Fedar` e `Wyatt Fedar` | campanha | "Starosta Fedar" vira o nome completo. "Wyatt Fedar" fica como foi dito |
| `Tyffial Wase` e `Tyffial` | nenhum; está só no vault | Entra no léxico. Cada um fica como foi dito |
| `Tifani`, `Tibius Mish`, `Tiefling` e `Tyffial Wase` | campanha, que trocava a primeira pela segunda | "Tifani" fica em dúvida entre os três |
| `Claret Order` e `Claret Orders` | campanha; wildemount B | São a mesma coisa. Cada uma fica como foi dita |
| `Raven Queen`, `Rainha dos Corvos` e `Matron of Ravens` | campanha; wildemount A | Cada um fica como foi dito |
| `Oceano Astral` e `Plano Astral` | campanha, que trocava a segunda pela primeira | Cada um fica como foi dito |
| `Order of the Cobalt Soul`, `Cobalt Sanctuary` e `Cobalt Soul` | wildemount B, que trocava a segunda pela última | Cada um fica como foi dito |

**Trocadas direto, mesmo sendo também fala ou nome comum:** "Cairo", "Samoura", "Killian", "Clive Bins", "Clive Binds", "Kuta", "Da Leth", "Corde", "Zorras", "Impera Escura", "Doge", "Eldritch Blaster", "Healing World", "Hunters Mark", "Dimensional Door", "Heroes Feast", "Belkin", "FireEye", "Loth", "Yuan Ti" e "Yester". A regra geral da spec é deixar em dúvida; nestas, o Enzo preferiu a troca.

**Ficam em dúvida:** "Caio", "Starstruck", "Blindado", "Propenso", "Miríade" e "Tifani".
