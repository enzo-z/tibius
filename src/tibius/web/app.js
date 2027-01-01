// A thin layer over the tool: it shows what the tool tells and sends what the user asks.
// Every text goes in as text, never as HTML: names of files and errors come from outside.

const token = document.querySelector("meta[name=token]").content;
const app = document.getElementById("app");
const offline = document.getElementById("offline");
const announcement = document.getElementById("announcement");

let state = null; // as last told by the tool
let menuOpen = window.matchMedia("(min-width: 821px)").matches;
let draft = null; // the transcription being prepared, kept while other views are open
let refreshView = () => {};
let problem = null;

// Talking to the tool

class Unreachable extends Error {}

async function call(path, content) {
  const options = { headers: { "X-Tibius-Token": token } };
  if (content !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(content);
  }
  let response, answer;
  try {
    response = await fetch(path, options);
    answer = await response.json();
  } catch {
    throw new Unreachable(
      "A ferramenta não respondeu. Se ela foi fechada, abra-a de novo.",
    );
  }
  if (!response.ok) {
    const error = new Error(answer.error);
    error.status = response.status;
    throw error;
  }
  return answer;
}

let asked = 0;
let shown = 0;

async function update() {
  const number = ++asked;
  const answer = await call("/api/state");
  if (number < shown) return; // a newer answer arrived first
  shown = number;
  const first = state === null;
  state = answer;
  if (first) openView();
  else refresh();
}

async function follow() {
  let message = "";
  try {
    await update();
  } catch (error) {
    message =
      error instanceof Unreachable
        ? "A ferramenta não está respondendo. Se ela foi fechada, abra-a de novo: a fila está guardada e continua de onde parou."
        : error.message;
  }
  if (message && offline.textContent !== message) offline.textContent = message;
  offline.hidden = !message;
  setTimeout(follow, 1000);
}

/** Does what the user asked and shows the result, or why it was refused. */
async function attempt(action, done) {
  showProblem("");
  try {
    await action();
    if (done) announce(done);
  } catch (error) {
    showProblem(error.message);
  }
  await update().catch(() => {}); // the periodic one tells when there is no answer
}

function showProblem(message) {
  if (!problem) return;
  problem.textContent = message;
  problem.hidden = !message;
  if (message) problem.scrollIntoView({ block: "nearest" });
}

function announce(message) {
  announcement.textContent = "";
  setTimeout(() => (announcement.textContent = message), 50);
}

// Building the page

function el(tag, properties, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(properties ?? {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "value" || name === "checked") node[name] = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child || child === 0));
  return node;
}

/** `off` keeps the button reachable by keyboard, so that the focus is not lost. */
function button(text, act, { off = false, ...properties } = {}) {
  return el(
    "button",
    {
      type: "button",
      ...properties,
      "aria-disabled": off ? "true" : undefined,
      onclick: (event) => {
        if (event.currentTarget.getAttribute("aria-disabled") !== "true") act(event);
      },
    },
    text,
  );
}

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;

/**
 * Makes the children match the entries, touching only those that changed, so that the
 * periodic refresh disturbs neither a click nor a selection in the others.
 */
function keep(container, entries) {
  const old = new Map([...container.children].map((node) => [node.dataset.key, node]));
  entries.forEach(({ key, data, build }, position) => {
    const drawn = JSON.stringify(data);
    let node = old.get(key);
    if (!node || node.drawn !== drawn) {
      const fresh = build();
      fresh.dataset.key = key;
      fresh.drawn = drawn;
      if (node) node.replaceWith(fresh);
      node = fresh;
    }
    old.delete(key);
    if (container.children[position] !== node) {
      container.insertBefore(node, container.children[position] ?? null);
    }
  });
  for (const node of old.values()) node.remove();
}

/** Redraws and leaves the focus where it was, even if its control was redrawn. */
function keepingFocus(redraw) {
  const before = document.activeElement;
  const control = before?.dataset.control;
  const place = before?.closest("aside") ? "aside" : "main";
  const key = before?.closest("[data-key]")?.dataset.key;
  redraw();
  if (!before || before === document.body || document.activeElement === before) return;
  if (before.isConnected) return before.focus({ preventScroll: true });
  const area = app.querySelector(place) ?? app;
  const row = [...area.querySelectorAll("[data-key]")].find(
    (node) => node.dataset.key === key,
  );
  const same = control && row?.querySelector(`[data-control="${control}"]`);
  const target = same || row?.querySelector("a, button") || area.querySelector("h1, h2");
  target?.focus({ preventScroll: true });
}

function refresh() {
  keepingFocus(() => {
    for (const node of app.querySelectorAll("[data-pause]")) drawPause(node);
    drawMenu();
    refreshView();
  });
}

// Which view is open: #nova, #item/<id> or the list

function openView() {
  const [name, id] = location.hash.slice(1).split("/");
  const main = el("main");
  problem = el("p", { class: "problem", role: "alert", hidden: true });
  const withMenu = name === "nova" || name === "item";
  app.className = withMenu ? "with-menu" : "";
  app.replaceChildren(...(withMenu ? [el("aside", { "aria-label": "Fila" })] : []), main);
  refreshView = () => {};
  if (name === "nova") openDraft(main);
  else if (name === "item") openItem(main, decodeURIComponent(id ?? ""));
  else openList(main);
  refresh();
  const title = main.querySelector("h1");
  document.title = `${title.textContent} · tibius`;
  title.focus({ preventScroll: true });
  scrollTo(0, 0);
}

const heading = (text) => el("h1", { tabindex: "-1" }, text);

// The pause, which shows in every view

let stopping = false; // asked, and not answered yet

function pauseButton() {
  const node = el("button", {
    type: "button",
    "data-pause": true,
    onclick: async () => {
      if (node.getAttribute("aria-disabled") === "true") return;
      if (state.paused) {
        await attempt(() => call("/api/resume", {}), "Fila retomada.");
        return;
      }
      stopping = true;
      refresh();
      await attempt(async () => {
        try {
          await call("/api/pause", {});
        } finally {
          stopping = false;
        }
      }, "Fila pausada. A placa de vídeo está livre.");
      refresh();
    },
  });
  drawPause(node);
  return node;
}

function drawPause(node) {
  const text = stopping
    ? "Pausando…"
    : state.paused
      ? "Retomar a fila"
      : "Pausar e liberar a GPU";
  if (node.textContent !== text) node.textContent = text;
  if (stopping) node.setAttribute("aria-disabled", "true");
  else node.removeAttribute("aria-disabled");
  node.className = "primary";
  node.hidden = state.items.length === 0 && !state.paused;
}

const pauseNotice = () =>
  state.pausing
    ? "A fila está pausada, mas a transcrição em andamento ainda está terminando."
    : "Fila pausada. A placa de vídeo está livre, e nada começa até você retomar.";

// The menu beside the other views

function drawMenu() {
  const menu = app.querySelector("aside");
  if (!menu) return;
  const open = decodeURIComponent(location.hash).split("item/")[1];
  app.classList.toggle("menu-closed", !menuOpen);
  const toggle = button(
    menuOpen ? "«" : "»",
    () => {
      menuOpen = !menuOpen;
      refresh();
    },
    {
      class: "small",
      "data-control": "toggle",
      "aria-expanded": String(menuOpen),
      "aria-label": menuOpen ? "Recolher o menu" : "Abrir o menu da fila",
      title: menuOpen ? "Recolher" : "Abrir",
    },
  );
  const entries = [
    {
      key: "top",
      data: menuOpen,
      build: () => el("div", { class: "row apart" }, menuOpen && el("h2", { tabindex: "-1" }, "Fila"), toggle),
    },
  ];
  const running = state.items.find((item) => item.state === "running");
  if (!menuOpen) {
    const summary = running
      ? [`Sessão ${running.session}`, running.status]
      : [state.paused ? "Pausada" : "Parada", ""];
    entries.push({
      key: "summary",
      data: [summary, running?.id],
      build: () =>
        running
          ? el("a", { class: "summary", href: `#item/${running.id}`, "data-control": "open" }, el("b", {}, summary[0]), el("span", { class: "dim" }, summary[1]))
          : el("p", { class: "summary dim" }, summary[0]),
    });
  } else {
    entries.push(
      {
        key: "new",
        data: 0,
        build: () => el("a", { class: "button", href: "#nova", "data-control": "new" }, "+ Nova transcrição"),
      },
      { key: "pause", data: 0, build: pauseButton },
      {
        key: "items",
        data: 0,
        build: () => el("ul", { class: "plain" }),
      },
    );
  }
  keep(menu, entries);
  const list = menu.querySelector("ul");
  if (!list) return;
  const sorted = GROUPS.flatMap(([, states]) => itemsIn(states));
  keep(
    list,
    sorted.map((item) => ({
      key: item.id,
      data: [item.session, item.status, item.state, item.id === open],
      build: () =>
        el(
          "li",
          {},
          el(
            "a",
            {
              href: `#item/${item.id}`,
              "data-control": "open",
              "aria-current": item.id === open ? "page" : undefined,
            },
            el("b", {}, `Sessão ${item.session}`),
            el("span", { class: item.state === "failed" ? "bad" : "dim" }, item.status),
          ),
        ),
    })),
  );
}

// The list of transcriptions

const GROUPS = [
  ["Com falha", ["failed"]], // first, or a long queue would hide what needs attention
  ["Na fila", ["running", "waiting"]],
  ["Prontas", ["done"]],
];

const itemsIn = (states) => state.items.filter((item) => states.includes(item.state));

function openList(main) {
  const notice = el("p", { class: "notice", hidden: true });
  const empty = el(
    "div",
    { class: "card", hidden: true },
    el("h2", {}, "Nenhuma transcrição ainda"),
    el("p", {}, "Escolha as gravações de uma sessão, diga quem estava e deixe a máquina trabalhar. Os arquivos ficam onde estão."),
    el("div", {}, el("a", { class: "button primary", href: "#nova" }, "Preparar a primeira")),
  );
  const create = el("a", { class: "button", href: "#nova" }, "Nova transcrição");
  const sections = GROUPS.map(([title, states]) => {
    const count = el("span", { class: "dim" });
    const list = el("ul", { class: "plain lines" });
    const node = el("section", { hidden: true }, el("h2", {}, title, " ", count), list);
    return { states, count, list, node };
  });
  main.append(
    el("header", { class: "row apart" }, heading("Transcrições"), el("div", { class: "row" }, pauseButton(), create)),
    problem,
    notice,
    empty,
    ...sections.map((section) => section.node),
  );
  refreshView = () => {
    notice.hidden = !state.paused;
    const text = pauseNotice();
    if (notice.textContent !== text) notice.textContent = text;
    empty.hidden = state.items.length > 0;
    create.hidden = state.items.length === 0;
    for (const { states, count, list, node } of sections) {
      const items = itemsIn(states);
      node.hidden = items.length === 0;
      if (count.textContent !== String(items.length)) count.textContent = items.length;
      keep(
        list,
        items.map((item) => ({
          key: item.id,
          data: [item, neighbor(item, -1), neighbor(item, 1)],
          build: () => itemLine(item),
        })),
      );
    }
  };
}

function itemLine(item) {
  const names = item.recordings.map((recording) => recording.name).join(", ");
  return el(
    "li",
    { class: "line" },
    el("h3", {}, el("a", { href: `#item/${item.id}`, "data-control": "open" }, `Sessão ${item.session}`)),
    el(
      "div",
      { class: "stack tight" },
      statusOf(item),
      item.error && el("p", { class: "bad text" }, item.error),
      el("p", { class: "dim small clamp", title: names }, `${plural(item.recordings.length, "gravação", "gravações")}: ${names}`),
    ),
    itemActions(item),
  );
}

function statusOf(item) {
  const kind = { running: "working", failed: "bad", done: "good" }[item.state] ?? "";
  return el("p", { class: `status ${kind}` }, item.status);
}

/** Where the item goes when it changes places with the next one waiting, if any. */
function neighbor(item, step) {
  if (item.state !== "waiting") return null;
  let position = state.items.findIndex((other) => other.id === item.id) + step;
  while (state.items[position] && state.items[position].state !== "waiting") position += step;
  return state.items[position] ? position : null;
}

function itemActions(item) {
  const name = `Sessão ${item.session}`;
  const row = el("div", { class: "row end" });
  if (item.state === "waiting" && state.items.filter((other) => other.state === "waiting").length > 1) {
    for (const [step, sign, where] of [[-1, "↑", "para cima"], [1, "↓", "para baixo"]]) {
      const position = neighbor(item, step);
      row.append(
        button(
          sign,
          () => attempt(() => call("/api/items/move", { id: item.id, position }), `${name} foi ${where}.`),
          {
            off: position === null,
            class: "small",
            "data-control": `move${step}`,
            "aria-label": `Mover a ${name} ${where}`,
            title: `Mover ${where}`,
          },
        ),
      );
    }
  }
  if (item.state === "failed") {
    row.append(
      button(
        "Tentar de novo",
        () => attempt(() => call("/api/items/retry", { id: item.id }), `${name} voltou para a fila.`),
        { class: "small", "data-control": "retry", "aria-label": `Tentar de novo a ${name}` },
      ),
    );
  }
  const ended = item.state === "done" || item.state === "failed";
  const verb = ended ? "Tirar da lista" : "Cancelar";
  row.append(
    button(
      verb,
      async () => {
        const sure = await confirm({
          title: `${verb} a ${name}?`,
          text: "As gravações não são apagadas. O que já foi feito fica guardado e é aproveitado se você adicionar os mesmos trechos de novo.",
          yes: ended ? "Tirar da lista" : "Cancelar transcrição",
          no: ended ? "Deixar na lista" : "Manter na fila",
        });
        if (sure) await attempt(() => call("/api/items/cancel", { id: item.id }), `${name} saiu da fila.`);
      },
      { class: "small", "data-control": "cancel", "aria-label": `${verb}: ${name}` },
    ),
  );
  return row;
}

function confirm({ title, text, yes, no }) {
  const dialog = document.getElementById("confirmation");
  const part = (name) => document.getElementById(`confirmation-${name}`);
  part("title").textContent = title;
  part("text").textContent = text;
  part("yes").textContent = yes;
  part("no").textContent = no;
  return new Promise((resolve) => {
    dialog.returnValue = "";
    part("yes").onclick = () => dialog.close("yes");
    part("no").onclick = () => dialog.close("");
    dialog.onclose = () => resolve(dialog.returnValue === "yes");
    dialog.showModal();
  });
}

// One transcription

const STEP_STATES = {
  done: "concluída",
  current: "em andamento",
  stopped: "interrompida, recomeça aqui",
  failed: "falhou",
  pending: "a fazer",
};

function openItem(main, id) {
  const title = heading("Transcrição");
  const body = el("div", { class: "stack" });
  main.append(el("a", { href: "#" }, "← Transcrições"), problem, title, body);
  refreshView = () => {
    const item = state.items.find((one) => one.id === id);
    const text = item ? `Sessão ${item.session}` : "Transcrição";
    if (title.textContent !== text) title.textContent = text;
    keep(body, [
      item
        ? {
            key: "item",
            data: [item, state.paused, state.pausing, neighbor(item, -1), neighbor(item, 1)],
            build: () => itemDetails(item),
          }
        : { key: "gone", data: 0, build: () => el("p", {}, "Esta transcrição não está mais na fila.") },
    ]);
  };
  refreshView();
}

function itemDetails(item) {
  const people = [
    ["Presentes", item.present],
    ["Convidados", item.guests],
    ["Ausentes", item.absent],
  ].filter(([, names]) => names.length);
  return el(
    "div",
    { class: "stack" },
    statusOf(item),
    state.paused && item.state !== "done" && el("p", { class: "notice" }, pauseNotice()),
    item.error && el("p", { class: "bad text" }, item.error),
    item.state === "failed" &&
      el("p", {}, "Depois de resolver, use “Tentar de novo”: as etapas já concluídas são aproveitadas."),
    item.state === "done" &&
      el("p", { class: "dim" }, "O texto está guardado nesta máquina. A revisão e a publicação ainda não fazem parte desta página."),
    itemActions(item),
    el("h2", {}, plural(item.recordings.length, "gravação", "gravações")),
    ...item.recordings.map((recording) =>
      el(
        "section",
        { class: "card" },
        el("h3", {}, recording.name),
        el("p", { class: "dim small" }, recording.folder),
        el("p", { class: "small" }, `Trecho: ${recording.excerpt}`),
        el(
          "ol",
          { class: "plain steps" },
          recording.steps.map((step) =>
            el(
              "li",
              { class: step.state, "aria-current": step.state === "current" ? "step" : undefined },
              step.name,
              step.state === "done" || step.state === "pending"
                ? el("span", { class: "unseen" }, `: ${STEP_STATES[step.state]}`)
                : el("span", { class: "dim" }, `: ${STEP_STATES[step.state]}`),
            ),
          ),
        ),
      ),
    ),
    el("h2", {}, "Presença"),
    el("dl", {}, people.flatMap(([group, names]) => [el("dt", {}, group), el("dd", {}, names.join(", "))])),
    el("h2", {}, "Claude"),
    el("p", {}, item.use_claude ? "O texto pode ser enviado ao Claude. O áudio, nunca." : "Desligado: o texto desta transcrição não sai da máquina."),
  );
}

// A new transcription, in three questions

const newDraft = () => ({
  step: 0,
  recordings: [],
  session: "",
  sessionTyped: false,
  hint: "",
  choosing: false,
  absent: new Set(),
  guests: [],
  editingPeople: false,
  excerpt: false,
  useClaude: true,
});

const QUESTIONS = [
  ["Gravações e sessão", "Quais gravações?"],
  ["Presença", "Quem estava na mesa?"],
  ["Trecho e Claude", "Alguma coisa diferente desta vez?"],
];

function openDraft(main) {
  draft ??= newDraft();
  if (!state.participants.length) draft.editingPeople = true;
  const steps = el("ol", { class: "plain questions", "aria-label": "Perguntas" });
  const title = heading("");
  const form = el("form", {
    novalidate: true,
    onsubmit: (event) => {
      event.preventDefault();
      if (draft.step < 2) goTo(draft.step + 1);
      else enqueue(form);
    },
  });
  main.append(el("a", { href: "#" }, "← Transcrições"), steps, title, problem, form);

  function goTo(step) {
    for (let passed = 0; passed < step; passed++) {
      const missing = [missingInRecordings, missingInPeople][passed]();
      if (!missing) continue;
      if (draft.step !== passed) draw(passed);
      showProblem(missing.text);
      form.querySelector(missing.at)?.focus();
      return;
    }
    draw(step);
    title.focus({ preventScroll: true });
    scrollTo(0, 0);
  }

  function draw(step) {
    draft.step = step;
    showProblem("");
    title.textContent = QUESTIONS[step][1];
    document.title = `${title.textContent} · tibius`;
    steps.replaceChildren(
      ...QUESTIONS.map(([name], position) =>
        el(
          "li",
          {},
          button(name, () => goTo(position), { "aria-current": position === step ? "step" : undefined }),
        ),
      ),
    );
    form.replaceChildren(
      el("div", { class: "card" }, [recordingsStep, peopleStep, lastStep][step]()),
      el(
        "div",
        { class: "row apart" },
        step ? button("Voltar", () => goTo(step - 1)) : el("span"),
        el("button", { type: "submit", class: "primary" }, step < 2 ? "Continuar" : "Transcrever"),
      ),
    );
  }

  draw(draft.step);
}

function missingInRecordings() {
  if (!draft.recordings.length) return { text: "Escolha ao menos uma gravação.", at: "#choose" };
  if (draft.recordings.some((recording) => recording.error))
    return { text: "Tire da lista as gravações que não podem ser lidas.", at: "#recordings button" };
  if (!/^\s*[0-9]{1,4}\s*$/.test(draft.session))
    return { text: "Informe o número da sessão, só com algarismos, como 37.", at: "#session" };
}

function missingInPeople() {
  if (!present().length && !draft.guests.length)
    return { text: "Marque ao menos uma pessoa que estava na sessão.", at: "input" };
}

const present = () => state.participants.filter((name) => !draft.absent.has(name));

async function enqueue(form) {
  const submit = form.querySelector("[type=submit]");
  if (submit.getAttribute("aria-disabled") === "true") return;
  submit.setAttribute("aria-disabled", "true");
  submit.textContent = "Conferindo as gravações…";
  showProblem("");
  const sent = draft;
  try {
    const { id } = await call("/api/items", {
      recordings: sent.recordings.map(({ path, start, end }) => ({
        path,
        start: sent.excerpt ? start : "",
        end: sent.excerpt ? end : "",
      })),
      session: sent.session,
      present: present(),
      absent: state.participants.filter((name) => sent.absent.has(name)),
      guests: sent.guests,
      use_claude: sent.useClaude,
    });
    draft = null;
    await update().catch(() => {});
    announce("A transcrição entrou na fila.");
    // not over another view that was opened meanwhile
    if (form.isConnected) location.hash = `item/${id}`;
  } catch (error) {
    if (form.isConnected) showProblem(error.message);
  } finally {
    submit.removeAttribute("aria-disabled");
    submit.textContent = "Transcrever";
  }
}

// First question: recordings and session

let drawRecordings = () => {};

function recordingsStep() {
  const chosen = draft; // the window of files may outlive this draft
  const list = el("ol", { class: "plain", id: "recordings" });
  const order = el("p", { class: "dim small" }, "A ordem da lista é a ordem da sessão.");
  const waiting = el("p", { class: "notice", role: "status" });
  const choose = button("", () => chooseRecordings(chosen), { id: "choose" });
  const hint = el("p", { class: "dim small", id: "session-hint" });
  const session = el("input", {
    id: "session",
    type: "text",
    inputmode: "numeric",
    autocomplete: "off",
    maxlength: "4",
    size: "5",
    "aria-describedby": "session-hint",
    value: draft.session,
    oninput: () => {
      draft.session = session.value;
      draft.sessionTyped = session.value.trim() !== "";
    },
  });

  drawRecordings = () => {
    const { recordings } = draft ?? chosen;
    choose.textContent = recordings.length ? "Adicionar gravações…" : "Escolher gravações…";
    if (chosen.choosing) choose.setAttribute("aria-disabled", "true");
    else choose.removeAttribute("aria-disabled");
    waiting.hidden = !chosen.choosing;
    const text = chosen.choosing
      ? "Escolha os arquivos na janela do Windows que se abriu. Se ela não aparecer, procure-a na barra de tarefas. Gravações longas podem levar um instante para ser lidas."
      : "";
    if (waiting.textContent !== text) waiting.textContent = text;
    list.hidden = recordings.length === 0;
    order.hidden = recordings.length < 2;
    hint.textContent = chosen.hint;
    if (session.value !== chosen.session) session.value = chosen.session;
    keepingFocus(() =>
      keep(
        list,
        recordings.map((recording, position) => ({
          key: recording.path,
          data: [recording.duration, recording.error, position, recordings.length],
          build: () => recordingLine(recording, position),
        })),
      ),
    );
  };
  drawRecordings();

  return [
    el("p", {}, "Escolha os arquivos em qualquer pasta ou disco. Eles ficam onde estão: nada é copiado nem alterado."),
    list,
    order,
    el("div", {}, choose),
    waiting,
    el("div", { class: "stack tight" }, el("label", { for: "session" }, "Número da sessão"), el("div", {}, session), hint),
  ];
}

function recordingLine(recording, position) {
  const count = draft.recordings.length;
  const move = (step) => () => {
    const [moved] = draft.recordings.splice(position, 1);
    draft.recordings.splice(position + step, 0, moved);
    drawRecordings();
    announce(`${recording.name} é a gravação ${position + step + 1} de ${count}.`);
  };
  return el(
    "li",
    { class: "recording" },
    el(
      "div",
      { class: "stack tight" },
      el("b", {}, recording.name),
      recording.error
        ? el("p", { class: "bad text" }, recording.error)
        : el("p", { class: "dim small" }, `Duração ${recording.duration} · ${recording.folder}`),
    ),
    el(
      "div",
      { class: "row end" },
      count > 1 &&
        [[-1, "↑", "antes"], [1, "↓", "depois"]].map(([step, sign, where]) =>
          button(sign, move(step), {
            off: !draft.recordings[position + step],
            class: "small",
            "data-control": `move${step}`,
            "aria-label": `Pôr ${recording.name} ${where}`,
            title: `Pôr ${where}`,
          }),
        ),
      button(
        "Tirar",
        () => {
          draft.recordings.splice(position, 1);
          drawRecordings();
          suggestSession(draft);
        },
        { class: "small", "data-control": "remove", "aria-label": `Tirar ${recording.name}` },
      ),
    ),
  );
}

async function chooseRecordings(chosen) {
  showProblem("");
  chosen.choosing = true;
  drawRecordings();
  try {
    const { id } = await call("/api/choice", {});
    let choice;
    do {
      await new Promise((resolve) => setTimeout(resolve, 300));
      choice = await call("/api/choice");
    } while (choice.id === id && choice.open);
    if (choice.id !== id) return;
    if (choice.error) throw new Error(choice.error);
    const known = new Set(chosen.recordings.map(({ path }) => path.toLowerCase()));
    for (const { path, folder, name, duration, error } of choice.recordings) {
      if (known.has(path.toLowerCase())) continue;
      chosen.recordings.push({ path, folder, name, duration, error, start: "", end: "" });
    }
    await suggestSession(chosen);
  } catch (error) {
    if (draft === chosen) showProblem(error.message);
  } finally {
    chosen.choosing = false;
    drawRecordings();
  }
}

async function suggestSession(chosen) {
  const names = chosen.recordings.map(({ name }) => name);
  const { number, found } = names.length
    ? await call("/api/suggestion", { names })
    : { number: null, found: [] };
  chosen.hint = !names.length
    ? ""
    : found.length > 1
      ? `Os nomes indicam sessões diferentes: ${found.join(" e ")}. Informe a certa.`
      : number === null
        ? "O nome da gravação não diz a sessão. Informe o número."
        : `O nome da gravação indica a sessão ${number}. Confira.`;
  // what the user typed prevails
  if (!chosen.sessionTyped) chosen.session = number === null ? "" : String(number);
  drawRecordings();
}

// Second question: who was there

function peopleStep() {
  const area = el("div", { class: "stack" });
  const redraw = (focus) => {
    area.replaceChildren(...peopleParts(redraw));
    if (focus) (area.querySelector(focus) ?? area.querySelector("button, input"))?.focus();
  };
  redraw();
  return [area];
}

function peopleParts(redraw) {
  const names = state.participants;
  const changePeople = async (path, name, focus) => {
    showProblem("");
    try {
      state.participants = (await call(path, { name })).participants;
      redraw(focus);
      return true;
    } catch (error) {
      showProblem(error.message);
      return false;
    }
  };
  const addGuest = (input) => {
    const name = input.value.trim().replace(/\s+/g, " ");
    const taken = [...names, ...draft.guests].map((one) => one.toLowerCase());
    if (!name) return showProblem("Escreva o nome do convidado.");
    if (taken.includes(name.toLowerCase())) return showProblem(`"${name}" já está na lista.`);
    showProblem("");
    draft.guests.push(name);
    redraw("#guest");
  };
  return [
    names.length
      ? el(
          "fieldset",
          {},
          el("legend", {}, "Participantes habituais"),
          el("p", { class: "dim small" }, "Desmarque quem faltou. O número de presentes orienta a separação das vozes."),
          el(
            "ul",
            { class: "plain people" },
            names.map((name) =>
              el(
                "li",
                {},
                el(
                  "label",
                  { class: "person" },
                  el("input", {
                    type: "checkbox",
                    checked: !draft.absent.has(name),
                    onchange: ({ target }) =>
                      target.checked ? draft.absent.delete(name) : draft.absent.add(name),
                  }),
                  el("span", {}, name),
                ),
                draft.editingPeople &&
                  button(
                    "Tirar",
                    () => {
                      draft.absent.delete(name);
                      changePeople("/api/participants/remove", name, "#usual");
                    },
                    { class: "small", "aria-label": `Tirar ${name} dos participantes habituais` },
                  ),
              ),
            ),
          ),
        )
      : el(
          "div",
          { class: "stack tight" },
          el("h2", {}, "Comece pela lista de quem costuma jogar"),
          el("p", {}, "Adicione cada participante habitual, você incluído. Nas próximas transcrições todos já vêm marcados, e é só desmarcar quem faltou. Os nomes ficam só neste computador."),
        ),
    draft.editingPeople &&
      nameField("usual", "Novo participante habitual", "Adicionar", (input) =>
        changePeople("/api/participants/add", input.value, "#usual"),
      ),
    names.length > 0 &&
      el(
        "div",
        {},
        button(
          draft.editingPeople ? "Concluir a edição da lista" : "Editar a lista de habituais",
          () => {
            draft.editingPeople = !draft.editingPeople;
            redraw("#edit-people");
          },
          { class: "small", id: "edit-people", "aria-expanded": String(draft.editingPeople) },
        ),
      ),
    el(
      "div",
      { class: "stack tight divided" },
      el("h2", {}, "Convidados desta sessão"),
      draft.guests.length > 0 &&
        el(
          "ul",
          { class: "plain row" },
          draft.guests.map((name, position) =>
            el(
              "li",
              { class: "guest" },
              el("span", {}, name),
              button(
                "Tirar",
                () => {
                  draft.guests.splice(position, 1);
                  redraw("#guest");
                },
                { class: "small", "aria-label": `Tirar o convidado ${name}` },
              ),
            ),
          ),
        ),
      nameField("guest", "Nome do convidado", "Adicionar convidado", addGuest),
    ),
  ].filter(Boolean);
}

/** A name and its button. Enter adds the name instead of going to the next question. */
function nameField(id, label, action, add) {
  const input = el("input", {
    id,
    type: "text",
    autocomplete: "off",
    maxlength: "80",
    onkeydown: (event) => {
      if (event.key !== "Enter" || event.isComposing) return;
      event.preventDefault();
      add(input);
    },
  });
  return el(
    "div",
    { class: "stack tight" },
    el("label", { for: id }, label),
    el("div", { class: "row" }, input, button(action, () => add(input))),
  );
}

// Third question: the excerpt and Claude

function lastStep() {
  const times = el("div", { class: "stack", hidden: !draft.excerpt });
  times.append(
    el("p", { class: "dim small" }, "Use HH:MM:SS ou MM:SS, contados do início de cada gravação. Em branco, vale o começo ou o fim dela."),
    ...draft.recordings.map((recording, position) => {
      const field = (side, label, example) => {
        const id = `${side}-${position}`;
        const input = el("input", {
          id,
          type: "text",
          size: "9",
          autocomplete: "off",
          placeholder: example,
          value: recording[side],
          oninput: () => (recording[side] = input.value),
        });
        return el("div", { class: "stack tight" }, el("label", { for: id }, label), input);
      };
      return el(
        "fieldset",
        {},
        el("legend", {}, recording.name),
        el("div", { class: "row" }, field("start", "Início", "00:00:00"), field("end", "Fim", recording.duration ?? "")),
      );
    }),
  );
  const option = (excerpt, text) =>
    el(
      "label",
      { class: "person" },
      el("input", {
        type: "radio",
        name: "excerpt",
        checked: draft.excerpt === excerpt,
        onchange: () => {
          draft.excerpt = excerpt;
          times.hidden = !excerpt;
        },
      }),
      el("span", {}, text),
    );
  return [
    el(
      "fieldset",
      {},
      el("legend", {}, "O que transcrever"),
      option(false, draft.recordings.length > 1 ? "As gravações inteiras" : "A gravação inteira"),
      option(true, "Só um trecho"),
    ),
    times,
    el(
      "div",
      { class: "stack tight divided" },
      el(
        "label",
        { class: "person" },
        el("input", {
          type: "checkbox",
          checked: draft.useClaude,
          "aria-describedby": "claude-hint",
          onchange: ({ target }) => (draft.useClaude = target.checked),
        }),
        el("span", {}, "Usar o Claude nesta transcrição"),
      ),
      el(
        "p",
        { class: "dim small", id: "claude-hint" },
        "Ele vai sugerir personagens e resolver dúvidas lendo só o texto, nunca o áudio. Esta versão ainda não envia nada: a escolha fica guardada com a transcrição.",
      ),
    ),
  ];
}

window.addEventListener("hashchange", () => state && openView());
follow();
