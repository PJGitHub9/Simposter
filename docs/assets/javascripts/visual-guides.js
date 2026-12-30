/* Simposter docs: interactive pieces of the visual guides.
 *
 *  - Question guides: <div class="sp-chooser" data-tree="poster-plan"></div>
 *    draws the guide of that name from assets/data/choosers.json.
 *  - Starter overlay gallery: <div class="sp-gallery"></div> lists the starter
 *    overlays in simposter-assets, live, the way the app's Starter overlays
 *    window does.
 *  - Clickable screenshots: .sp-tour pins open their note on click or tap.
 *  - Every diagram gets an Enlarge button that opens it full screen.
 *
 * Material's instant navigation swaps pages without a reload, so everything
 * runs from document$ (Material's page-load stream) when it exists.
 */
(function () {
  "use strict";

  var ASSETS_RAW = "https://raw.githubusercontent.com/PJGitHub9/simposter-assets/main/";
  var GROUPS = [
    ["ratings", "Ratings"],
    ["informative", "Informative"],
    ["awards", "Awards"],
    ["network", "Networks & streaming"],
    ["spoilers", "Spoilers"],
    ["third_party", "Needs another app"],
    ["other", "Other"],
    ["community", "Community"]
  ];
  // Starters from before the "group" key existed (backend/api/overlay_starters.py).
  var KNOWN_GROUPS = {
    "starter-jmxd-audience-rating": "ratings", "starter-critic-stamp": "ratings", "starter-info-pills": "ratings",
    "starter-jmxd-media-info": "informative", "starter-spec-strip": "informative", "starter-library-flags": "informative",
    "starter-award-banner": "awards", "starter-awards-season-oscars": "awards",
    "starter-awards-season-golden-globes": "awards", "starter-awards-season-emmys": "awards",
    "starter-spoiler-blur-user": "spoilers", "starter-spoiler-blur-label": "spoilers",
    "starter-maintainerr-leaving-soon": "third_party"
  };
  var SHAPES = [["poster", "Posters"], ["card", "Title cards"], ["thumb", "Thumb art & backdrops"]];
  var USER_FILE = /^user_submitted\/([a-z0-9](?:[a-z0-9-]{0,38}))\/([a-z0-9][a-z0-9-]{0,59})\/overlay\.json$/;
  var SAFE_FILE = /^[A-Za-z0-9][A-Za-z0-9._-]*\.json$/;
  var SAFE_IMAGE = /^[A-Za-z0-9][A-Za-z0-9._\/-]*\.(jpg|jpeg|png|webp)$/i;

  // ── helpers ───────────────────────────────────────────────────────────
  function el(tag, attrs, children) {
    var e = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "text") e.textContent = attrs[k];
        else if (k === "class") e.className = attrs[k];
        else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
        else e.setAttribute(k, attrs[k]);
      });
    }
    (children || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }

  // The site's root (the version folder on the published site).
  function siteRoot() {
    /* global __md_scope */
    try { if (typeof __md_scope !== "undefined") return __md_scope; } catch (e) { /* not Material */ }
    return new URL("..", location.href);
  }

  // "guide/presets.md#fallback" -> the page's address on this site.
  function docHref(path) {
    var parts = path.split("#");
    var page = parts[0].replace(/\.md$/, ".html").replace(/(^|\/)index\.html$/, "$1index.html");
    var url = new URL(page, siteRoot());
    if (parts[1]) url.hash = parts[1];
    return url.href;
  }

  var dataCache = null;
  function loadChoosers() {
    if (!dataCache) {
      dataCache = fetch(new URL("assets/data/choosers.json", siteRoot()).href)
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .catch(function (e) { dataCache = null; throw e; });
    }
    return dataCache;
  }

  // ── question guides ───────────────────────────────────────────────────
  function drawChooser(box, tree) {
    var path = [];   // [{node, answer}] so far
    var head = el("div", { class: "sp-chooser__title", text: tree.title });
    var trail = el("ol", { class: "sp-chooser__trail" });
    var body = el("div", { class: "sp-chooser__body", "aria-live": "polite" });
    box.textContent = "";
    // The page's own heading usually names the guide; data-show-title adds its title too.
    if (box.hasAttribute("data-show-title")) box.appendChild(head);
    box.appendChild(trail);
    box.appendChild(body);

    function show(id, focus) {
      var node = tree.nodes[id];
      body.textContent = "";
      trail.textContent = "";
      path.forEach(function (step, i) {
        trail.appendChild(el("li", {}, [
          el("button", {
            type: "button", class: "sp-chooser__crumb",
            title: "Go back to this question",
            onclick: function () { var back = path[i].node; path = path.slice(0, i); show(back, true); }
          }, [el("span", { class: "sp-chooser__q", text: tree.nodes[step.node].q + " " }), el("strong", { text: step.answer })])
        ]));
      });
      if (!node) return;
      if (node.q) {
        var q = el("p", { class: "sp-chooser__question", tabindex: "-1", text: node.q });
        body.appendChild(q);
        var list = el("div", { class: "sp-chooser__answers" });
        node.a.forEach(function (a) {
          list.appendChild(el("button", {
            type: "button", class: "sp-chooser__answer", text: a.t,
            onclick: function () { path.push({ node: id, answer: a.t }); show(a.go, true); }
          }));
        });
        body.appendChild(list);
        if (focus) q.focus({ preventScroll: true });
      } else {
        var res = el("div", { class: "sp-chooser__result", tabindex: "-1" }, [
          el("div", { class: "sp-chooser__label", text: "Use" }),
          el("div", { class: "sp-chooser__answer-name", text: node.r }),
          el("p", { text: node.d })
        ]);
        if (node.links && node.links.length) {
          var ul = el("ul", { class: "sp-chooser__links" });
          node.links.forEach(function (l) {
            ul.appendChild(el("li", {}, [el("a", { href: docHref(l[1]), text: l[0] })]));
          });
          res.appendChild(ul);
        }
        body.appendChild(res);
        body.appendChild(el("button", {
          type: "button", class: "sp-chooser__restart", text: "Start again",
          onclick: function () { path = []; show(tree.start, true); }
        }));
        if (focus) res.focus({ preventScroll: true });
      }
    }
    show(tree.start, false);
  }

  function initChoosers(root) {
    var boxes = root.querySelectorAll(".sp-chooser[data-tree]");
    if (!boxes.length) return;
    loadChoosers().then(function (data) {
      boxes.forEach(function (box) {
        var tree = data[box.getAttribute("data-tree")];
        if (tree) drawChooser(box, tree);
      });
    }).catch(function () {
      boxes.forEach(function (box) {
        box.textContent = "This guide couldn't load. The chart below has the same answers.";
      });
    });
  }

  // ── starter overlay gallery ───────────────────────────────────────────
  function groupOf(s) {
    if (s._community) return "community";
    var g = String(s.group || "").trim().toLowerCase();
    var ids = GROUPS.map(function (x) { return x[0]; }).filter(function (x) { return x !== "community"; });
    return ids.indexOf(g) >= 0 ? g : (KNOWN_GROUPS[s.id] || "other");
  }
  function shapeOf(s) {
    var sh = String(s.shape || "").trim().toLowerCase();
    return sh === "card" || sh === "thumb" ? sh : "poster";
  }
  function previewUrl(s, base) {
    var p = s.preview;
    if (typeof p !== "string" || !SAFE_IMAGE.test(p) || p.split("/").indexOf("..") >= 0) return null;
    return (base || ASSETS_RAW) + p.split("/").map(encodeURIComponent).join("/");
  }

  function fetchJson(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    });
  }

  function loadStarters() {
    var base = ASSETS_RAW + "starter_overlays/";
    return fetchJson(base + "index.json").then(function (index) {
      var jobs = [];
      (index.files || []).forEach(function (name) {
        if (!SAFE_FILE.test(String(name))) return;
        jobs.push(fetchJson(base + name).then(function (d) {
          return (d.overlays || []).filter(function (o) { return o && o.id; });
        }).catch(function () { return []; }));
      });
      (index.user_submitted || []).forEach(function (e) {
        var path = String((e && e.path) || ""), m = USER_FILE.exec(path);
        if (!m) return;
        var folder = base + path.replace(/overlay\.json$/, "");
        jobs.push(fetchJson(base + path).then(function (d) {
          return (d.overlays || []).filter(function (o) { return o && o.id; }).map(function (o) {
            o._community = String(e.author || m[1]);
            o._base = folder;
            return o;
          });
        }).catch(function () { return []; }));
      });
      return Promise.all(jobs).then(function (lists) { return [].concat.apply([], lists); });
    });
  }

  function drawGallery(box, starters) {
    var shape = "poster", group = "all";
    var tabs = el("div", { class: "sp-gallery__tabs", role: "tablist" });
    var chips = el("div", { class: "sp-gallery__chips" });
    var grid = el("div", { class: "sp-gallery__grid" });
    var count = el("p", { class: "sp-gallery__count" });
    box.textContent = "";
    [tabs, chips, count, grid].forEach(function (x) { box.appendChild(x); });

    function inShape() { return starters.filter(function (s) { return shapeOf(s) === shape; }); }

    function redraw() {
      tabs.textContent = "";
      SHAPES.forEach(function (sh) {
        var n = starters.filter(function (s) { return shapeOf(s) === sh[0]; }).length;
        if (!n) return;
        tabs.appendChild(el("button", {
          type: "button", role: "tab", "aria-selected": String(sh[0] === shape),
          class: "sp-gallery__tab" + (sh[0] === shape ? " is-on" : ""),
          text: sh[1] + " (" + n + ")",
          onclick: function () { shape = sh[0]; group = "all"; redraw(); }
        }));
      });
      chips.textContent = "";
      var here = inShape();
      var used = GROUPS.filter(function (g) { return here.some(function (s) { return groupOf(s) === g[0]; }); });
      [["all", "All"]].concat(used).forEach(function (g) {
        chips.appendChild(el("button", {
          type: "button", class: "sp-gallery__chip" + (g[0] === group ? " is-on" : ""),
          "aria-pressed": String(g[0] === group), text: g[1],
          onclick: function () { group = g[0]; redraw(); }
        }));
      });
      grid.textContent = "";
      var shown = here.filter(function (s) { return group === "all" || groupOf(s) === group; });
      count.textContent = shown.length + (shown.length === 1 ? " overlay" : " overlays") + ". Select one for its description.";
      shown.forEach(function (s) {
        var img = previewUrl(s, s._base);
        var gname = (GROUPS.filter(function (g) { return g[0] === groupOf(s); })[0] || [0, "Other"])[1];
        var card = el("button", {
          type: "button", class: "sp-gallery__card sp-gallery__card--" + shape,
          onclick: function () { openStarter(s, img, gname); }
        }, [
          img ? el("img", { src: img, alt: "", loading: "lazy" }) : el("div", { class: "sp-gallery__noimg", text: "No picture" }),
          el("span", { class: "sp-gallery__name", text: s.name || s.id }),
          el("span", { class: "sp-gallery__group", text: s._community ? "by " + s._community : gname })
        ]);
        grid.appendChild(card);
      });
    }
    redraw();
  }

  function openStarter(s, img, gname) {
    var credit = s.credit && typeof s.credit === "object" ? (s.credit.name || "") : "";
    var meta = [gname];
    if (s.min_version) meta.push("needs Simposter " + String(s.min_version));
    if (s._community) meta.push("shared by " + s._community);
    else if (credit) meta.push("by " + credit);
    var body = el("div", { class: "sp-modal__body sp-modal__starter" }, [
      img ? el("img", { src: img, alt: "Preview of " + (s.name || s.id) }) : null,
      el("div", {}, [
        el("h3", { text: s.name || s.id }),
        el("p", { class: "sp-modal__meta", text: meta.join(" · ") }),
        s.description ? el("p", { text: String(s.description) }) : null,
        s.notes ? el("p", { class: "sp-modal__notes", text: String(s.notes) }) : null,
        el("p", { class: "sp-modal__how" }, [
          document.createTextNode("To add it: "),
          el("strong", { text: "Overlays → Starter overlays" }),
          document.createTextNode(", find it and press "),
          el("strong", { text: "Add" }),
          document.createTextNode(", then tick it in a design.")
        ])
      ])
    ]);
    openModal(s.name || s.id, body);
  }

  function initGallery(root) {
    root.querySelectorAll(".sp-gallery").forEach(function (box) {
      if (box.getAttribute("data-ready")) return;
      box.setAttribute("data-ready", "1");
      box.textContent = "Loading the starter overlays from simposter-assets…";
      loadStarters().then(function (list) {
        if (!list.length) throw new Error("empty");
        drawGallery(box, list);
      }).catch(function () {
        box.textContent = "";
        box.appendChild(el("p", {}, [
          document.createTextNode("The gallery couldn't load the starter overlays just now. They're all in "),
          el("a", { href: "https://github.com/PJGitHub9/simposter-assets/tree/main/previews/overlays", text: "simposter-assets' previews folder" }),
          document.createTextNode(".")
        ]));
      });
    });
  }

  // ── a simple dialog ───────────────────────────────────────────────────
  var lastFocus = null;
  function closeModal() {
    var m = document.querySelector(".sp-modal");
    if (m) m.remove();
    document.documentElement.classList.remove("sp-modal-open");
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  function openModal(title, body, wide) {
    closeModal();
    lastFocus = document.activeElement;
    var close = el("button", { type: "button", class: "sp-modal__close", "aria-label": "Close", text: "✕", onclick: closeModal });
    var panel = el("div", { class: "sp-modal__panel" + (wide ? " sp-modal__panel--wide" : ""), role: "dialog", "aria-modal": "true", "aria-label": title }, [close, body]);
    var m = el("div", { class: "sp-modal", onclick: function (e) { if (e.target === m) closeModal(); } }, [panel]);
    document.body.appendChild(m);
    document.documentElement.classList.add("sp-modal-open");
    close.focus();
  }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });

  // ── clickable screenshots ─────────────────────────────────────────────
  function initTours(root) {
    root.querySelectorAll(".sp-tour").forEach(function (tour) {
      if (tour.getAttribute("data-ready")) return;
      tour.setAttribute("data-ready", "1");
      tour.querySelectorAll(".sp-pin").forEach(function (pin) {
        pin.addEventListener("click", function (e) {
          if (e.target.closest("a")) return;   // a link inside the note
          var open = pin.classList.contains("is-open");
          tour.querySelectorAll(".sp-pin.is-open").forEach(function (p) { p.classList.remove("is-open"); p.setAttribute("aria-expanded", "false"); });
          if (!open) { pin.classList.add("is-open"); pin.setAttribute("aria-expanded", "true"); }
        });
        pin.addEventListener("keydown", function (e) {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pin.click(); }
        });
      });
    });
  }
  document.addEventListener("click", function (e) {
    if (!e.target.closest || e.target.closest(".sp-pin")) return;
    document.querySelectorAll(".sp-pin.is-open").forEach(function (p) { p.classList.remove("is-open"); p.setAttribute("aria-expanded", "false"); });
  });

  // ── Enlarge for diagrams ──────────────────────────────────────────────
  function initZoom(root) {
    root.querySelectorAll("div.mermaid, pre.mermaid").forEach(function (d) {
      if (d.parentElement && d.parentElement.classList.contains("sp-diagram")) return;
      var wrap = el("div", { class: "sp-diagram" });
      d.parentNode.insertBefore(wrap, d);
      wrap.appendChild(d);
      var level = 1;
      var btn = el("button", { type: "button", class: "sp-diagram__zoom", title: "Open the diagram full screen", text: "⤢ Enlarge" });
      var minus = el("button", { type: "button", class: "sp-diagram__step", "aria-label": "Smaller", text: "−" });
      var plus = el("button", { type: "button", class: "sp-diagram__step", "aria-label": "Larger", text: "+" });
      var bar = el("div", { class: "sp-diagram__bar" }, [minus, plus, btn]);
      wrap.appendChild(bar);
      function setLevel(l) {
        level = Math.max(1, Math.min(3, l));
        d.style.zoom = wrap.classList.contains("is-full") ? String(level) : "";
      }
      minus.addEventListener("click", function () { setLevel(level - 0.5); });
      plus.addEventListener("click", function () { setLevel(level + 0.5); });
      btn.addEventListener("click", function () {
        var full = !wrap.classList.contains("is-full");
        wrap.classList.toggle("is-full", full);
        document.documentElement.classList.toggle("sp-modal-open", full);
        btn.textContent = full ? "✕ Close" : "⤢ Enlarge";
        btn.title = full ? "Close the full-screen view" : "Open the diagram full screen";
        setLevel(full ? 1.5 : 1);
      });
      wrap.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && wrap.classList.contains("is-full")) btn.click();
      });
    });
  }

  // ── run on every page ─────────────────────────────────────────────────
  function init() {
    var root = document.querySelector(".md-content") || document.body;
    initChoosers(root);
    initGallery(root);
    initTours(root);
    // Material draws diagrams a moment after the page loads.
    initZoom(root);
    setTimeout(function () { initZoom(root); }, 1500);
  }
  if (window.document$ && window.document$.subscribe) {
    window.document$.subscribe(function () { closeModal(); init(); });
  } else if (document.readyState !== "loading") {
    init();
  } else {
    document.addEventListener("DOMContentLoaded", init);
  }
})();
