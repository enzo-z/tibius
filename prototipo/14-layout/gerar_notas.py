"""PROTÓTIPO descartável (#14): gera as três opções de nota num vault de exemplo.

Uso: uv run python prototipo/14-layout/gerar_notas.py
Só escreve em prototipo/14-layout/vault-exemplo. Nunca toca no vault real.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
VAULT = HERE / "vault-exemplo"
FOLDER = VAULT / "Sessions" / "9 Exemplo"
PAGE = (HERE / "pagina.html").read_text("utf-8")
D = json.loads(PAGE.split("window.DADOS = ", 1)[1].split("};\n</script>", 1)[0] + "}")
PEOPLE = {p["nome"]: p for p in D["participantes"]}
NAMED = {v["id"]: v["sugestao"] or "Téo" for v in D["vozes"]}


def clock(s):
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}"


def speaker(f):
    if not f["v"]:
        return "Voz desconhecida"
    name = NAMED[f["v"]]
    role = PEOPLE[name]["personagem"] or f.get("p")
    return f"{name} ({role}{'?' if f.get('inc') else ''})" if role else name


def text(f, seen, doubt):
    """seen: termos já ligados nesta gravação. doubt: como mostrar uma dúvida."""
    if f["tx"] is None:
        return f"_[inaudível até {clock(f['fim'])}]_"
    tx = re.sub(r"\{(c\d)\}", lambda m: D["trocas"][m[1]]["para"], f["tx"])

    def link(m):
        note, said = m[1], m[2] or m[1]
        if note in seen:
            return said
        seen.add(note)
        return f"[[{note}]]" if note == said else f"[[{note}|{said}]]"

    tx = re.sub(r"\[\[([^]|]+)(?:\|([^]]+))?\]\]", link, tx)
    return re.sub(r"\{(d\d)\}", lambda m: doubt(D["duvidas"][m[1]], f), tx)


def maybe(d):
    return " ou ".join(d["opcoes"])


def head(option, count):
    recs = "\n".join(f"  - {g['nome']}" for g in D["gravacoes"])
    return (
        f"---\ntipo: transcricao\nsessao: {D['sessao']}\ngravacoes:\n{recs}\n"
        "presentes:\n  - Mestre\n  - Klaus\n  - Bia\n  - Rafa\n  - Téo\n"
        f"ausentes:\n  - Duda\nduvidas: {count}\n---\n\n"
        f"Nota de sessão: [[Session_{D['sessao']}]]\n"
    )


def turns(falas):
    """Junta falas seguidas do mesmo falante."""
    out = []
    for f in falas:
        if out and out[-1][0] == speaker(f) and f["t"] - out[-1][1][-1]["t"] < 120:
            out[-1][1].append(f)
        else:
            out.append((speaker(f), [f]))
    return out


def option_a(recs):
    """Roteiro: nome em destaque, fala embaixo, dúvida em nota de rodapé."""
    notes = []

    def doubt(d, f):
        notes.append(f"[^{len(notes) + 1}]: Ouvi “{d['dito']}”. Pode ser {maybe(d)}.")
        return f"=={d['dito']}==[^{len(notes)}]"

    body = []
    for name, falas in recs:
        seen = set()
        body.append(f"## {name}")
        for who, group in turns(falas):
            body.append(f"**{who}** · `{clock(group[0]['t'])}`")
            body += [text(f, seen, doubt) for f in group]
    return head("A", len(notes)) + "\n" + "\n\n".join(body + notes) + "\n"


def option_b(recs):
    """Ata corrida: uma linha por fala, dúvidas reunidas no topo com link para a fala."""
    doubts, body = [], []
    for name, falas in recs:
        seen = set()
        body.append(f"## {name}")
        for f in falas:
            mine = []

            def doubt(d, f, mine=mine):
                mine.append(d)
                return f"=={d['dito']}=="

            line = f"`{clock(f['t'])}` **{speaker(f)}:** {text(f, seen, doubt)}"
            if mine:
                anchor = f"d{len(doubts) + 1}"
                line += f" ^{anchor}"
                doubts += [
                    f"> - [[#^{anchor}|{clock(f['t'])}]] “{d['dito']}”: {maybe(d)}?" for d in mine
                ]
            body.append(line)
    box = f"> [!question]- {len(doubts)} dúvidas em aberto\n" + "\n".join(doubts)
    return head("B", len(doubts)) + "\n" + box + "\n\n" + "\n\n".join(body) + "\n"


def option_c(recs):
    """Blocos de 10 minutos que abrem e fecham, com a dúvida logo abaixo da fala."""
    count, body = 0, []
    for name, falas in recs:
        seen = set()
        body.append(f"## {name}")
        blocks = {}
        for f in falas:
            blocks.setdefault(f["t"] // 600, []).append(f)
        for n, group in blocks.items():
            who = list(dict.fromkeys(speaker(f) for f in group if f["v"]))
            body.append(f"### {clock(n * 600)[:5]} a {clock(n * 600 + 600)[:5]}")
            lines = [f"> [!quote]- {', '.join(who)}"]
            for f in group:
                found = []

                def doubt(d, f, found=found):
                    found.append(d)
                    return f"=={d['dito']}=="

                lines.append(f"> **{speaker(f)}** {clock(f['t'])}\n> {text(f, seen, doubt)}")
                # a linha vazia separa as caixas; sem ela, o Obsidian junta duas numa só
                for d in found:
                    lines += [">", f"> > [!question] “{d['dito']}” pode ser {maybe(d)}"]
                count += len(found)
                lines.append(">")
            body.append("\n".join(lines[:-1]))
    return head("C", count) + "\n" + "\n\n".join(body) + "\n"


def recordings(hours=False):
    """As falas por gravação. Com hours, repete as cenas até encher a gravação inteira."""
    out = []
    for g in D["gravacoes"]:
        base = [f for f in D["falas"] if f["g"] == g["id"]]
        falas, shift = list(base), 0
        # comprime as cenas num ciclo de 5 min para ter densidade de sessão real
        if hours:
            falas = []
            step = 300 // len(base)
            while shift + 300 < g["dur"]:
                for i, f in enumerate(base):
                    t = shift + i * step
                    falas.append({**f, "t": t, **({"fim": t + 8} if "fim" in f else {})})
                shift += 300
        out.append((g["nome"], falas))
    return out


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, "utf-8", newline="\n")


for key, label, render in (
    ("A", "Roteiro", option_a),
    ("B", "Ata corrida", option_b),
    ("C", "Blocos de 10 min", option_c),
):
    write(FOLDER / f"{key} {label}.md", render(recordings()))
    write(FOLDER / "Sessão inteira" / f"{key} {label} (4h).md", render(recordings(hours=True)))
write(FOLDER / "Session_90.md", "Nota de sessão de exemplo, com texto inventado.\n")
for folder, note in (
    ("Lore", "Cobalt Soul"),
    ("Lore", "Berleben"),
    ("Lore", "Zadash"),
    ("Characters", "Pumat Sol"),
):
    write(VAULT / folder / f"{note}.md", "Nota de exemplo.\n")
print(f"Notas geradas em {FOLDER}")
