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
    const index = window.ONTOFORGE_INDEX || [];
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
})();
