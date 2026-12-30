# =============================================================
# dicionario_campanha.py
# Dicionário gerado a partir do Obsidian de Exandria
# Cobre: personagens, NPCs, cidades, facções, artefatos e lore
# =============================================================

# ------------------------------------------------------------------
# DICIONARIO: correções pós-transcrição
#   Chave  → o que o Whisper provavelmente vai errar
#   Valor  → a forma correta
# ------------------------------------------------------------------
DICIONARIO: dict[str, str] = {

    # ── PERSONAGENS JOGADORES ──────────────────────────────────
    "Belkin":           "Belkian",
    "Belkyan":          "Belkian",
    "Belquian":         "Belkian",
    "Atlass":           "Atlas",
    "Khairo":           "Kairo",
    "Cairo":            "Kairo",
    "Caio":             "Kairo",
    "Kairo Darktaid":   "Kairo Darktide",
    "Kairo Darktayd":   "Kairo Darktide",
    "Magnus Obendorf":  "Magnus Obendorff",
    "Magnus Obendorph": "Magnus Obendorff",
    "Odo Zentarin":     "Odo Zentorin",      # corrigido: Zentorin, não Zentarin
    "Odo Zentaryn":     "Odo Zentorin",
    "Otto Zentarin":    "Odo Zentorin",
    "Otto Zentorin":    "Odo Zentorin",

    # ── FAMÍLIA DARKTIDE ───────────────────────────────────────
    "Baradhur":         "Baradhür",
    "Baradur":          "Baradhür",
    "Maecor":           "Maekor",
    "Maykor":           "Maekor",
    "Neiro Darktide":   "Nero Darktide",
    "Lyanna Darktaid":  "Lyanna Darktide",
    "Lianna Darktide":  "Lyanna Darktide",
    "Sabian":           "Sabian",
    "Vandran":          "Vandran",
    "Cadmus":           "Cadmus",

    # ── FAMÍLIA SEELIE / BELKIAN ───────────────────────────────
    "Orym Seeley":      "Orym Seelie",
    "Orym Sieli":       "Orym Seelie",
    "Fearne Seeley":    "Fearne Seelie",
    "Fearne Sieli":     "Fearne Seelie",
    "Killian Seeley":   "Cillian Seelie",    # corrigido: Cillian
    "Killian Sieli":    "Cillian Seelie",
    "Killian Seelie":   "Cillian Seelie",
    "Killian":          "Cillian",
    "Cillian Seeley":   "Cillian Seelie",
    "Cillian Sieli":    "Cillian Seelie",

    # ── FAMÍLIA ZENTARIN ───────────────────────────────────────
    "Laxus Zentaryn":   "Laxus Zentarin",
    "Xandarai":         "Xandarai",
    "Altora":           "Altora",
    "Anasfaera":        "Anasfaera",
    "Olamil":           "Olamil",
    "Zenoros Vicheros": "Zenoros Vicheros",
    "Vavyre Vicheros":  "Vavyre Vicheros",
    "Cruwirn Vicheros": "Cruwirn Vicheros",

    # ── TRUPE DO GENTLEMAN ─────────────────────────────────────
    "Gentleman":        "Gentleman",
    "o Gentleman":      "o Gentleman",
    "Babenon":          "Babenon",
    "Cree Deeproots":   "Cree Deeproots",
    "Cree Diproots":    "Cree Deeproots",
    "Cree Deep Roots":  "Cree Deeproots",
    "Liam Olx":         "Liam Aulx",
    "Liam Aux":         "Liam Aulx",
    "Conrad Papaleguas":"Conrad Papaléguas",
    "Conrad Papalegas": "Conrad Papaléguas",
    "Papaléguas":       "Papaléguas",
    "Devon Celo":       "Devon Celo",
    "Febron Keys":      "Febron Keyes",
    "Febron Kees":      "Febron Keyes",
    "Clive Bins":       "Clive Binz",
    "Clive Binds":      "Clive Binz",
    "Dweez":            "Dweez",
    "Dwees":            "Dweez",
    "Sorah":            "Sorah",
    "Kuttha":           "Kutha",
    "Kuta":             "Kutha",
    "Thered":           "Therad",
    "Thed":             "Thed",
    "Rodel":            "Rodel",
    "Sombra Silenciosa":"Sombra Silenciosa",

    # ── COBALT SOUL ────────────────────────────────────────────
    "Alma Cobalto":     "Alma de Cobalto",
    "Cobalt Soul":      "Alma de Cobalto",
    "Rohan Higrothar":  "Rohan Highrothgar",
    "Rohan Highrothar": "Rohan Highrothgar",
    "Dairon":           "Dairon",
    "Loman Turray":     "Loman Turray",
    "Zeenoth":          "Zeenoth",
    "Arquivista Zeenoth":"Arquivista Zeenoth",
    "Yudala Fon":       "Yudala Fon",

    # ── ASSEMBLEIA CERBERUS ────────────────────────────────────
    "Assembleia Cerberus":  "Assembleia Cerberus",
    "Cerberus Assembly":    "Assembleia Cerberus",
    "Trent Ikithon":        "Trent Ikithon",
    "Ludinus Da'leth":      "Ludinus Da'leth",
    "Ludinus Daleth":       "Ludinus Da'leth",
    "Zivan Margolin":       "Zivan Margolin",
    "Oremid Hass":          "Oremid Hass",

    # ── NPCs DE ZADASH ─────────────────────────────────────────
    "Starosta Fedar":       "Starosta Wyatt Fedar",
    "Orentha Stonegrasp":   "Orentha Stonegrasp",
    "Dolan Thrim":          "Dolan Thrym",
    "Ulog":                 "Ulog",
    "Ulysses Stanneras":    "Ulysses Stanneras",
    "Yannick Dumel":        "Yannick Dumel",
    "Leopold Wanstiker":    "Leopold Wanstiker",

    # ── NPCs DE TROSTENWALD ────────────────────────────────────
    "Fryda Langer":         "Fryda Langer",
    "Norda":                "Norda",
    "Watchmaster Jossyd":   "Watchmaster Jossyd",
    "Thadeus Candleglow":   "Thadeus Candleglow",
    "Kosh Clearbarker":     "Kosh Clearbarker",
    "Bryce Feelid":         "Bryce Feelid",
    "Antony":               "Antony",
    "Markon":               "Markon",
    "Josie":                "Josie",

    # ── NPCs DE NICODRANAS ─────────────────────────────────────
    "Yussa Errenis":        "Yussa Errenis",
    "Yussa":                "Yussa",
    "Wensforth":            "Wensforth",
    "Rohan":                "Rohan",

    # ── NPCs DO ARCO ATUAL (BERLEBEN) ──────────────────────────
    "Horris":               "Horris",
    "Lucien Tavele":        "Lucien Tavelle",
    "Lucian Tavelle":       "Lucien Tavelle",
    "Siff Duthar":          "Siff Duthar",
    "Sif Duthar":           "Siff Duthar",

    # ── FEYWILD / ARTAGAN ──────────────────────────────────────
    "Artagan":              "Artagan",
    "o Viajante":           "o Viajante",
    "The Traveler":         "o Viajante",
    "Coroa da Manhã":       "Coroa da Manhã",
    "Morning Crown":        "Coroa da Manhã",
    "Mitsubi":              "Mitsubishi",
    "Mitsbushi":            "Mitsubishi",
    "Tibius":               "Tibius Mish",
    "Tifani":               "Tibius Mish",
    "Tibius Mitch":         "Tibius Mish",
    "Tibius Mist":          "Tibius Mish",

    # ── ARTEFATOS ──────────────────────────────────────────────
    "Impera Escura":        "Imperaescura",
    "Impera Oscura":        "Imperaescura",
    "Impera escura":        "Imperaescura",
    "Dark Empress":         "Imperaescura",
    "Sopro da Maré":        "Sopro da Maré",
    "Tide's Breath":        "Sopro da Maré",
    "Tides Breath":         "Sopro da Maré",
    "Sopro da Mare":        "Sopro da Maré",
    "Tide Breath":          "Sopro da Maré",
    "Trono Esculpido":      "Trono Esculpido",
    "Carved Throne":        "Trono Esculpido",
    "Luxon Beacon":         "Luxon Beacon",
    "Beacon de Luxon":      "Luxon Beacon",
    "Baliza de Luxon":      "Luxon Beacon",

    # ── LOCAIS — VALE DA MEDULA ────────────────────────────────
    "Vale da Medula":       "Vale da Medula",
    "Merrow's Valley":      "Vale da Medula",
    "Zadash":               "Zadash",
    "Trostenwald":          "Trostenwald",
    "Alfield":              "Alfield",
    "Berleben":             "Berleben",
    "Kamordah":             "Kamordah",
    "Rexxentrum":           "Rexxentrum",
    "Deastok":              "Deastok",
    "Hopeswood":            "Hopeswood",
    "Bazzoxan":             "Bazzoxan",
    "Bazoxan":              "Bazzoxan",
    "Basoxan":              "Bazzoxan",
    "Labenda":              "Labenda",
    "Pântano Labenda":      "Pântano Labenda",

    # ── LOCAIS — EISELCROSS ────────────────────────────────────
    "Isle Cross":           "Eiselcross",
    "Isalcos":              "Eiselcross",
    "Eiselcros":            "Eiselcross",
    "Izelcross":            "Eiselcross",

    # ── LOCAIS — MENAGERIE COAST ───────────────────────────────
    "Nicodranas":           "Nicodranas",
    "Porto Damali":         "Porto Damali",
    "Port Damali":          "Porto Damali",
    "Cais Aberto":          "Cais Aberto",
    "Open Quay":            "Cais Aberto",
    "Palma Flora":          "Palma Flora",
    "Darktow":              "Darktow",
    "Concordia Cloviana":   "Concórdia Cloviânica",
    "Concórdia Cloviánica": "Concórdia Cloviânica",
    "Menagerie Coast":      "Menagerie Coast",
    "Costa Selvagem":       "Menagerie Coast",

    # ── LOCAIS — OUTROS ────────────────────────────────────────
    "Xhorhas":              "Xhorhas",
    "Xhoras":               "Xhorhas",
    "Shadycreek Run":       "Shadycreek Run",
    "Shadycreek":           "Shadycreek Run",
    "Greying Wildlands":    "Terras Selvagens Cinzentas",
    "Quannah Breach":       "Quannah Breach",
    "Iothia Moorland":      "Iothia Moorland",
    "Urukaylx":             "Urukaylx",
    "Everplume":            "Everplume",
    "Bisaft":               "Bisaft",
    "Ilha Bisaft":          "Ilha Bisaft",
    "Rumblecusp":           "Rumblecusp",
    "Swavain Islands":      "Arquipélago Swavain",
    "Arquipelago Swavain":  "Arquipélago Swavain",
    "Diver's Grave":        "Túmulo dos Mergulhadores",
    "Divers Grave":         "Túmulo dos Mergulhadores",
    "Túmulo dos Mergulhadores": "Túmulo dos Mergulhadores",
    "Western Wynandir":     "Western Wynandir",
    "Wynandir":             "Wynandir",
    "Feywild":              "Feywild",
    "Faéria":               "Feywild",
    "Faeria":               "Feywild",
    "FireEye":              "Feywild",
    "Oceano Astral":        "Oceano Astral",
    "Astral Sea":           "Oceano Astral",
    "Plano Astral":         "Oceano Astral",

    # ── LOCAIS — ZADASH (INTERNOS) ─────────────────────────────
    "Evening Nip":          "Evening Nip",
    "Evenin Nip":           "Evening Nip",
    "Pentamarket":          "Cinquintanda",
    "Cinquintanda":         "Cinquintanda",
    "Tri Spire":            "Tri-Pináculo",
    "Tri-Spire":            "Tri-Pináculo",
    "Zauberspire":          "Zauberspire",
    "Outersteads":          "Outersteads",
    "Innerstead Sprawl":    "Circum'Centro",
    "Umber Dungeon":        "Calabouço Sombrio",
    "Signet Wall":          "Muralha Marcada",
    "King's Hall":          "Hall do Rei",
    "Marrow Keeps":         "Forte da Medula",

    # ── LOCAIS — TROSTENWALD (INTERNOS) ────────────────────────
    "Nestled Nook":         "Recanto Aninhado",
    "Olde Mudhole":         "Antiga Toca Lamaçenta",
    "Ustaloch":             "Ustaloch",
    "Crookedstone":         "Crookedstone",
    "Lochward":             "Lochward",
    "Burnished Bibelots":   "Papiro Chamuscado",
    "Candleglow":           "Candleglow",

    # ── LOCAIS — NICODRANAS (INTERNOS) ─────────────────────────
    "Tidepeak":             "Topo da Maré",
    "Topo da Maré":         "Topo da Maré",

    # ── FACÇÕES ────────────────────────────────────────────────
    "Míriade":              "Míriade",
    "Miriade":              "Míriade",
    "Mídriade":             "Míriade",
    "Midriade":             "Míriade",
    "Pastores de Ferro":    "Pastores de Ferro",
    "Iron Shepherds":       "Pastores de Ferro",
    "Marca Justa":          "Marca Justa",
    "Righteous Brand":      "Marca Justa",
    "Crownsguard":          "Crownsguard",
    "Guarda da Coroa":      "Crownsguard",
    "Revelia":              "Revelia",
    "Revelry":              "Revelia",
    "Ordem Claret":         "Ordem Claret",
    "Claret Order":         "Ordem Claret",
    "Seelie Court":         "Corte Seelie",
    "Corte Seelie":         "Corte Seelie",
    "Wild Hunt":            "Wild Hunt",

    # ── MECÂNICAS D&D (variantes fonéticas) ───────────────────
    "gentidais":            "Hit Dice",
    "gentidade":            "Hit Dice",

    # ── CONCEITOS DE LORE ──────────────────────────────────────
    "Hemocraft":            "Hemomancia",
    "Hemomancia":           "Hemomancia",
    "Gambit of Ord":        "Gambit de Ord",
    "Gambit de Ord":        "Gambit de Ord",
    "Névoa de Jasmim":      "Névoa de Jasmim",
    "Jasmine Mist":         "Névoa de Jasmim",
    "Portão Divino":        "Portão Divino",
    "Divine Gate":          "Portão Divino",
    "Calamidade":           "Calamidade",
    "The Calamity":         "Calamidade",
    "Era do Arcanismo":     "Era do Arcanismo",
    "Age of Arcanum":       "Era do Arcanismo",
    "Soltryce":             "Soltryce Academy",
    "Soltryce Academy":     "Soltryce Academy",
    "Concórdia Cloviânica": "Concórdia Cloviânica",
    "Clovian Concordance":  "Concórdia Cloviânica",
    "Império Dwendaliano":  "Império Dwendaliano",
    "Dwendalian Empire":    "Império Dwendaliano",
    "Tratado de Faéria":    "Tratado de Faéria",
    "Joulous Dominion":     "Domínio Joulous",
    "Biblioteca Onírica":   "Biblioteca Onírica",
    "Biblioteca Onirica":   "Biblioteca Onírica",

    # ── DEIDADES ───────────────────────────────────────────────
    "Ioun":                 "Ioun",
    "Iun":                  "Ioun",
    "Erathis":              "Erathis",
    "Pelor":                "Pelor",
    "Rainha dos Corvos":    "Rainha dos Corvos",
    "Raven Queen":          "Rainha dos Corvos",
    "Avandra":              "Avandra",
    "Corelão":              "Corellon",
    "Corelon":              "Corellon",
    "Corellon":             "Corellon",
    "Moradim":              "Moradin",
    "Moradin":              "Moradin",
    "Corde":                "Kord",
    "Kord":                 "Kord",
    "Bahamut":              "Bahamut",
    "Melora":               "Melora",
    "Matron of Ravens":     "Matron of Ravens",

    # ── Jogadores ─────────────────────────────────────────────
    "Samoura":              "Zamora",
    "Zamora":               "Zamora",
    "Reboi":                "Raibolt",
    "Raibolt":              "Raibolt",
}

# ------------------------------------------------------------------
# NOMES_CAMPANHA: ensinados ao Whisper como prompt inicial
#   → nomes exatos que queremos que ele reconheça corretamente
#   → ordenados por prioridade: personagens > arco atual > lore geral
# ------------------------------------------------------------------
NOMES_CAMPANHA = [
    # Personagens jogadores
    "Belkian", "Atlas", "Kairo", "Kairo Darktide", "Magnus", "Magnus Obendorff",
    "Odo", "Odo Zentorin",

    # Família Seelie (Belkian)
    "Cillian", "Cillian Seelie", "Orym Seelie", "Fearne Seelie",

    # Família Darktide
    "Baradhür", "Maekor", "Nero Darktide", "Lyanna Darktide",
    "Sabian", "Vandran", "Cadmus",

    # Família Zentarin
    "Laxus Zentarin", "Xandarai", "Altora", "Anasfaera", "Olamil",
    "Zenoros Vicheros", "Cruwirn Vicheros",

    # Grimório / lore do Odo
    "Mitsubishi", "Tibius Mish", "Biblioteca Onírica",

    # Trupe do Gentleman
    "Gentleman", "Babenon", "Cree Deeproots", "Liam Aulx",
    "Conrad Papaléguas", "Devon Celo", "Dweez", "Sorah", "Kutha",
    "Kara", "Thed", "Rodel", "Therad", "Febron Keyes", "Clive Binz",

    # NPCs do arco atual
    "Horris", "Lucien Tavelle", "Siff Duthar",

    # Cobalt Soul
    "Rohan Highrothgar", "Dairon", "Loman Turray", "Zeenoth", "Yudala Fon",

    # Assembleia Cerberus
    "Trent Ikithon", "Ludinus Da'leth", "Zivan Margolin", "Oremid Hass",

    # NPCs de Zadash
    "Wyatt Fedar", "Orentha Stonegrasp", "Dolan Thrym", "Ulog",
    "Ulysses Stanneras", "Leopold Wanstiker",

    # NPCs de Trostenwald / Alfield
    "Fryda Langer", "Norda", "Thadeus Candleglow", "Kosh Clearbarker",
    "Bryce Feelid", "Markon", "Antony",

    # NPCs de Nicodranas
    "Yussa Errenis", "Wensforth",

    # Feywild
    "Artagan", "o Viajante",

    # Locais — arco atual
    "Berleben", "Labenda", "Pântano Labenda", "Bazzoxan",

    # Locais — Vale da Medula
    "Zadash", "Trostenwald", "Alfield", "Rexxentrum",
    "Kamordah", "Hopeswood", "Deastok",

    # Locais — Menagerie Coast
    "Nicodranas", "Porto Damali", "Darktow", "Palma Flora",

    # Locais — outros
    "Xhorhas", "Eiselcross", "Shadycreek Run", "Iothia Moorland",
    "Urukaylx", "Everplume", "Ilha Bisaft",

    # Locais internos
    "Evening Nip", "Cinquintanda", "Zauberspire", "Ustaloch",
    "Topo da Maré",

    # Planos
    "Feywild", "Oceano Astral",

    # Facções
    "Míriade", "Marca Justa", "Crownsguard", "Revelia",
    "Ordem Claret", "Pastores de Ferro",

    # Artefatos
    "Imperaescura", "Luxon Beacon", "Sopro da Maré", "Trono Esculpido",

    # Lore
    "Hemomancia", "Calamidade", "Soltryce Academy",
    "Gambit de Ord", "Névoa de Jasmim", "Biblioteca Onírica",

    # Deidades
    "Corellon", "Ioun", "Erathis", "Pelor", "Rainha dos Corvos",
    "Avandra", "Bahamut", "Melora", "Moradin", "Kord",
]

NOMES: list[str] = NOMES_CAMPANHA