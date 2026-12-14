(() => {
  const $ = (id) => document.getElementById(id);

  function setPill(el, ok, okText, badText) {
    el.textContent = ok ? okText : badText;
    el.classList.toggle("ok", !!ok);
    el.classList.toggle("bad", !ok);
  }

  function describe(ev) {
    if (ev.kind === "baseline") return `Starting count: ${ev.count}`;
    const n = Math.abs(ev.delta);
    const verb = ev.kind === "added" ? "added" : "removed";
    return `${n} ${verb} \u2192 ${ev.count}`;
  }

  function render(data) {
    setPill($("edgePill"), data.edge_ok, "Edge OK", "Edge down");
    setPill($("camPill"), data.camera_ok, "Camera OK", "Camera down");
    $("count").textContent = data.count == null ? "Counting\u2026" : String(data.count);
    $("seeing").textContent = String(data.seeing_now ?? "-");
    $("scanEvery").textContent = data.scan_seconds == null ? "-" : `${data.scan_seconds} s`;
    renderAsk(data.ask);
    $("alertLine").textContent = data.last_alert
      ? `${data.last_alert.time.replace("T", " ")}  ${data.last_alert.text}`
      : "";

    const list = $("events");
    list.innerHTML = "";
    if (!data.events || !data.events.length) {
      const li = document.createElement("li");
      li.textContent = "No changes yet.";
      list.appendChild(li);
    }
    for (const ev of data.events || []) {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = describe(ev);
      const when = document.createElement("span");
      when.className = "count";
      when.textContent = ev.time.replace("T", " ");
      li.append(name, when);
      list.appendChild(li);
    }
  }

  function renderAsk(a) {
    if (!a) return;
    $("askState").textContent = a.state || "idle";
    $("heard").textContent = a.transcript || "-";
    $("answer").textContent = a.answer || "-";
    $("askMsg").textContent = a.message || "";
    $("askBtn").disabled = !!a.busy;
  }

  async function poll() {
    try {
      const res = await fetch("/api/stock");
      render(await res.json());
    } catch (_) {
      $("answer").textContent = "Cannot reach the app. Is ./start.sh running?";
    }
  }

  $("askBtn").addEventListener("click", async () => {
    $("askBtn").disabled = true;
    try {
      const res = await fetch("/api/stock/ask", { method: "POST" });
      renderAsk(await res.json());
    } catch (_) {
      $("askMsg").textContent = "Cannot reach the app.";
      $("askBtn").disabled = false;
    }
  });

  $("sayBtn").addEventListener("click", async () => {
    try {
      const res = await fetch("/api/stock/say", { method: "POST" });
      await res.json();
    } catch (_) {
      $("askMsg").textContent = "Cannot reach the app.";
    }
  });

  $("clearBtn").addEventListener("click", async () => {
    if (!window.confirm("Erase the shelf history log? The current count stays.")) return;
    try {
      const res = await fetch("/api/stock/clear", { method: "POST" });
      render(await res.json());
    } catch (_) {
      $("answer").textContent = "Cannot reach the app.";
    }
  });

  poll();
  setInterval(poll, 700);
})();
