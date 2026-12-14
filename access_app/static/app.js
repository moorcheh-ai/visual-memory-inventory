(() => {
  const banner = document.getElementById("banner");
  const gateOverlay = document.getElementById("gateOverlay");
  const decision = document.getElementById("decision");
  const identity = document.getElementById("identity");
  const scoreEl = document.getElementById("score");
  const message = document.getElementById("message");
  const edgePill = document.getElementById("edgePill");
  const camPill = document.getElementById("camPill");
  const openEnroll = document.getElementById("openEnroll");

  const productEmpty = document.getElementById("productEmpty");
  const productCard = document.getElementById("productCard");
  const productPhoto = document.getElementById("productPhoto");

  function setPill(el, ok, okText, badText) {
    el.textContent = ok ? okText : badText;
    el.classList.toggle("ok", !!ok);
    el.classList.toggle("bad", !ok);
  }

  function renderStatus(data) {
    const auth = !!data.authorized;
    const waiting = !data.faces;
    const state = waiting ? "waiting" : auth ? "granted" : "denied";

    banner.className = "banner " + state;
    banner.textContent = waiting ? "WAITING" : auth ? "ACCESS GRANTED" : "ACCESS DENIED";
    if (gateOverlay) gateOverlay.className = "gate-overlay " + state;

    decision.className = "decision " + state;
    decision.textContent = waiting ? "Waiting" : auth ? "Authorized" : "Denied";

    identity.textContent = data.label || "Unknown";
    scoreEl.textContent =
      data.score == null || Number.isNaN(data.score) ? "—" : Number(data.score).toFixed(3);

    if (data.error) {
      const short = String(data.error).split("\n")[0];
      message.textContent = short.startsWith("Error:") ? short : `Error: ${short}`;
    } else {
      message.textContent = data.inventory_alert || data.guide || data.message || "";
    }
    renderProduct(data.product, data.product_seen_ago_s);
  }

  function setText(id, value) {
    document.getElementById(id).textContent = value || "—";
  }

  function renderProduct(product, agoS) {
    if (!product) {
      productCard.hidden = true;
      productEmpty.hidden = false;
      productPhoto.removeAttribute("src");
      productPhoto.dataset.token = "";
      return;
    }
    productEmpty.hidden = true;
    productCard.hidden = false;

    setText("productName", product.name);
    setText("productSku", product.sku);
    setText("productShelf", product.shelf);
    setText("productCount", product.count);
    setText("productRestock", product.restock);
    setText("productDesc", product.description);

    let seen = "—";
    if (agoS != null) {
      seen = agoS < 1.5 ? "In view now" : `${Math.round(agoS)} s ago`;
    }
    setText("productSeen", seen);

    const token = `${product.keyframe}|${product.last_seen}`;
    if (product.keyframe && productPhoto.dataset.token !== token) {
      productPhoto.dataset.token = token;
      productPhoto.onerror = () => {
        productPhoto.removeAttribute("src");
      };
      productPhoto.src = `${product.keyframe}?t=${encodeURIComponent(String(product.last_seen))}`;
    }
  }

  async function pollStatus() {
    try {
      const res = await fetch("/api/status");
      const data = await res.json();
      renderStatus(data);
      setPill(edgePill, data.edge_ok, "Edge OK", "Edge down");
      setPill(
        camPill,
        data.camera_ok,
        data.camera_ok ? "Camera OK" : "Camera…",
        "Camera down"
      );
    } catch (err) {
      message.textContent = "Cannot reach Visual Memory UI API - is ./start.sh running?";
      setPill(camPill, false, "Camera OK", "Camera…");
    }
  }

  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      setPill(edgePill, data.edge_ok, "Edge OK", "Edge down");
      setPill(camPill, data.camera_ok, "Camera OK", "Camera down");
    } catch (_) {
      /* ignore */
    }
  }

  openEnroll.addEventListener("click", () => {
    window.open("/enroll", "visual-memory-enroll", "width=1100,height=900");
  });

  const askBtn = document.getElementById("askBtn");
  const confirmBtn = document.getElementById("confirmBtn");
  const assistantState = document.getElementById("assistantState");
  const assistantTranscript = document.getElementById("assistantTranscript");
  const assistantAnswer = document.getElementById("assistantAnswer");
  const assistantMsg = document.getElementById("assistantMsg");

  function renderAssistant(a) {
    assistantState.textContent = a.state || "idle";
    assistantTranscript.textContent = a.transcript || "—";
    assistantAnswer.textContent = a.answer || "—";
    assistantMsg.textContent = a.message || "";
    askBtn.disabled = !!a.busy;
    confirmBtn.disabled = !a.awaiting_confirm;
  }

  async function pollAssistant() {
    try {
      const res = await fetch("/api/assistant");
      renderAssistant(await res.json());
    } catch (_) {
      /* ignore */
    }
  }

  askBtn.addEventListener("click", async () => {
    askBtn.disabled = true;
    try {
      const res = await fetch("/api/assistant/ask", { method: "POST" });
      renderAssistant(await res.json());
    } catch (err) {
      assistantMsg.textContent = "Cannot reach the assistant API.";
      askBtn.disabled = false;
    }
  });

  confirmBtn.addEventListener("click", async () => {
    confirmBtn.disabled = true;
    try {
      const res = await fetch("/api/assistant/confirm", { method: "POST" });
      renderAssistant(await res.json());
    } catch (err) {
      assistantMsg.textContent = "Cannot reach the assistant API.";
    }
  });

  loadHealth();
  pollStatus();
  pollAssistant();
  setInterval(pollStatus, 500);
  setInterval(pollAssistant, 700);
})();
