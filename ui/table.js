const suitIcon = {clubs: "club", diamonds: "diamond", hearts: "heart", spades: "spade"};
const presets = [["min", "Min raise"], ["half", "1/2 pot"], ["three_quarters", "3/4 pot"], ["pot", "Pot"], ["max", "All in"]];

function esc(value) {
  return String(value).replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[character]);
}
function icon(name) { return `<i class="bi bi-${name}" aria-hidden="true"></i>`; }
function hint(key) { return `<kbd aria-hidden="true">${key}</kbd>`; }
function signed(number, precision = 0) { return `${number > 0 ? "+" : ""}${number.toFixed(precision)}`; }
function percent(number) { return `${(number * 100).toFixed(1)}%`; }
function card(face) {
  if (!face) return '<span class="card back" role="img" aria-label="Hidden opponent card"></span>';
  const red = face.suit === "diamonds" || face.suit === "hearts";
  return `<span class="card ${red ? "red" : ""}" role="img" aria-label="${esc(face.name)}">
    <b>${esc(face.rank)}</b>${icon(`suit-${suitIcon[face.suit]}-fill`)}</span>`;
}
function eventList(events) {
  return `<ol class="events">${events.map(e => `<li><small>${esc(e.street)}</small><span>${esc(e.text)}</span></li>`).join("")}</ol>`;
}
function valueRows(d) {
  return `<dl class="ev">${d.values.map(v =>
    `<div class="${v.chosen ? "chosen" : ""}"><dt>${esc(v.label)} ${v.chosen ? icon("check-lg") : ""}</dt><dd>${signed(v.value, 2)}</dd></div>`).join("")}</dl>`;
}
function decisionDetails(d) {
  const deals = d.exact ? `${d.trials.toLocaleString()} opponent hands (exact)` : `${d.trials.toLocaleString()} sampled deals`;
  return `<article class="past-decision"><h3>${esc(d.street)} · ${esc(d.choice)}</h3><p>${esc(d.mode)} · ${percent(d.win)} win · ${percent(d.tie)} tie · ${deals}</p>
    ${d.values.length ? `<h4>Expected net chips</h4>${valueRows(d)}` : ""}
    ${d.fold == null ? "" : `<p>Estimated fold chance facing the AI’s wager · ${percent(d.fold)}</p>`}</article>`;
}
function chipCount(n) { return `${n} ${n === 1 ? "chip" : "chips"}`; }
function decisionReview(d, showEvidence) {
  const a = d.analysis;
  const notes = a.range_notes || [];
  const read = a.opponent;
  const shown = showEvidence && a.similar_showdowns;
  let history = shown ? `<p class="demo-evidence">The simulated player showed a hand in the weaker half on <strong>${shown.weak} of ${shown.total}</strong> recent, comparable ${esc(d.street.toLowerCase())} wagers that reached showdown.</p>` : "";
  if (showEvidence && a.to_call === 0 && read?.scouting && read.street_replies) {
    history = `<p class="demo-evidence">The player folded to <strong>${read.street_folds} of ${read.street_replies}</strong> earlier ${esc(d.street.toLowerCase())} opening bets.
      The AI now gives this bet a <strong>${percent(d.fold)}</strong> chance of winning the pot immediately.
      At its scouting fold estimate of ${percent(read.scouting.fold)} for opening bets, the same bet would be worth ${signed(read.scouting.value, 2)} chips.</p>`;
  }
  const stats = [["Win", d.win], ["Tie", d.tie], ["Loss", d.loss ?? a.losses / d.trials]];
  const deals = d.exact ? `All ${d.trials.toLocaleString()} possible opposing hands` :
    `${d.trials.toLocaleString()} simulated deals from the unseen cards`;
  const odds = `<div class="odds-grid">${stats.map(([label, probability]) =>
    `<div><span>${label}</span><b>${percent(probability)}</b></div>`).join("")}</div>
    <p class="sample">${deals} · ${notes.length ? "Unweighted outcomes included " : ""}${a.wins.toLocaleString()} wins, ${a.ties.toLocaleString()} ties, ${a.losses.toLocaleString()} losses.</p>`;
  const range = notes.length ? `<section class="range-read"><h4>How the AI read your bets</h4>
    <p>Against a random hand, its equity was <strong>${percent(a.uniform_equity)}</strong>. Weighting possible hands by your bets gave it <strong>${percent(a.equity)}</strong>.</p>
    <details><summary>Bet sizes and earlier hands</summary>${notes.map(note => `<p>${esc(note)}</p>`).join("")}</details></section>` : "";
  const price = a.break_even == null ? "" : ` Calling ${chipCount(a.to_call)} needed <strong>${percent(a.break_even)} equity</strong> to break even.`;
  return `<article class="review-step">
    <h3>Why this move?</h3><p class="reason">${esc(a.reason)}</p>${history}
    <dl class="situation"><div><dt>Board before the move</dt><dd>${a.board.length ? esc(a.board.join("  ")) : "No community cards"}</dd></div>
      <div><dt>Pot before move</dt><dd>${chipCount(a.pot)}</dd></div><div><dt>Price to call</dt><dd>${chipCount(a.to_call)}</dd></div></dl>
    ${d.values.length ? `<h4>Expected net chips</h4><div class="review-values">${valueRows(d)}</div>
      <p class="sample">The AI expected to win ${percent(a.equity)} of the pot, counting half for a tie.${price}</p>${range}` : ""}
    ${read ? `<section class="fold-read"><h4>Fold prediction · ${esc(read.wager)}</h4>
      <p><strong>${percent(d.fold)} chance you would fold.</strong> ${esc(read.source)}</p>
      <p class="sample">A fold earns ${signed(read.fold_net)} chips. If you call, the estimated net is ${signed(read.call_net, 2)} chips. The AI weights those outcomes by their probabilities.</p></section>` : ""}
    ${a.reply ? `<p class="reply"><strong>What the AI learned</strong> ${esc(a.reply)}</p>` : ""}
    ${d.values.length ? `<details class="review-odds"><summary>Showdown estimate and simulation results</summary>${odds}</details>` :
      `<h4>Showdown estimate</h4>${odds}<p class="legal-options">Moves considered · ${a.legal.map(esc).join(" / ")}</p>`}
  </article>`;
}
function reviewBody(hand, stepIndex, checkpoint) {
  const {review, decisions} = hand;
  const summary = `<section class="review-outcome"><div class="review-cards" role="group" aria-label="Revealed AI hole cards">
    ${review.cards.map(card).join("")}</div><div><p class="review-label">AI hole cards</p><h3>${esc(hand.summary)}</h3>
    <p>${esc(review.ending)} · ${esc(review.mode)} mode${checkpoint ? ` · ${esc(checkpoint.name)}` : ""}</p>
    ${review.replies ? `<p>${review.replies} ${review.replies === 1 ? "reply" : "replies"} recorded for learning</p>` : ""}</div></section>`;
  if (!decisions.length) return summary + `<p class="no-decision">${checkpoint ? "The hand ended before the AI faced another decision in this saved position." : "The hand ended before the AI had a betting decision. Posting a blind is automatic."}</p>`;
  const d = decisions[stepIndex];
  const picker = `<div class="review-picker"><label for="review-decision">Decision ${stepIndex + 1} of ${decisions.length}</label>
    <div><button type="button" data-do="prev-step" aria-label="Previous AI decision" ${stepIndex === 0 ? "disabled" : ""}>Previous</button>
    <select id="review-decision" aria-label="Choose an AI decision">${decisions.map((item,i) =>
      `<option value="${i}" ${i === stepIndex ? "selected" : ""}>${i + 1}. ${esc(item.street)} · ${esc(item.choice)}</option>`).join("")}</select>
    <button type="button" data-do="next-step" aria-label="Next AI decision" ${stepIndex === decisions.length - 1 ? "disabled" : ""}>Next</button></div></div>`;
  return summary + (checkpoint && decisions.length === 1 ? "" : picker) + decisionReview(d, checkpoint);
}

export default function render({parentElement, data: game, setTriggerValue}) {
  const root = parentElement.querySelector(".room");
  if (!root || !game) return;
  // Streamlit can render a new revision into the same mounted DOM.
  parentElement.holdemCleanup?.();
  const ui = parentElement.holdemTable ||= {
    revision: null, pending: null, editor: false, amount: "",
    panel: "", tab: "log", opener: null, preset: "", expiresAt: 0
  };
  const q = selector => root.querySelector(selector);
  const panel = q("#panel");
  const running = game.status === "playing";
  const turn = running && !game.finished;
  const timed = game.clock.enabled !== false;
  const switched = ["load_demo", "return_game"].includes(ui.pending);
  const aggression = "raise" in game.actions ? "raise" : "bet";
  const limits = game.sizing;
  const bb = game.blinds[1];
  const nextDeal = game.rebuy ? "Rebuy and deal next hand" : "Deal next hand";

  if (ui.revision !== game.revision) {
    if (ui.pending !== "extra") ui.editor = false;
    if (switched || ["stop", "new", "next"].includes(ui.pending)) ui.panel = "";
    if (switched) ui.completedHand = null;
    ui.revision = game.revision;
  }
  if (game.review && ui.completedHand !== game.number) {
    ui.completedHand = game.number;
    if (!ui.panel) {
      ui.panel = "review";
      ui.opener = "review";
      ui.reviewNumber = game.number;
      ui.step = Math.max(0, game.decisions.length - 1);
    }
  }
  if (!game.finished) ui.completedHand = null;
  ui.pending = null;
  ui.expiresAt = performance.now() + game.clock.seconds * 1000;
  if (!turn || !limits) ui.editor = false;

  function send(op, fields = {}) {
    if (ui.pending) return;
    ui.pending = op;
    root.setAttribute("aria-busy", "true");
    setTriggerValue("command", {revision: game.revision, op, ...fields});
  }

  function seatMarkup(seat, human) {
    const cards = seat.cards.length ? seat.cards.map(card).join("") : card(null) + card(null);
    const showRank = seat.hand_name && (game.finished || human);
    return `<div class="seat-tokens">
      ${seat.dealer ? '<span class="dealer" title="Dealer button" aria-label="Dealer button">D</span>' : ""}
      ${seat.bet ? `<strong class="wager" title="Street contribution">${seat.bet}</strong>` : ""}</div>
      <div class="seat-identity ${human && turn ? "active" : ""}">
        <div class="hole" role="group" aria-label="${human ? "Your" : "AI"} hole cards">${cards}</div>
        <div class="seat-label"><strong>${human ? "You" : "Poker AI"}</strong><b aria-label="${seat.stack} chips">${seat.stack}</b></div>
        ${seat.winner ? '<span class="winner-tag">Winner</span>' : ""}
        ${showRank ? `<span class="rank-tag">${esc(seat.hand_name)}</span>` : ""}
      </div>`;
  }

  function renderTable() {
    root.setAttribute("aria-busy", "false");
    q("#hand-meta").textContent = `Hand ${game.number} · ${game.showdown ? "Showdown" : game.phase}`;
    q("#blinds").textContent = `NLH ~ ${game.blinds.join(" / ")}`;
    const demos = q(".demo-launch");
    if (demos) demos.hidden = !game.demo_options;
    const sessionButton = q(".stop-game");
    sessionButton.disabled = !running && !game.demo;
    sessionButton.dataset.do = game.demo ? "return-game" : "stop";
    sessionButton.setAttribute("aria-label", game.demo ? "Return to my game" : "Stop game");
    sessionButton.innerHTML = game.demo ? '<span aria-hidden="true">←</span> Return to my game' : `${icon("stop-fill")} Stop game`;
    q("#pot").innerHTML = `<span class="pot-caption">${game.finished ? "Awarded pot" : "Pot"}</span><b>${game.collected}</b>
      ${game.pot !== game.collected ? `<span class="pot-total">total <strong>${game.pot}</strong></span>` : ""}`;
    q("#pot").setAttribute("aria-label", `Pot ${game.collected}, total ${game.pot} chips`);
    q("#board").innerHTML = game.board.map(card).join("");
    q("#ai-seat").innerHTML = seatMarkup(game.seats[1], false);
    q("#human-seat").innerHTML = seatMarkup(game.seats[0], true);

    const callout = q("#ai-callout");
    const move = game.ai_moves.at(-1);
    callout.hidden = !move;
    if (move) {
      const previous = game.ai_moves.at(-2);
      callout.dataset.kind = move.kind;
      const key = `${game.number}/${game.history.length}/${move.text}`;
      if (callout.dataset.move !== key) {
        callout.dataset.move = key;
        callout.innerHTML = `<span class="move-by">Poker AI <span>· ${esc(move.street)}</span></span>
          <strong>${esc(move.text)}</strong>${previous ? `<small>Earlier · ${esc(previous.street)} · ${esc(previous.text)}</small>` : ""}`;
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
          callout.animate([{opacity: .45, scale: .96}, {opacity: 1, scale: 1}], {duration: 240});
      }
    }
    const last = game.decisions.at(-1);
    const progress = game.demo ? `${game.demo.name} · ${game.number - 1} prior hands` : game.progress;
    const prompt = game.demo?.suggested_action === "check" ? "You act first on the river. Check to give the AI the option to bet." :
      game.demo?.bluff ? `Your straight draw missed. Try betting ${game.demo.bluff} chips into the ${game.pot}-chip pot.` :
      game.finished ? "The hand ended before the AI acted from this position." : "Waiting for the AI’s first decision.";
    q("#strategy").innerHTML = `<div class="read-mode"><strong>${esc(game.mode)}</strong><span>${esc(progress)}</span></div>` +
      (!last ? `<p class="read-idle">${esc(prompt)}</p>` :
        `<div class="read-line"><span>Last move <b>${esc(last.choice)}</b></span><span>${last.values.length ? "Expected net chips" : `Win <b>${percent(last.win)}</b> · Tie ${percent(last.tie)}`}</span></div>
        ${last.values.length ? valueRows(last) : ""}`);
  }

  function editorMarkup() {
    const label = aggression === "bet" ? "Your bet" : "Raise to";
    return `<form class="sizer" novalidate>
      <div class="amount-box"><label for="amount">${label}</label><div class="amount-field">
        <input id="amount" type="number" inputmode="numeric" min="${limits.min}" max="${limits.max}" step="1" required value="${esc(ui.amount)}" aria-describedby="amount-error">
        <small id="bb-amount"></small></div></div>
      <div class="sizing-tools"><div class="presets">${presets.map(([key, text]) =>
        `<button type="button" data-do="preset" data-preset="${key}">${key === "min" && aggression === "bet" ? "Min bet" : text}</button>`).join("")}</div>
        <div class="slider-row"><button type="button" data-do="minus" aria-label="Decrease bet by one chip">${icon("dash-lg")}</button>
        <input id="slider" aria-label="Bet size in chips" type="range" min="${limits.min}" max="${limits.max}" step="1">
        <button type="button" data-do="plus" aria-label="Increase bet by one chip">${icon("plus-lg")}</button></div></div>
      <button type="button" class="back" data-do="back">Back ${hint("Esc")}</button>
      <button class="submit-wager" data-do="submit" type="submit">${aggression === "bet" ? "Bet" : "Raise"}</button>
      <small id="amount-error" role="status"></small></form>`;
  }

  function refreshAmount() {
    const input = q("#amount");
    if (!input) return;
    const value = input.valueAsNumber;
    const valid = Number.isInteger(value) && value >= limits.min && value <= limits.max;
    ui.amount = input.value;
    const slider = q("#slider");
    slider.value = Number.isFinite(value) ? Math.min(limits.max, Math.max(limits.min, value)) : limits.min;
    q("#bb-amount").textContent = Number.isFinite(value) ? `${value / bb} BB` : "chips";
    q("#amount-error").textContent = valid ? "" : `Enter a whole number from ${limits.min} to ${limits.max} chips.`;
    input.setAttribute("aria-invalid", String(!valid));
    q(".submit-wager").disabled = !valid;
    q('[data-do="minus"]').disabled = valid && value === limits.min;
    q('[data-do="plus"]').disabled = valid && value === limits.max;
    slider.disabled = limits.min === limits.max;
    for (const preset of root.querySelectorAll("[data-preset]")) {
      preset.setAttribute("aria-pressed", String(preset.dataset.preset === ui.preset));
    }
  }

  function actionButton(op, label, key, legal) {
    return `<button class="play-action ${op}" data-do="${op}" ${legal ? "" : "disabled"}>${esc(label)} ${hint(key)}</button>`;
  }
  function renderControls() {
    root.classList.toggle("sizing", ui.editor);
    const controls = q("#controls");
    if (ui.editor) {
      controls.innerHTML = editorMarkup();
      refreshAmount();
      return;
    }
    if (!running || game.finished) {
      const primary = !running ? ["new", "Start new game"] : ["next", nextDeal];
      const detail = game.notice || (game.finished && !running ? game.summary : game.outcome_detail);
      controls.innerHTML = `<div class="resting"><div><h2>${esc(running ? game.summary : "Game stopped")}</h2>
        ${detail ? `<p>${esc(detail)}</p>` : ""}${running && game.rebuy ? '<p>Both seats rebuy for 200 chips.</p>' : ""}</div>
        ${game.review ? '<button class="review-button" data-do="review">Review AI decisions</button>' : ""}
        <button class="primary" data-do="${primary[0]}">${esc(primary[1])}</button></div>`;
      return;
    }
    const a = game.actions;
    const turnTools = timed ? `<span class="time"><span id="clock"></span>
      <button class="extra" data-do="extra" ${game.clock.extended ? "disabled" : ""}>
        ${icon("clock-history")} ${game.clock.extended ? "Extra time added" : "Extra time"} ${hint("T")}</button></span>` :
      `<span class="time">Untimed demo ${game.demo.bluff ? `<button class="extra" data-do="bluff">Bet ${game.demo.bluff} chips</button>` : ""}</span>`;
    controls.innerHTML = `<div class="turn-row">${game.notice ? `<span class="notice">${esc(game.notice)}</span>` : ""}
      <strong class="turn">Your turn</strong>${turnTools}</div>
      <div class="action-row">${actionButton("call", a.call == null ? "Call" : `Call ${a.call}`, "C", "call" in a)}
        ${actionButton("size", aggression === "raise" || !limits && "call" in a ? "Raise" : "Bet", "R", !!limits)}
        ${actionButton("check", "Check", "K", "check" in a)}${actionButton("fold", "Fold", "F", "fold" in a)}</div>`;
    tick();
  }

  function tick() {
    if (!turn || !timed) return;
    const remaining = Math.max(0, Math.ceil((ui.expiresAt - performance.now()) / 1000));
    const clock = q("#clock");
    if (clock) {
      clock.textContent = `${remaining}s`;
      clock.classList.toggle("urgent", remaining <= 10);
    }
    if (!remaining) send("timeout");
  }

  function journal() {
    const tabs = [["log", "Hand log"], ["ledger", "Ledger"], ["decisions", "AI decisions"]];
    const nav = `<nav class="journal-tabs" aria-label="Log sections">${tabs.map(([id, label]) =>
      `<button data-do="tab" data-tab="${id}" aria-pressed="${ui.tab === id}">${label}</button>`).join("")}</nav>`;
    if (ui.tab === "log") return nav + `<h3>Hand ${game.number} · ${esc(game.finished ? game.summary : game.phase)}</h3>${eventList(game.history)}`;
    if (ui.tab === "decisions") return nav + (game.decisions.length ? game.decisions.slice().reverse().map(decisionDetails).join("") : "<p>No AI decision yet this hand.</p>");
    const completed = [...game.ledger];
    if (game.finished) completed.push({...game, events: game.history});
    return nav + (completed.length ? `<p>Your net across ${completed.length} completed ${completed.length === 1 ? "hand" : "hands"} <strong>${signed(completed.reduce((sum, h) => sum + h.net, 0))} chips</strong></p>` +
      completed.reverse().map(h => `<details><summary>Hand ${h.number} · ${esc(h.summary)} <b>${signed(h.net)}</b></summary>
        ${h.review ? `<button data-do="past-review" data-hand="${h.number}">Review AI decisions</button>` : h.decisions.map(decisionDetails).join("")}
        ${eventList(h.events)}</details>`).join("") :
      "<p>Completed hands and your chip gains or losses will appear here.</p>");
  }

  function reviewedHand() {
    return ui.reviewNumber === game.number ? game : game.ledger.find(hand => hand.number === ui.reviewNumber);
  }

  function renderPanel() {
    if (!ui.panel) { if (panel.open) panel.close(); return; }
    const kind = ui.panel;
    const reviewing = kind === "review";
    panel.classList.toggle("review-panel", reviewing);
    const footer = q("#review-footer");
    footer.hidden = !reviewing;
    footer.innerHTML = "";
    if (reviewing) {
      const hand = reviewedHand();
      const checkpoint = game.demo && hand.number === game.demo.prior_hands + 1 ? game.demo : null;
      q("#panel-title").textContent = `AI hand review · Hand ${hand.number}`;
      q("#panel-body").innerHTML = reviewBody(hand, ui.step, checkpoint);
      if (ui.opener === "past-review") {
        footer.innerHTML = '<button data-do="ledger">Back to ledger</button>';
      } else {
        let demoActions = "";
        if (checkpoint) {
          const other = game.demo_options.find(option => option.key === checkpoint.compare_with ||
            (game.demo_options.length === 2 && option.key !== checkpoint.key));
          const compare = other ? `<button data-do="load-demo" data-key="${esc(other.key)}">Try ${esc(other.name.toLowerCase())}</button>` :
            '<button data-do="demos">Other demo hands</button>';
          demoActions = `<button data-do="load-demo" data-key="${esc(checkpoint.key)}">Replay hand</button>
            ${compare}`;
        }
        footer.innerHTML = `<button data-do="close">Back to table</button>${demoActions}
          <button class="primary" data-do="${running ? "next" : "new"}">${running ? nextDeal : "Start new game"}</button>`;
      }
      if (!panel.open) panel.showModal();
      return;
    }

    if (kind === "demos") {
      q("#panel-title").textContent = "Demo hands";
      q("#panel-body").innerHTML = `<p>Choose an untimed river hand. Each opens with a recorded opponent history.</p>
        <div class="demo-choices">${game.demo_options.map(item => `<button data-do="load-demo" data-key="${esc(item.key)}"><strong>${esc(item.name)}</strong><span>${esc(item.description)}</span></button>`).join("")}</div>`;
      if (!panel.open) panel.showModal();
      return;
    }
    q("#panel-title").textContent = kind === "log" ? "Log / Ledger" : "Stop this game?";
    const content = kind === "log" ? journal() :
      `<p>${game.finished ? "" : "You’ll forfeit this hand. "}Starting a new game resets both stacks, the ledger and the AI’s reads.</p>
      <div class="dialog-actions"><button data-do="close">Cancel</button><button class="danger" data-do="confirm">Stop game</button></div>`;
    q("#panel-body").innerHTML = content;
    if (!panel.open) panel.showModal();
  }

  function closePanel() {
    ui.panel = "";
    if (panel.open) panel.close();
    const opener = ui.opener === "past-review" ? "log" : ui.opener;
    if (opener) q(`[data-do="${opener}"]`)?.focus();
  }
  function openPanel(name) {
    ui.panel = name;
    ui.opener = name;
    if (name === "log") ui.tab = "log";
    renderPanel();
  }
  function selectDecision(index) {
    ui.step = index;
    renderPanel();
    q("#review-decision").focus({preventScroll: true});
  }
  function act(op, button) {
    if (ui.pending || !op) return;
    if (["log", "stop", "demos"].includes(op)) return openPanel(op);
    if (op === "load-demo") return send("load_demo", {key: button.dataset.key});
    if (op === "return-game") return send("return_game");
    if (op === "bluff" && turn && game.demo?.bluff) return send("act", {kind: "bet", total: game.demo.bluff});
    if (op === "close") return closePanel();
    if (op === "review" || op === "past-review") {
      ui.reviewNumber = op === "review" ? game.number : Number(button.dataset.hand);
      ui.step = Math.max(0, reviewedHand().decisions.length - 1);
      ui.opener = op;
      ui.panel = "review";
      renderPanel();
      q("#panel-body").scrollTop = 0;
      return;
    }
    if (op === "prev-step" || op === "next-step") return selectDecision(ui.step + (op === "next-step" ? 1 : -1));
    if (op === "ledger") { ui.panel = "log"; ui.opener = "log"; ui.tab = "ledger"; renderPanel(); return; }
    if (op === "confirm") return send(ui.panel);
    if (op === "tab") { ui.tab = button.dataset.tab; renderPanel(); q(`[data-tab="${ui.tab}"]`).focus(); return; }
    if (op === "size" && limits && turn) {
      ui.editor = true;
      ui.amount = String(limits.min);
      ui.preset = "min";
      renderControls();
      const input = q("#amount");
      input.focus();
      input.select();
      return;
    }
    if (op === "back") {
      ui.editor = false;
      renderControls();
      q('[data-do="size"]')?.focus();
      return;
    }
    if (op === "preset" || op === "plus" || op === "minus") {
      if (!ui.editor) return;
      const input = q("#amount");
      ui.preset = op === "preset" ? button.dataset.preset : "";
      const previous = Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : limits.min;
      input.value = op === "preset" ? limits[ui.preset] :
        Math.min(limits.max, Math.max(limits.min, Math.round(previous) + (op === "plus" ? 1 : -1)));
      refreshAmount();
      return;
    }
    if (op === "submit" && ui.editor) {
      if (!q(".submit-wager").disabled) send("act", {kind: aggression, total: q("#amount").valueAsNumber});
      return;
    }
    if (["fold", "call", "check"].includes(op)) {
      if (turn && op in game.actions) send("act", {kind: op});
      return;
    }
    if (["next", "new", "extra"].includes(op)) send(op);
  }

  const onClick = event => {
    if (event.target === panel) {
      const bounds = panel.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) closePanel();
      return;
    }
    const button = event.target.closest("button[data-do]");
    if (button && !button.disabled && button.dataset.do !== "submit") act(button.dataset.do, button);
  };
  const onSubmit = event => { event.preventDefault(); act("submit"); };
  const onChange = event => {
    if (event.target.id === "review-decision") selectDecision(Number(event.target.value));
  };
  const onInput = event => {
    if (event.target.id === "slider" || event.target.id === "amount") {
      if (event.target.id === "slider") q("#amount").value = event.target.value;
      ui.preset = "";
      refreshAmount();
    }
  };
  const onCancel = event => { event.preventDefault(); closePanel(); };
  const onKey = event => {
    if (event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
    if (ui.panel) return;
    if (event.key === "Escape" && ui.editor) { event.preventDefault(); act("back"); return; }
    const target = event.composedPath()[0];
    if (target?.matches?.("input, textarea, select, [contenteditable=true]")) return;
    const op = {c: "call", r: "size", k: "check", f: "fold", t: "extra", l: "log"}[event.key.toLowerCase()];
    if (!op || (ui.editor && op !== "log")) return;
    const button = q(`button[data-do="${op}"]:not(:disabled)`);
    if (button) { event.preventDefault(); act(op, button); }
  };

  renderTable();
  renderControls();
  renderPanel();
  if (switched && !ui.panel) (q('[data-do="bluff"]') || q('[data-do="demos"]'))?.focus({preventScroll: true});
  root.addEventListener("click", onClick);
  root.addEventListener("input", onInput);
  root.addEventListener("change", onChange);
  root.addEventListener("submit", onSubmit);
  panel.addEventListener("cancel", onCancel);
  window.addEventListener("keydown", onKey);
  const timer = turn && timed ? window.setInterval(tick, 250) : null;
  const cleanup = () => {
    window.clearInterval(timer);
    root.removeEventListener("click", onClick);
    root.removeEventListener("input", onInput);
    root.removeEventListener("change", onChange);
    root.removeEventListener("submit", onSubmit);
    panel.removeEventListener("cancel", onCancel);
    window.removeEventListener("keydown", onKey);
    if (parentElement.holdemCleanup === cleanup) delete parentElement.holdemCleanup;
  };
  parentElement.holdemCleanup = cleanup;
  return cleanup;
}
