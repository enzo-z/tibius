# Conflitos entre os dicionários antigos

Lista para o Enzo decidir. Nada aqui bloqueia a transcrição: enquanto não houver decisão, vale a coluna "Por enquanto".

Para registrar uma decisão, edite o termo em `src/tibius/data/lexicon.json` e mova a linha para "Já decididos". Nenhuma transcrição é refeita, só a correção.

- **Grafia certa:** mude `forms` e ponha `"enzo"` em `sources` do termo.
- **Nome que deve ser trocado:** tire-o de `accepted` e ponha-o em `variants`, com `"enzo"` em `sources` da própria variante. É essa a origem que aparece no relatório de trocas; a do termo não aparece. Se a decisão muda a grafia certa, ponha `"enzo"` também nas variantes que já existem.
- **Nome que deve ficar como foi dito:** ponha-o em `accepted` e tire-o de `variants`, se estiver lá.
- **Nome que também é fala comum:** deixe-o em `variants` com `"ambiguous": true`. Ele não é trocado e entra nas dúvidas.

Um erro no arquivo, como um nome nos dois lugares, é avisado antes de qualquer trabalho.

Dicionários: **campanha** é `transcriber/dicionarios_campanha`; **wildemount A** é `tibius-main/dicionario_wildemount`; **wildemount B** é `transcriber/dicionario_wildemount`. Os dois `dicionario_dnd` não divergem entre si.

## Para decidir

### O mesmo nome com valores diferentes

| Nome | O que cada dicionário diz | Por enquanto |
|---|---|---|
| `Cobalt Reserve` | wildemount A: `Cobalt Reserve`; wildemount B: `Cobalt Soul` | São coisas distintas. "Cobalt Reserve" fica como foi dito |
| `Cobalt Reserva` | wildemount B: `Cobalt Soul`, mas em A existe "Cobalt Reserve" | Não é trocado. Entra nas dúvidas com a sugestão "Cobalt Reserve" |
| `The Traveler` | wildemount A: `The Traveler`; wildemount B: `the Traveler`; campanha: `o Viajante` | "The Traveler" em inglês e "o Viajante" em português. As duas grafias do artigo são aceitas |
| `Luxon beacon` | wildemount A: `Luxon beacon`; wildemount B e campanha: `Luxon Beacon` | "Luxon Beacon". A outra grafia é aceita e não é trocada |
| `Beacon` | wildemount A: `beacon`; wildemount B: `Beacon` | "Beacon". A outra grafia é aceita e não é trocada |

### O mesmo termo com nomes diferentes

| Nomes | Onde | Por enquanto |
|---|---|---|
| `Da'leysen` e `da'leysen` | wildemount A; wildemount B | "Da'leysen". A outra é aceita |
| `Clovis Concord` e `Clovian Concordance` | wildemount A e B; campanha | "Clovis Concord" em inglês. A outra é aceita |
| `Costa Selvagem` e `Costa Menagerie` | campanha; wildemount A | "Costa Selvagem" em português. A outra é aceita |
| `Iothia Moorland` e `Iothia Moorlands` | campanha; wildemount B | "Iothia Moorland". A outra é aceita |
| `Claret Order` e `Claret Orders` | campanha; wildemount B | "Claret Order" em inglês. A outra é aceita |
| `The Myriad` e `Myriad` | wildemount A; wildemount B | "Myriad" em inglês. A outra é aceita |
| `The Revelry` e `Revelry` | wildemount A; wildemount B e campanha | "Revelry" em inglês. A outra é aceita |
| `Merrow's Valley` e `Marrow Valley` | campanha, que a trocava por "Vale da Medula"; wildemount A e B | "Marrow Valley" em inglês. "Merrow's Valley" **é trocada** por ela: a campanha já a tratava como erro |
| `Matron of Ravens` e `Raven Queen` | campanha; wildemount A e campanha | São a mesma deusa. "Raven Queen" em inglês e "Rainha dos Corvos" em português. "Matron of Ravens" é aceita |
| `Baliza de Luxon`, `Beacon de Luxon` e `Luxon Beacon` | campanha, que trocava as duas primeiras pela última | "Baliza de Luxon" em português e "Luxon Beacon" em inglês. "Beacon de Luxon" é aceita |
| `Order of the Cobalt Soul`, `Cobalt Sanctuary` e `Cobalt Soul` | wildemount B, que trocava a segunda pela última | "Cobalt Soul" em inglês. As outras são aceitas |
| `Plano Astral` e `Oceano Astral` | campanha, que trocava a primeira pela segunda | "Oceano Astral" em português. A outra é aceita. São mesmo o mesmo lugar? |

"Aceita" quer dizer que o nome é reconhecido e fica como foi dito.

### Formas curtas que antes eram expandidas

Agora ficam como foram ditas, porque a transcrição não acrescenta palavras.

| Forma curta | Virava | Dicionário |
|---|---|---|
| `Ludinus` | `Ludinus Da'leth` | wildemount A |
| `Tibius` | `Tibius Mish` | campanha |
| `Soltryce` | `Soltryce Academy` | campanha |
| `Shadycreek` | `Shadycreek Run` | campanha |
| `Starosta Fedar` | `Starosta Wyatt Fedar` | campanha, que também usa `Wyatt Fedar` |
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

- `Antiga Toca Lamaçenta` (campanha) parece erro de digitação de "Lamacenta". Por enquanto, fica como estava no dicionário.
- Seis formas em português só existiam sem acento e viravam a forma em inglês. Por enquanto, ganham o acento e continuam em português: `Bônus Ação`, `Exaustão`, `Caído`, `Inteligência`, `Anão` e `Divergência`.
- "Míriade" é o título da nota da facção no vault, e por isso a forma canônica. A palavra comum em português é "miríade". Por enquanto, "Miríade" fica como foi dita, sem troca nem dúvida.
- Estas variantes são trocadas direto e também podem ser fala real: "Belkin" e "FireEye" (marcas), "Loth" (nome bíblico em inglês, raro), "Yuan Ti" ("dez yuan ti juro") e "Yester".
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
