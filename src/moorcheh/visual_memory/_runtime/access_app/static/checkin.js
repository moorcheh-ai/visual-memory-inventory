(() => {
  const $ = (id) => document.getElementById(id);
  const checkinBtn = $("checkinBtn");
  const checkoutBtn = $("checkoutBtn");
  const msg = $("msg");

  function setPill(el, ok, okText, badText) {
    el.textContent = ok ? okText : badText;
    el.classList.toggle("ok", !!ok);
    el.classList.toggle("bad", !ok);
  }

  function setText(id, value) {
    $(id).textContent = value || "-";
  }

  function render(data) {
    setPill($("edgePill"), data.edge_ok, "Edge OK", "Edge down");
    setPill($("camPill"), data.camera_ok, "Camera OK", "Camera down");

    const person = data.person;
    $("who").textContent = data.identity
      ? person
        ? data.identity
        : `${data.identity} (not on roster)`
      : data.faces
        ? "Unknown face"
        : "Nobody yet";
    $("status").textContent = data.status
      ? data.status === "in"
        ? "Checked in"
        : "Checked out"
      : "-";

    setText("pName", person && person.name);
    setText("pRole", person && person.role);
    setText("pDept", person && person.department);
    setText("pEnd", person && person.shift_end);
    setText("pNext", person && person.next_person);

    checkinBtn.disabled = !person || data.status === "in";
    checkoutBtn.disabled = !person || data.status !== "in";

    const list = $("recent");
    list.innerHTML = "";
    if (!data.recent || !data.recent.length) {
      const li = document.createElement("li");
      li.textContent = "No check-ins yet.";
      list.appendChild(li);
    }
    for (const ev of data.recent || []) {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = `${ev.person} · ${ev.action === "checkin" ? "checked in" : "checked out"}`;
      const when = document.createElement("span");
      when.className = "count";
      when.textContent = ev.time.replace("T", " ");
      li.append(name, when);
      list.appendChild(li);
    }
  }

  async function poll() {
    try {
      const res = await fetch("/api/attendance");
      render(await res.json());
    } catch (_) {
      msg.textContent = "Cannot reach Visual Memory. Start the app in App Lab.";
    }
  }

  async function act(action) {
    checkinBtn.disabled = true;
    checkoutBtn.disabled = true;
    try {
      const res = await fetch(`/api/attendance/${action}`, { method: "POST" });
      const data = await res.json();
      msg.textContent = data.message || "";
      render(data);
    } catch (_) {
      msg.textContent = "Cannot reach the app.";
    }
  }

  checkinBtn.addEventListener("click", () => act("checkin"));
  checkoutBtn.addEventListener("click", () => act("checkout"));
  $("clearBtn").addEventListener("click", async () => {
    if (!window.confirm("Wipe all check in / out history and start again?")) return;
    try {
      const res = await fetch("/api/attendance/clear", { method: "POST" });
      const data = await res.json();
      msg.textContent = data.message || "";
      render(data);
    } catch (_) {
      msg.textContent = "Cannot reach the app.";
    }
  });

  poll();
  setInterval(poll, 700);
})();
