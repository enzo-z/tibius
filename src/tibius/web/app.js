// A thin layer over the tool: it shows what the tool tells and sends what the user asks.
// Every text goes in as text, never as HTML: names of files and errors come from outside.

const token = document.querySelector("meta[name=token]").content;
const app = document.getElementById("app");
const offline = document.getElementById("offline");
const announcement = document.getElementById("announcement");
const refusal = document.getElementById("refusal");
const confirmation = document.getElementById("confirmation");

let state = null; // as last told by the tool
const wide = window.matchMedia("(min-width: 821px)"); // the same width as in style.css
let menuOpen = wide.matches;
let draft = null; // the transcription being prepared, kept while other views are open
let refreshView = () => {};
let problem = null;
let problemHome = null; // what the problem comes after when it is not about a field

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
    error.field = answer.field;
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
  if (draft?.refusal?.unconfirmed && state.items.some((item) => item.id === draft.id)) entered(draft);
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

/**
 * Shows it beside the field to correct, if there is one on the screen, and takes the user
 * there, unless it comes late and the user is already in another.
 */
function showProblem(message, field, { focus = true } = {}) {
  if (!problem) return;
  if (!field?.checkVisibility()) field = null;
  problemHome ??= problem.previousElementSibling;
  for (const marked of app.querySelectorAll("[aria-describedby~=problem]")) {
    marked.removeAttribute("aria-invalid");
    describe(marked, false);
  }
  problem.textContent = message;
  problem.hidden = !message;
  const place = message && field?.closest(".field");
  (place || problemHome).after(problem);
  if (!message) return;
  if (field) {
    if (field.matches("input")) field.setAttribute("aria-invalid", "true");
    describe(field, true);
    if (focus) field.focus();
  }
  problem.scrollIntoView({ block: "nearest" });
}

/** Takes it away if it is still the one shown, when what it tells is no longer so. */
function forgetProblem(message) {
  if (message && problem?.textContent === message) showProblem("");
}

/** Ties the problem to a field, besides what already describes it. */
function describe(field, problematic) {
  const others = (field.getAttribute("aria-describedby") ?? "")
    .split(" ")
    .filter((id) => id && id !== "problem");
  const ids = problematic ? ["problem", ...others] : others;
  if (ids.length) field.setAttribute("aria-describedby", ids.join(" "));
  else field.removeAttribute("aria-describedby");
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

/**
 * Redraws and leaves the focus where it was, even if its control was redrawn. If its row
 * is gone, the one that took its place gets the focus.
 */
function keepingFocus(redraw) {
  const before = document.activeElement;
  const control = before?.dataset.control;
  const place = before?.closest("aside") ? "aside" : "main";
  const row = before?.closest("[data-key]");
  const keys = [row, row?.nextElementSibling, row?.previousElementSibling].map(
    (node) => node?.dataset.key,
  );
  redraw();
  if (!before || before === document.body || document.activeElement === before) return;
  if (before.isConnected) return before.focus({ preventScroll: true });
  const area = app.querySelector(place) ?? app;
  const rows = [...area.querySelectorAll("[data-key]")];
  const now = keys
    .map((key) => key && rows.find((node) => node.dataset.key === key))
    .find(Boolean);
  const same = control && now?.querySelector(`[data-control="${control}"]`);
  const target = same || now?.querySelector("a, button") || area.querySelector("h1, h2");
  target?.focus({ preventScroll: true });
}

function refresh() {
  if (confirmation.open) return; // what it is about, and its button, stay as they are
  keepingFocus(() => {
    for (const node of app.querySelectorAll("[data-pause]")) drawPause(node);
    drawMenu();
    drawRefusal();
    refreshView();
  });
}

/** Tells, in the other views, what went wrong with the draft meanwhile. */
function drawRefusal() {
  const text = viewOpen().name !== "nova" && draft?.refusal?.elsewhere;
  refusal.hidden = !text;
  if (!text || refusal.drawn === draft.refusal) return;
  refusal.drawn = draft.refusal;
  refusal.replaceChildren(
    `${text} `,
    el("a", { href: "#nova" }, "Voltar a ela"),
  );
}

// Which view is open: #nova, #item/<id> or the list

function viewOpen() {
  const [name, id] = location.hash.slice(1).split("/");
  return { name, id };
}

function openView() {
  const { name, id } = viewOpen();
  const main = el("main");
  problem = el("p", { class: "problem", role: "alert", id: "problem", hidden: true });
  problemHome = null;
  if (!wide.matches) menuOpen = false; // there it covers the view
  const withMenu = name === "nova" || name === "item";
  app.className = withMenu ? "with-menu" : "";
  app.replaceChildren(...(withMenu ? [el("aside", { "aria-label": "Fila" })] : []), main);
  refreshView = () => {};
  if (name === "nova") openDraft(main);
  else if (name === "item") openItem(main, id);
  else openList(main);
  refresh();
  const title = main.querySelector("h1");
  document.title = `${title.textContent} · tibius`;
  title.focus({ preventScroll: true });
  scrollTo(0, 0);
  if (name === "nova") showRefusal();
}

const heading = (text) => el("h1", { tabindex: "-1" }, text);

// The pause, which shows in every view

let stopping = false; // asked, and not answered yet

function pauseButton() {
  const node = el("button", {
    type: "button",
    "data-pause": true,
    "data-control": "pause",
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
  const { id: open } = viewOpen();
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
    entries.push({ key: "pause", data: 0, build: pauseButton });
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
      data: [item.session, item.status, item.state, item.id === open, whichOne(item)],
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
            whichOne(item) && el("span", {}, whichOne(item)),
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

const recordingsOf = (item) =>
  item.recordings.map(({ name, excerpt }) => `${name} (${excerpt})`).join(", ");

/** What tells the item from the others of the same session, if there are any. */
const whichOne = (item) =>
  state.items.some((other) => other.id !== item.id && other.session === item.session)
    ? recordingsOf(item)
    : "";

const nameOf = (item) =>
  whichOne(item) ? `Sessão ${item.session}, ${whichOne(item)}` : `Sessão ${item.session}`;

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
          data: [item, whichOne(item), canceling.has(item.id), neighbor(item, -1), neighbor(item, 1)],
          build: () => itemLine(item),
        })),
      );
    }
  };
}

function itemLine(item) {
  const names = whichOne(item) || item.recordings.map(({ name }) => name).join(", ");
  return el(
    "li",
    { class: "line" },
    el("h3", {}, el("a", { href: `#item/${item.id}`, "data-control": "open" }, `Sessão ${item.session}`)),
    el(
      "div",
      { class: "stack tight" },
      statusOf(item),
      item.error && el("p", { class: "bad text" }, item.error),
      el("p", { class: "dim small" }, `${plural(item.recordings.length, "gravação", "gravações")}: ${names}`),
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

const canceling = new Set(); // the ids of the items: an engine may take a while to end

function itemActions(item) {
  const name = nameOf(item);
  const row = el("div", { class: "row end" });
  const ended = item.state === "done" || item.state === "failed";
  if (canceling.has(item.id)) {
    row.append(
      button(ended ? "Tirando…" : "Cancelando…", () => {}, { off: true, class: "small", "data-control": "cancel" }),
    );
    return row;
  }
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
  const verb = ended ? "Tirar da fila" : "Cancelar";
  row.append(
    button(
      verb,
      async () => {
        const sure = await confirm({
          title: `${verb} a ${name}?`,
          text: "As gravações não são apagadas. O que já foi feito fica guardado e é aproveitado se você adicionar os mesmos trechos de novo.",
          yes: ended ? "Tirar da fila" : "Cancelar o item",
          no: "Manter na fila",
        });
        if (!sure) return;
        canceling.add(item.id);
        refresh();
        await attempt(async () => {
          try {
            await call("/api/items/cancel", { id: item.id });
          } finally {
            canceling.delete(item.id);
          }
        }, `${name} saiu da fila.`);
        refresh();
      },
      { class: "small", "data-control": "cancel", "aria-label": `${verb}: ${name}` },
    ),
  );
  return row;
}

function confirm({ title, text, yes, no }) {
  const part = (name) => document.getElementById(`confirmation-${name}`);
  part("title").textContent = title;
  part("text").textContent = text;
  part("yes").textContent = yes;
  part("no").textContent = no;
  return new Promise((resolve) => {
    // without waiting for the event of closing, which a tab that is not showing delays
    const answer = (sure) => () => {
      confirmation.close();
      resolve(sure);
    };
    part("yes").onclick = answer(true);
    part("no").onclick = answer(false);
    confirmation.onclose = () => resolve(false); // with Esc
    confirmation.showModal();
  });
}

// One item

const STEP_STATES = {
  done: "concluída",
  current: "em andamento",
  stopped: "interrompida, recomeça aqui",
  failed: "falhou",
  alongside: "junto com a transcrição",
  pending: "a fazer",
};

function openItem(main, id) {
  const title = heading("Item da fila");
  const body = el("div", { class: "stack" });
  main.append(el("a", { href: "#" }, "← Transcrições"), problem, title, body);
  refreshView = () => {
    const item = state.items.find((one) => one.id === id);
    const text = item ? `Sessão ${item.session}` : "Item da fila";
    if (title.textContent !== text) title.textContent = text;
    keep(body, [
      item
        ? {
            key: "item",
            data: [item, whichOne(item), canceling.has(item.id), state.paused, state.pausing, neighbor(item, -1), neighbor(item, 1)],
            build: () => itemDetails(item),
          }
        : { key: "gone", data: 0, build: () => el("p", {}, "Este item não está mais na fila.") },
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
      el("p", {}, "“Tentar de novo” aproveita as etapas já concluídas."),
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
  suggesting: 0, // how many times the session was looked for in the names
  choosing: false,
  reading: null, // the choice whose recordings are being read, after the window closed
  people: state.participants, // as shown here, whatever another tab does
  absent: new Set(),
  guests: [],
  typed: { usual: "", guest: "" }, // names not added yet
  editingPeople: false,
  excerpt: false,
  useClaude: true,
  sending: false,
  refusal: null, // why it did not enter the queue, or the recordings were not chosen
  id: null, // of the request that was sent, and of the item it becomes
  content: null, // what was sent in it
  unanswered: false, // whether something was sent and may have entered without notice
});

const isFilled = ({ choosing, recordings, sessionTyped, absent, guests, typed }) =>
  choosing || recordings.length || sessionTyped || absent.size || guests.length || typed.usual || typed.guest;

const QUESTIONS = [
  ["Gravações e sessão", "Quais gravações?"],
  ["Presença", "Quem estava na mesa?"],
  ["Trecho e Claude", "Alguma coisa diferente desta vez?"],
];

let drawDraft = () => {};

function openDraft(main) {
  draft ??= newDraft();
  if (!draft.people.length) draft.editingPeople = true;
  const steps = el("ol", { class: "plain questions", "aria-label": "Perguntas" });
  const title = heading("");
  const form = el("form", {
    novalidate: true,
    onsubmit: (event) => {
      event.preventDefault();
      if (draft.step < 2) goTo(draft.step + 1);
      else if (isReadyFor(draft.step)) enqueue();
    },
    oninput: () => {
      draft.refusal = null;
      if (!problem.hidden) showProblem("");
    },
  });
  main.append(el("a", { href: "#" }, "← Transcrições"), steps, title, problem, form);

  /** If something is missing before the step, goes there and tells. */
  function isReadyFor(step) {
    for (let passed = 0; passed < step; passed++) {
      const missing = [missingInRecordings, missingInPeople][passed]();
      if (!missing) continue;
      if (draft.step !== passed) draw(passed);
      showProblem(missing.text, form.querySelector(missing.at));
      return false;
    }
    return true;
  }

  function goTo(step) {
    draft.refusal = null;
    if (!isReadyFor(step)) return;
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
    const next = step < 2 ? "Continuar" : draft.sending ? "Conferindo as gravações…" : "Transcrever";
    form.replaceChildren(
      el("div", { class: "card" }, [recordingsStep, peopleStep, lastStep][step]()),
      el(
        "div",
        { class: "row apart" },
        step ? button("Voltar", () => goTo(step - 1)) : el("span"),
        el("button", { type: "submit", class: "primary" }, next),
      ),
    );
    // what was sent can be neither changed nor sent again before the answer
    steps.inert = form.inert = draft.sending;
  }

  drawDraft = () => draw(draft.step);
  drawDraft();
}

const STILL_READING = "As gravações escolhidas ainda estão sendo lidas. Espere terminar ou desista da leitura.";
const STILL_OPEN = "A janela de escolha ainda está aberta. Escolha as gravações nela ou feche-a antes de continuar.";

function missingInRecordings() {
  if (draft.reading) return { text: STILL_READING, at: "#give-up" };
  if (draft.choosing) return { text: STILL_OPEN, at: "#choose" };
  if (!draft.recordings.length) return { text: "Escolha ao menos uma gravação.", at: "#choose" };
  if (draft.recordings.some((recording) => recording.error))
    return { text: "Tire da lista as gravações que não podem ser lidas.", at: "li:has(.bad) [data-control=remove]" };
  if (!/^\s*[0-9]{1,4}\s*$/.test(draft.session))
    return { text: "Informe o número da sessão, só com algarismos, como 37.", at: "#session" };
}

function missingInPeople() {
  return (
    nameLeft(draft, "usual", "Adicionar") ??
    nameLeft(draft, "guest", "Adicionar convidado") ??
    (present(draft).length || draft.guests.length
      ? undefined
      : { text: "Marque ao menos uma pessoa que estava na sessão.", at: "input" })
  );
}

/** A name that was typed and not added, which would be lost without notice. */
function nameLeft({ typed }, field, action) {
  const name = plainName(typed[field]);
  if (name) return { text: `“${name}” ainda não foi adicionado. Use “${action}” ou apague o nome.`, at: `#${field}` };
}

const present = ({ people, absent }) => people.filter((name) => !absent.has(name));

const contentOf = ({ recordings, excerpt, session, people, absent, guests, useClaude }) => ({
  recordings: recordings.map(({ path, start, end }) => ({
    path,
    start: excerpt ? start : "",
    end: excerpt ? end : "",
  })),
  session,
  present: present({ people, absent }),
  absent: people.filter((name) => absent.has(name)),
  guests,
  use_claude: useClaude,
});

async function enqueue() {
  const sent = draft;
  const content = contentOf(sent);
  const written = JSON.stringify(content);
  if (sent.content !== written) {
    // the same content goes with the same id, and the tool does not add it twice
    sent.content = written;
    sent.id = crypto.randomUUID().replaceAll("-", "");
  }
  sent.refusal = null;
  sent.sending = true;
  drawDraft();
  announce("Conferindo as gravações…");
  try {
    await call("/api/items", { id: sent.id, ...content });
    await update().catch(() => {});
    entered(sent); // only now, so that until here this is the one that opens
  } catch (error) {
    sent.sending = false;
    if (error instanceof Unreachable) {
      const text = "A ferramenta não respondeu, e não dá para saber se a transcrição entrou na fila. Use “Transcrever” de novo: se ela já entrou, não será repetida.";
      sent.unanswered = true;
      sent.refusal = { text, elsewhere: text, unconfirmed: true };
      await update().catch(() => {}); // it may show that it entered
      if (draft !== sent) return;
    } else if (error.status === 403 && sent.unanswered) {
      // refused before looking at the queue: it tells nothing about what was sent before
      const text = `Não dá para saber se a transcrição que você preparou entrou na fila. ${error.message} Depois, confira na lista antes de prepará-la de novo.`;
      sent.refusal = { text, elsewhere: text, unconfirmed: true };
    } else {
      sent.refusal = {
        text: error.message,
        elsewhere: `A transcrição que você preparou não entrou na fila. ${error.message}`,
        recording: error.field && sent.recordings[error.field.recording],
        side: error.field?.side,
      };
    }
    if (viewOpen().name === "nova") openView();
    else refresh();
  }
}

function entered(sent) {
  draft = null;
  announce("O item entrou na fila.");
  // not over another view that was opened meanwhile
  if (viewOpen().name === "nova") location.hash = `item/${sent.id}`;
}

function showRefusal() {
  if (!draft.refusal) return;
  const { text, recording, side } = draft.refusal;
  const field = recording && `${side}-${draft.recordings.indexOf(recording)}`;
  showProblem(text, field && document.getElementById(field));
}

// First question: recordings and session

let drawRecordings = () => {};

function recordingsStep() {
  const chosen = draft; // the window of files may outlive this draft
  const list = el("ol", { class: "plain", id: "recordings" });
  const order = el("p", { class: "dim small" }, "A ordem da lista é a ordem da sessão.");
  const waiting = el("p", { class: "notice", role: "status" });
  const giveUp = button(
    "Desistir da leitura",
    () => attempt(() => call("/api/choice/give-up", { id: chosen.reading })),
    { id: "give-up" },
  );
  const choose = button("", () => chooseRecordings(chosen), { id: "choose" });
  const hint = el("p", { class: "dim small", id: "session-hint" });
  const taken = el("p", { class: "notice", id: "session-taken", role: "status" });
  const session = el("input", {
    id: "session",
    type: "text",
    inputmode: "numeric",
    autocomplete: "off",
    maxlength: "4",
    size: "5",
    "aria-describedby": "session-hint session-taken",
    value: chosen.session,
    oninput: () => {
      chosen.session = session.value;
      chosen.sessionTyped = session.value.trim() !== "";
      drawTaken();
    },
  });

  const drawTaken = () => {
    const number = chosen.session.trim() && Number(chosen.session);
    const same = state.items.filter((item) => item.session === number);
    taken.hidden = !same.length;
    const text = same.length
      ? `A sessão ${number} já está na fila, com ${same.map(recordingsOf).join("; ")}. Se continuar, ela terá mais um item.`
      : "";
    if (taken.textContent !== text) taken.textContent = text;
  };
  refreshView = drawTaken;

  drawRecordings = () => {
    const { recordings } = chosen;
    choose.textContent = recordings.length ? "Adicionar gravações…" : "Escolher gravações…";
    if (chosen.choosing) choose.setAttribute("aria-disabled", "true");
    else choose.removeAttribute("aria-disabled");
    waiting.hidden = !chosen.choosing;
    giveUp.hidden = !chosen.reading;
    const text = chosen.reading
      ? "Lendo as gravações escolhidas. Se demorar demais, verifique o disco ou desista: as que já foram lidas ficam."
      : chosen.choosing
        ? "Escolha os arquivos na janela do Windows que se abriu. Se ela não aparecer, procure-a na barra de tarefas."
        : "";
    if (waiting.textContent !== text) waiting.textContent = text;
    list.hidden = recordings.length === 0;
    order.hidden = recordings.length < 2;
    hint.textContent = chosen.hint;
    if (session.value !== chosen.session) session.value = chosen.session;
    drawTaken();
    keepingFocus(() =>
      keep(
        list,
        recordings.map((recording, position) => ({
          key: recording.path,
          data: [recording.duration, recording.error, position, recordings.length],
          build: () => recordingLine(chosen, recording, position),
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
    giveUp,
    el("div", { class: "stack tight field" }, el("label", { for: "session" }, "Número da sessão"), el("div", {}, session), hint),
    taken,
  ];
}

function recordingLine(chosen, recording, position) {
  const count = chosen.recordings.length;
  const move = (step) => () => {
    const [moved] = chosen.recordings.splice(position, 1);
    chosen.recordings.splice(position + step, 0, moved);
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
            off: !chosen.recordings[position + step],
            class: "small",
            "data-control": `move${step}`,
            "aria-label": `Pôr ${recording.name} ${where}`,
            title: `Pôr ${where}`,
          }),
        ),
      button(
        "Tirar",
        () => {
          showProblem("");
          chosen.refusal = null;
          chosen.recordings.splice(position, 1);
          drawRecordings();
          if (!chosen.recordings.length) document.getElementById("choose").focus();
          suggestSession(chosen);
        },
        { class: "small", "data-control": "remove", "aria-label": `Tirar ${recording.name}` },
      ),
    ),
  );
}

async function chooseRecordings(chosen) {
  showProblem("");
  chosen.refusal = null;
  chosen.choosing = true;
  drawRecordings();
  try {
    const { id } = await call("/api/choice", {});
    let choice;
    do {
      await new Promise((resolve) => setTimeout(resolve, 300));
      choice = await call("/api/choice");
      if (choice.id !== id) throw new Error("A escolha foi refeita em outra aba. Escolha de novo.");
      if (choice.reading && !chosen.reading) {
        chosen.reading = id;
        forgetProblem(STILL_OPEN);
        drawRecordings();
      }
    } while (choice.open);
    if (choice.error) throw new Error(choice.error);
    for (const { path, folder, name, duration, error } of choice.recordings) {
      const recording = { path, folder, name, duration, error, start: "", end: "" };
      const known = chosen.recordings.findIndex((one) => one.path.toLowerCase() === path.toLowerCase());
      if (known < 0) chosen.recordings.push(recording);
      else if (chosen.recordings[known].error) chosen.recordings[known] = recording;
    }
    await suggestSession(chosen);
  } catch (error) {
    if (draft === chosen && viewOpen().name === "nova") showProblem(error.message);
    else chosen.refusal = { text: error.message, elsewhere: `As gravações não foram escolhidas. ${error.message}` };
  } finally {
    chosen.choosing = false;
    chosen.reading = null;
    forgetProblem(STILL_OPEN);
    forgetProblem(STILL_READING);
    if (document.activeElement?.id === "give-up") document.getElementById("choose").focus();
    drawRecordings();
  }
}

async function suggestSession(chosen) {
  const asked = ++chosen.suggesting;
  const names = chosen.recordings.map(({ name }) => name);
  let number = null;
  let found = null;
  try {
    if (names.length) ({ number, found } = await call("/api/suggestion", { names }));
  } catch {
    // the user can tell the number, and the hint asks for it
  }
  if (asked !== chosen.suggesting) return; // the recordings are others by now
  chosen.hint = !names.length
    ? ""
    : !found
      ? "Não foi possível ver a sessão pelo nome da gravação. Informe o número."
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

const LONGEST_NAME = 80; // as in session.py

/** Without what does not show, as in session.py. */
const plainName = (name) =>
  name
    .replace(/[\p{Default_Ignorable_Code_Point}\u2800]/gu, "")
    .normalize("NFC")
    .trim()
    .replace(/\s+/g, " ");

const peopleUnderway = new Set(); // the changes to the usual ones not answered yet
let peopleAsked = 0;
let peopleShown = 0;
let drawPeople = () => {};

function peopleStep() {
  const chosen = draft; // an answer may come when it is no longer the one being prepared
  chosen.people = state.participants;
  const area = el("div", { class: "stack" });
  // only what changed is redrawn: the user may be typing when the answer comes
  drawPeople = () =>
    keepingFocus(() => {
      keep(area, peopleParts());
      const guests = area.querySelector("#guests");
      guests.hidden = !chosen.guests.length;
      keep(guests, chosen.guests.map((name) => ({ key: `guest:${name}`, data: 0, build: () => guestLine(name) })));
    });

  const changePeople = async (path, name, done, field) => {
    showProblem("");
    const change = JSON.stringify([path, name]);
    if (peopleUnderway.has(change)) return;
    peopleUnderway.add(change);
    const number = ++peopleAsked;
    try {
      const { participants } = await call(path, { name });
      if (number > peopleShown) {
        peopleShown = number;
        state.participants = chosen.people = participants;
      }
      done();
      drawPeople(); // the one on the screen, if the user left and came back
    } catch (error) {
      const active = document.activeElement;
      const input = field && document.getElementById(field);
      const free = active === document.body || input?.closest(".field").contains(active);
      showProblem(error.message, input, { focus: free });
    } finally {
      peopleUnderway.delete(change);
    }
  };
  const addUsual = (input) => {
    const name = input.value;
    input.focus();
    changePeople(
      "/api/participants/add",
      name,
      () => {
        if (chosen.typed.usual !== name) return; // the next name is already being typed
        forgetProblem(nameLeft(chosen, "usual", "Adicionar")?.text);
        chosen.typed.usual = "";
        const now = document.getElementById("usual");
        if (now) now.value = "";
      },
      "usual",
    );
  };
  const addGuest = (input) => {
    const name = plainName(input.value);
    const taken = [...chosen.people, ...chosen.guests].map((one) => plainName(one).toLowerCase());
    const length = [...name].length;
    if (!/[\p{L}\p{N}]/u.test(name))
      return showProblem("Escreva o nome do convidado, com ao menos uma letra.", input);
    if (length > LONGEST_NAME)
      return showProblem(`O nome tem ${length} caracteres, e o máximo é ${LONGEST_NAME}. Encurte-o.`, input);
    if (taken.includes(name.toLowerCase())) return showProblem(`“${name}” já está na lista.`, input);
    showProblem("");
    chosen.guests.push(name);
    chosen.typed.guest = input.value = "";
    input.focus();
    drawPeople();
  };
  const guestLine = (name) =>
    el(
      "li",
      { class: "guest" },
      el("span", {}, name),
      button(
        "Tirar",
        () => {
          showProblem("");
          chosen.guests.splice(chosen.guests.indexOf(name), 1);
          drawPeople();
          if (!chosen.guests.length) document.getElementById("guest").focus();
        },
        { class: "small", "data-control": "remove", "aria-label": `Tirar o convidado ${name}` },
      ),
    );

  const usualPeople = (names) =>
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
                { "data-key": `person:${name}` },
                el(
                  "label",
                  { class: "person" },
                  el("input", {
                    type: "checkbox",
                    "data-control": "present",
                    checked: !chosen.absent.has(name),
                    onchange: ({ target }) =>
                      target.checked ? chosen.absent.delete(name) : chosen.absent.add(name),
                  }),
                  el("span", {}, name),
                ),
                chosen.editingPeople &&
                  button(
                    "Tirar",
                    () => changePeople("/api/participants/remove", name, () => chosen.absent.delete(name)),
                    { class: "small", "data-control": "remove", "aria-label": `Tirar ${name} dos participantes habituais` },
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
        );
  const editButton = () =>
    el(
      "div",
      {},
      button(
        chosen.editingPeople ? "Concluir a edição da lista" : "Editar a lista de habituais",
        () => {
          showProblem("");
          const left = nameLeft(chosen, "usual", "Adicionar");
          if (left) return showProblem(left.text, document.querySelector(left.at));
          chosen.editingPeople = !chosen.editingPeople;
          drawPeople();
        },
        { class: "small", "data-control": "edit", "aria-expanded": String(chosen.editingPeople) },
      ),
    );
  const peopleParts = () => {
    const { people, editingPeople } = chosen;
    return [
      { key: "people", data: [people, editingPeople], build: () => usualPeople(people) },
      editingPeople && {
        key: "usual",
        data: 0,
        // in its own element: what `keep` does not know in the area, as a problem, it removes
        build: () => el("div", {}, nameField("usual", "Novo participante habitual", "Adicionar", addUsual)),
      },
      people.length > 0 && { key: "edit", data: editingPeople, build: editButton },
      {
        key: "guests",
        data: 0,
        build: () =>
          el(
            "div",
            { class: "stack tight divided" },
            el("h2", {}, "Convidados desta sessão"),
            el("ul", { class: "plain row", id: "guests" }),
            nameField("guest", "Nome do convidado", "Adicionar convidado", addGuest),
          ),
      },
    ].filter(Boolean);
  };
  drawPeople();
  return [area];
}

/** A name and its button. Enter adds the name instead of going to the next question. */
function nameField(id, label, action, add) {
  const input = el("input", {
    id,
    type: "text",
    autocomplete: "off",
    value: draft.typed[id],
    oninput: () => (draft.typed[id] = input.value),
    onkeydown: (event) => {
      if (event.key !== "Enter" || event.isComposing) return;
      event.preventDefault();
      add(input);
    },
  });
  return el(
    "div",
    { class: "stack tight field" },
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
        el("div", { class: "row field" }, field("start", "Início", "00:00:00"), field("end", "Fim", recording.duration ?? "")),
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
window.addEventListener("beforeunload", (event) => {
  if (draft && isFilled(draft)) event.preventDefault(); // the browser asks for confirmation
});

function setMenuOpen(open) {
  if (!state || menuOpen === open) return;
  menuOpen = open;
  refresh();
}
wide.addEventListener("change", () => setMenuOpen(wide.matches));
// in a narrow window the menu covers the view, and leaves like a dialog
document.addEventListener("click", (event) => {
  const inside = event.composedPath().includes(app.querySelector("aside"));
  if (!wide.matches && !(inside && !event.target.closest("a"))) setMenuOpen(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || wide.matches || !menuOpen || confirmation.open) return;
  setMenuOpen(false);
  app.querySelector("aside [data-control=toggle]")?.focus();
});
follow();
