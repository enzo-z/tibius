# Conflitos entre os dicionários antigos

Lista para o Enzo decidir. Nada aqui bloqueia a transcrição: enquanto não houver decisão, vale a coluna "Por enquanto".

Para registrar uma decisão, edite o termo em `src/tibius/data/lexicon.json`, ponha `"enzo"` em `sources` e mova a linha para "Já decididos". Nenhuma transcrição é refeita, só a correção.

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

"Aceita" quer dizer que o nome é reconhecido e fica como foi dito.

### Outros pontos encontrados

- `Antiga Toca Lamaçenta` (campanha) parece erro de digitação de "Lamacenta". Por enquanto, fica como estava no dicionário.
- `Plano Astral` virava `Oceano Astral` (campanha). Por enquanto, são dois nomes aceitos do mesmo termo, e nenhum vira o outro.
- `Cobalt Sanctuary` virava `Cobalt Soul` (wildemount B). Por enquanto, é um nome aceito da Cobalt Soul e fica como foi dito.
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
- "Siff Duthar" é a forma canônica.
