# =============================================================
#  DICIONARIO DE WILDEMOUNT
#  Explorer's Guide to Wildemount — D&D 5e / Critical Role
# =============================================================
#
#  Como usar:
#  1. No transcrever.py, adicione no topo:
#       from dicionario_wildemount import DICIONARIO_WILDEMOUNT, NOMES_WILDEMOUNT
#  2. Junte com seu dicionario pessoal:
#       DICIONARIO.update(DICIONARIO_WILDEMOUNT)
#       NOMES_CAMPANHA += NOMES_WILDEMOUNT
#
#  O DICIONARIO corrige APOS a transcricao (busca e substitui).
#  Os NOMES sao passados ao Whisper ANTES de transcrever (prompt inicial).
#
# =============================================================


# ──────────────────────────────────────────────────────────────
#  CALENDÁRIO EXANDRIANO
#  Dias da semana e meses — nomes que o Whisper dificilmente
#  vai acertar sem ajuda, pois sao palavras inventadas.
# ──────────────────────────────────────────────────────────────

_CALENDARIO = {
    # Dias da semana
    "Miresen":          "Miresen",     # correto — incluso so para o prompt
    "Grissen":          "Grissen",
    "Whelsen":          "Whelsen",
    "Conthsen":         "Conthsen",
    "Folsen":           "Folsen",
    "Yulisen":          "Yulisen",
    "Daleisen":         "Da'leysen",
    "Da Leisen":        "Da'leysen",
    "Dalessen":         "Da'leysen",

    # Meses do ano
    "Horisal":          "Horisal",
    "Misuthar":         "Misuthar",
    "Dualahei":         "Dualahei",
    "Dualay":           "Dualahei",
    "Thunsheer":        "Thunsheer",
    "Unndilar":         "Unndilar",
    "Undillar":         "Unndilar",
    "Brussendar":       "Brussendar",
    "Sydenstar":        "Sydenstar",
    "Sidenstar":        "Sydenstar",
    "Fessuran":         "Fessuran",
    "Fesuran":          "Fessuran",
    "Quenpilar":        "Quen'pillar",
    "Quen Pilar":       "Quen'pillar",
    "Quenpillar":       "Quen'pillar",
    "Cuersaar":         "Cuersaar",
    "Quersar":          "Cuersaar",
    "Duscar":           "Duscar",

    # Feriados e datas importantes
    "Hillsgold":        "Hillsgold",
    "Merryfrond":       "Merryfrond",
    "Elvendawn":        "Elvendawn",
    "Highsummer":       "Highsummer",
    "Barren Eve":       "Barren Eve",
    "Embertide":        "Embertide",
}


# ──────────────────────────────────────────────────────────────
#  REGIOES E GEOGRAFIA
# ──────────────────────────────────────────────────────────────

_GEOGRAFIA = {
    # Continente e mundo
    "Wildemount":           "Wildemount",
    "Wildemant":            "Wildemount",
    "Exandria":             "Exandria",
    "Exandrea":             "Exandria",
    "Exandréia":            "Exandria",
    "Tal Dorei":            "Tal'Dorei",
    "Taldorei":             "Tal'Dorei",

    # Regioes principais
    "Wynandir":             "Wynandir",
    "Winandir":             "Wynandir",
    "Xhorhas":              "Xhorhas",
    "Zorhas":               "Xhorhas",
    "Chorhas":              "Xhorhas",
    "Xorhas":               "Xhorhas",
    "Menagerie Coast":      "Menagerie Coast",
    "Menageri Coast":       "Menagerie Coast",
    "Costa Menagerie":      "Menagerie Coast",
    "Greying Wildlands":    "Greying Wildlands",
    "Blightshore":          "Blightshore",
    "Blaytshore":           "Blightshore",
    "Eiselcross":           "Eiselcross",
    "Aiselcross":           "Eiselcross",
    "Aicelcross":           "Eiselcross",
    "Biting North":         "Biting North",
    "Marrow Valley":        "Marrow Valley",
    "Zemni Fields":         "Zemni Fields",
    "Zemi Fields":          "Zemni Fields",
    "Miskath Strand":       "Miskath Strand",

    # Cadeias de montanhas, florestas, pântanos
    "Ashkeeper Peaks":      "Ashkeeper Peaks",
    "Penumbra Range":       "Penumbra Range",
    "Cyrios Mountains":     "Cyrios Mountains",
    "Dunrock Mountains":    "Dunrock Mountains",
    "Brokenveil Marsh":     "Brokenveil Marsh",
    "Brokenveil Bluffs":    "Brokenveil Bluffs",
    "Lotusden Greenwood":   "Lotusden Greenwood",
    "Cyrengreen Forest":    "Cyrengreen Forest",
    "Labenda Swamp":        "Labenda Swamp",
    "Crystalfen Caverns":   "Crystalfen Caverns",
    "Crystalfen Hollow":    "Crystalfen Hollow",
    "Dreemoth Ravine":      "Dreemoth Ravine",
    "Wuyun Gorge":          "Wuyun Gorge",
    "Wuyun Gates":          "Wuyun Gates",
    "Shearing Channel":     "Shearing Channel",
    "Lucidian Ocean":       "Lucidian Ocean",
    "Frigid Depths":        "Frigid Depths",
    "Amber Road":           "Amber Road",
    "Ghor Dranas":          "Ghor Dranas",
    "Gor Dranas":           "Ghor Dranas",
    "Mount Mentiri":        "Mount Mentiri",
}


# ──────────────────────────────────────────────────────────────
#  CIDADES E ASSENTAMENTOS
# ──────────────────────────────────────────────────────────────

_CIDADES = {
    # Imperio Dwendaliano
    "Rexxentrum":       "Rexxentrum",
    "Rexentrum":        "Rexxentrum",
    "Rexcentrum":       "Rexxentrum",
    "Recsentrum":       "Rexxentrum",
    "Zadash":           "Zadash",
    "Trostenwald":      "Trostenwald",
    "Trostenvald":      "Trostenwald",
    "Felderwin":        "Felderwin",
    "Fielderwin":       "Felderwin",
    "Bladegarden":      "Bladegarden",
    "Alfield":          "Alfield",
    "Deastok":          "Deastok",
    "Hupperdook":       "Hupperdook",
    "Huperduque":       "Hupperdook",
    "Huperdook":        "Hupperdook",
    "Kamordah":         "Kamordah",
    "Odessloe":         "Odessloe",
    "Nogvurot":         "Nogvurot",
    "Icehaven":         "Icehaven",
    "Druvenlode":       "Druvenlode",
    "Ashguard Garrison": "Ashguard Garrison",

    # Menagerie Coast
    "Port Damali":      "Port Damali",
    "Nicodranas":       "Nicodranas",
    "Nicodramos":       "Nicodranas",
    "Gwardan":          "Gwardan",
    "Oremid":           "Oremid",
    "Palma Flora":      "Palma Flora",
    "Jigow":            "Jigow",

    # Xhorhas / Dinastia Kryn
    "Rosohna":          "Rosohna",
    "Rosona":           "Rosohna",
    "Rozona":           "Rosohna",
    "Asarius":          "Asarius",
    "Bazzoxan":         "Bazzoxan",
    "Bazoxan":          "Bazzoxan",
    "Bazocksan":        "Bazzoxan",

    # Greying Wildlands
    "Uthodurn":         "Uthodurn",
    "Uthondurn":        "Uthodurn",
    "Palebank Village": "Palebank Village",
    "Shadycreek Run":   "Shadycreek Run",
    "Molaesmyr":        "Molaesmyr",

    # Eiselcross
    "Salsvault":        "Salsvault",
    "Fort Venture":     "Fort Venture",
}


# ──────────────────────────────────────────────────────────────
#  DEIDADES E ENTIDADES DIVINAS
# ──────────────────────────────────────────────────────────────

_DEIDADES = {
    # Deidades Primordiais (Prime Deities)
    "Avandra":          "Avandra",
    "Bahamut":          "Bahamut",
    "Bahamute":         "Bahamut",
    "Corellon":         "Corellon",
    "Corelom":          "Corellon",
    "Erathis":          "Erathis",
    "Eratis":           "Erathis",
    "Ioun":             "Ioun",
    "Kord":             "Kord",
    "Melora":           "Melora",
    "Moradin":          "Moradin",
    "Pelor":            "Pelor",
    "Raei":             "Raei",
    "Rei":              "Raei",
    "Sehanine":         "Sehanine",
    "Raven Queen":      "Raven Queen",

    # Deidades Traidoras (Betrayer Gods)
    "Asmodeus":         "Asmodeus",
    "Asmódeus":         "Asmodeus",
    "Bane":             "Bane",
    "Gruumsh":          "Gruumsh",
    "Grumsh":           "Gruumsh",
    "Lolth":            "Lolth",
    "Loth":             "Lolth",
    "Tharizdun":        "Tharizdun",
    "Tarizdun":         "Tharizdun",
    "Tharizdum":        "Tharizdun",
    "Tiamat":           "Tiamat",
    "Torog":            "Torog",
    "Vecna":            "Vecna",
    "Zehir":            "Zehir",

    # Outros idolos / entidades
    "Luxon":            "Luxon",
    "Lukson":           "Luxon",
    "Ukotoa":           "Uk'otoa",
    "Uk otoa":          "Uk'otoa",
    "Ukotova":          "Uk'otoa",
    "The Traveler":     "The Traveler",
    "Artagan":          "Artagan",
}


# ──────────────────────────────────────────────────────────────
#  FACÇÕES E ORGANIZAÇÕES
# ──────────────────────────────────────────────────────────────

_FACCOES = {
    "Dwendalian Empire":    "Dwendalian Empire",
    "Dwendaliano":          "Dwendalian",
    "Kryn Dynasty":         "Kryn Dynasty",
    "Dinastia Kryn":        "Kryn Dynasty",
    "Clovis Concord":       "Clovis Concord",
    "Cobalt Soul":          "Cobalt Soul",
    "Cobalt Reserve":       "Cobalt Reserve",
    "Cerberus Assembly":    "Cerberus Assembly",
    "Volstrucker":          "Volstrucker",
    "Volstruquer":          "Volstrucker",
    "Righteous Brand":      "Righteous Brand",
    "Aurora Watch":         "Aurora Watch",
    "Golden Grin":          "Golden Grin",
    "The Myriad":           "The Myriad",
    "The Revelry":          "The Revelry",
    "Knights of Requital":  "Knights of Requital",
    "Crownsguard":          "Crownsguard",
    "Kryn":                 "Kryn",
}


# ──────────────────────────────────────────────────────────────
#  PERSONAGENS IMPORTANTES (NPCs)
# ──────────────────────────────────────────────────────────────

_NPCS = {
    # Imperio
    "Bertrand Dwendal":     "Bertrand Dwendal",
    "Trent Ikithon":        "Trent Ikithon",
    "Ikithon":              "Ikithon",
    "Ludinus":              "Ludinus Da'leth",
    "Da Leth":              "Da'leth",
    "Oremid Hass":          "Oremid Hass",
    "Vess DeRogna":         "Vess DeRogna",
    "Yudala Fon":           "Yudala Fon",

    # Kryn Dynasty
    "Leylas Kryn":          "Leylas Kryn",
    "Bright Queen":         "Bright Queen",
    "Bright Queen Leylas":  "Bright Queen Leylas Kryn",
    "Essek Thelyss":        "Essek Thelyss",
    "Essek":                "Essek",
    "Thelyss":              "Thelyss",

    # Personagens famosos / Mighty Nein (Campaign 2)
    "Caleb Widogast":       "Caleb Widogast",
    "Widogast":             "Widogast",
    "Jester Lavorre":       "Jester Lavorre",
    "Lavorre":              "Lavorre",
    "Marion Lavorre":       "Marion Lavorre",
    "Ruby of the Sea":      "Ruby of the Sea",
    "Caduceus Clay":        "Caduceus Clay",
    "Caduceus":             "Caduceus",
    "Fjord":                "Fjord",
    "Yasha Nydoorin":       "Yasha Nydoorin",
    "Nydoorin":             "Nydoorin",
    "Beauregard Lionett":   "Beauregard Lionett",
    "Beauregard":           "Beauregard",
    "Mollymauk Tealeaf":    "Mollymauk Tealeaf",
    "Mollymauk":            "Mollymauk",
    "Veth Brenatto":        "Veth Brenatto",
    "Brenatto":             "Brenatto",
    "Pumat Sol":            "Pumat Sol",
    "Pumat":                "Pumat",
    "Avantika":             "Avantika",
    "The Gentleman":        "The Gentleman",
    "Plank King":           "Plank King",
}


# ──────────────────────────────────────────────────────────────
#  MAGIA, CONCEITOS E TERMOS ESPECIAIS
# ──────────────────────────────────────────────────────────────

_TERMOS = {
    "Dunamancy":        "Dunamancy",
    "Dunamancia":       "Dunamancy",
    "Dunamis":          "Dunamis",
    "Echo Knight":      "Echo Knight",
    "Chronurgy":        "Chronurgy",
    "Cronurgy":         "Chronurgy",
    "Graviturgy":       "Graviturgy",
    "Graviturgia":      "Graviturgy",
    "Divine Gate":      "Divine Gate",
    "Divergence":       "Divergence",
    "Divergencia":      "Divergence",
    "Calamity":         "Calamity",
    "Age of Arcanum":   "Age of Arcanum",
    "Post Divergence":  "Post-Divergence",
    "Luxon beacons":    "Luxon beacons",
    "Luxon beacon":     "Luxon beacon",
    "War of Ash and Light": "War of Ash and Light",
    "Invulnerable Vagrant": "Invulnerable Vagrant",
    "Cobalt Soul Archive":  "Cobalt Soul Archive",
    "Starosta":         "Starosta",
    "Umavi":            "Umavi",
    "Den":              "Den",     # casas nobres Kryn
    "Nonagon":          "Nonagon",
    "Beacon":           "beacon",
}


# ──────────────────────────────────────────────────────────────
#  DICIONARIO COMPLETO (juncao de todas as categorias)
# ──────────────────────────────────────────────────────────────

DICIONARIO: dict[str, str] = {}
DICIONARIO.update(_CALENDARIO)
DICIONARIO.update(_GEOGRAFIA)
DICIONARIO.update(_CIDADES)
DICIONARIO.update(_DEIDADES)
DICIONARIO.update(_FACCOES)
DICIONARIO.update(_NPCS)
DICIONARIO.update(_TERMOS)

# Alias para compatibilidade
DICIONARIO_WILDEMOUNT = DICIONARIO


# ──────────────────────────────────────────────────────────────
#  LISTA DE NOMES PARA O PROMPT INICIAL DO WHISPER
#  Inclui os termos mais incomuns — o modelo aprende a grafia
#  antes de comecar a transcrever.
# ──────────────────────────────────────────────────────────────

NOMES: list[str] = [
    # Calendario
    "Miresen", "Grissen", "Whelsen", "Conthsen", "Folsen", "Yulisen", "Da'leysen",
    "Horisal", "Misuthar", "Dualahei", "Thunsheer", "Unndilar",
    "Brussendar", "Sydenstar", "Fessuran", "Quen'pillar", "Cuersaar", "Duscar",

    # Mundo e regioes
    "Exandria", "Wildemount", "Tal'Dorei", "Wynandir", "Xhorhas",
    "Menagerie Coast", "Greying Wildlands", "Blightshore", "Eiselcross",
    "Marrow Valley", "Zemni Fields",

    # Cidades
    "Rexxentrum", "Zadash", "Rosohna", "Asarius", "Bazzoxan",
    "Trostenwald", "Felderwin", "Bladegarden", "Hupperdook",
    "Port Damali", "Nicodranas", "Uthodurn", "Shadycreek Run",

    # Deidades
    "Avandra", "Bahamut", "Corellon", "Erathis", "Ioun", "Melora", "Moradin",
    "Raei", "Sehanine", "Tharizdun", "Gruumsh", "Lolth", "Zehir",
    "Luxon", "Uk'otoa", "Artagan",

    # Faccoes
    "Dwendalian", "Cerberus Assembly", "Cobalt Soul", "Volstrucker",
    "Kryn Dynasty", "Clovis Concord", "Righteous Brand",

    # NPCs
    "Essek Thelyss", "Trent Ikithon", "Ludinus Da'leth", "Leylas Kryn",
    "Caleb Widogast", "Jester Lavorre", "Caduceus Clay", "Mollymauk Tealeaf",
    "Yasha Nydoorin", "Veth Brenatto", "Beauregard Lionett", "Pumat Sol",

    # Termos magicos
    "Dunamancy", "Dunamis", "Chronurgy", "Graviturgy", "Echo Knight",
    "Divine Gate", "Divergence",
]

# Alias para compatibilidade
NOMES_WILDEMOUNT = NOMES
