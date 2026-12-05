// Client-side search, tree controls and copy buttons. No server or framework needed;
// works from file:// as well as from any static host.
(function () {
  "use strict";
  const root = document.body.dataset.root || "";

  // ---- search ---------------------------------------------------------------
  const input = document.getElementById("q");
  const list = document.getElementById("results");
  let active = -1;

  function normalise(s) {
    return (s || "").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
  }

  function score(entry, q) {
    const label = normalise(entry.l);
    if (label === q) return 100;
    if (label.startsWith(q)) return 80;
    const others = (entry.s || []).concat(entry.o || []).map(normalise);
    if (others.some((s) => s === q)) return 70;
    if (others.some((s) => s.startsWith(q))) return 60;
    if (label.includes(q)) return 50;
    if (others.some((s) => s.includes(q))) return 40;
    if (normalise(entry.d).includes(q)) return 20;
    return 0;
  }

  function escapeHtml(s) {
    return (s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function render(q) {
    const index = window.TERMLOOM_INDEX || [];
    const nq = normalise(q.trim());
    if (!nq) { list.hidden = true; list.innerHTML = ""; return; }
    const hits = index
      .map((e) => ({ e, s: score(e, nq) }))
      .filter((h) => h.s > 0)
      .sort((a, b) => b.s - a.s || a.e.l.localeCompare(b.e.l))
      .slice(0, 12);
    active = -1;
    if (!hits.length) {
      list.innerHTML = '<li class="muted" style="padding:8px 10px">No matching terms. You can propose a new one from any related term page.</li>';
    } else {
      list.innerHTML = hits.map(({ e }) => {
        const via = (e.s || []).concat(e.o || []).find((s) => normalise(s).includes(nq) && !normalise(e.l).includes(nq));
        return '<li><a href="' + root + e.u + '">' + escapeHtml(e.l) +
          '<span class="r-meta">' + escapeHtml(e.m) + (via ? " · also called " + escapeHtml(via) : "") + "</span>" +
          '<span class="r-def">' + escapeHtml(e.d) + "</span></a></li>";
      }).join("");
    }
    list.hidden = false;
  }

  if (input && list) {
    input.addEventListener("input", () => render(input.value));
    input.addEventListener("keydown", (ev) => {
      const links = list.querySelectorAll("a");
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        if (!links.length) return;
        ev.preventDefault();
        active = (active + (ev.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach((a, i) => a.classList.toggle("active", i === active));
      } else if (ev.key === "Enter") {
        const target = links[active >= 0 ? active : 0];
        if (target) window.location.href = target.href;
      } else if (ev.key === "Escape") {
        list.hidden = true;
      }
    });
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".search")) list.hidden = true;
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "/" && document.activeElement !== input) { ev.preventDefault(); input.focus(); }
    });
  }

  // ---- tree expand / collapse ---------------------------------------------------
  document.querySelectorAll("[data-tree]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const open = btn.dataset.tree === "open";
      document.querySelectorAll("ul.tree details").forEach((d) => { d.open = open; });
    });
  });

  // ---- copy buttons ------------------------------------------------------------
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(btn.dataset.copy);
        const old = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = old; }, 1200);
      } catch (e) { /* clipboard not available, e.g. on file:// in some browsers */ }
    });
  });
  // ---- feedback form (only on sites with feedback.endpoint) ----------------------
  const dialog = document.getElementById("fb-dialog");
  const fbForm = document.getElementById("fb-form");
  if (dialog && fbForm) {
    const done = dialog.querySelector(".fb-done");
    const status = fbForm.querySelector(".fb-status");
    const submit = fbForm.querySelector("[type=submit]");
    const heading = document.getElementById("fb-heading");
    const ghLink = fbForm.querySelector("[data-gh-comment]");
    let kind = "comment";
    let started = 0;

    function open(k) {
      kind = ["comment", "change", "new"].includes(k) ? k : "comment";
      heading.textContent = heading.dataset["title" + kind[0].toUpperCase() + kind.slice(1)];
      fbForm.querySelectorAll("fieldset[data-kind]").forEach((fs) => {
        const on = fs.dataset.kind === kind;
        fs.hidden = !on;
        fs.disabled = !on; // disabled fields are neither validated nor sent
      });
      if (ghLink) ghLink.href = ghLink.dataset["gh" + kind[0].toUpperCase() + kind.slice(1)];
      fbForm.hidden = false;
      done.hidden = true;
      status.textContent = "";
      status.className = "fb-status";
      started = Date.now();
      if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
      const first = fbForm.querySelector("fieldset:not([disabled]) :is(select, input, textarea)");
      if (first) first.focus();
    }

    function close() {
      if (typeof dialog.close === "function") dialog.close(); else dialog.removeAttribute("open");
      if (location.hash.startsWith("#feedback")) history.replaceState(null, "", location.pathname + location.search);
    }

    document.querySelectorAll("[data-fb-open]").forEach((b) => b.addEventListener("click", () => open(b.dataset.fbOpen)));
    dialog.querySelectorAll("[data-fb-close]").forEach((b) => b.addEventListener("click", close));
    dialog.addEventListener("click", (ev) => { if (ev.target === dialog) close(); });

    fbForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      fbForm.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
      const missing = Array.from(fbForm.querySelectorAll("fieldset:not([disabled]) [required]")).filter((el) => !el.value.trim());
      if (missing.length) {
        missing.forEach((el) => el.setAttribute("aria-invalid", "true"));
        status.className = "fb-status error";
        status.textContent = "Please fill in the fields marked in red.";
        missing[0].focus();
        return;
      }
      const data = new FormData(fbForm);
      const fields = {};
      fbForm.querySelectorAll("fieldset:not([disabled]) [name]").forEach((el) => { fields[el.name] = el.value; });
      const d = fbForm.dataset;
      const payload = {
        kind, fields, term: d.term, label: d.label, current: d.current, page: d.page, version: d.version,
        name: data.get("name") || "", website: data.get("website") || "", started,
        turnstile: data.get("cf-turnstile-response") || "",
      };
      submit.disabled = true;
      status.className = "fb-status";
      status.textContent = "Sending…";
      try {
        const r = await fetch(d.endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const result = await r.json().catch(() => ({}));
        if (!r.ok || !result.ok) throw new Error(result.error || "Your feedback could not be sent.");
        fbForm.reset();
        status.textContent = "";
        fbForm.hidden = true;
        done.hidden = false;
        const link = done.querySelector(".fb-done-link");
        link.hidden = !result.url;
        if (result.url) link.querySelector("a").href = result.url;
        done.querySelector("[data-fb-close]").focus();
      } catch (e) {
        status.className = "fb-status error";
        status.textContent = (e && e.message && e.message !== "Failed to fetch" ? e.message : "Your feedback could not be sent. Check your connection and try again.") +
          (ghLink ? " You can also use the GitHub form." : "");
      } finally {
        submit.disabled = false;
      }
    });

    // Links like page.html#feedback-change open the form directly.
    const m = location.hash.match(/^#feedback-(comment|change|new)$/);
    if (m) open(m[1]);
  }
})();
