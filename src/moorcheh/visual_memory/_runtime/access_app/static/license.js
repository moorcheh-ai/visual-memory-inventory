(() => {
  const form = document.getElementById("licenseForm");
  const tokenEl = document.getElementById("licenseToken");
  const btn = document.getElementById("licenseBtn");
  const msg = document.getElementById("licenseMsg");
  const link = document.getElementById("licenseLink");

  function show(text, ok) {
    msg.hidden = false;
    msg.textContent = text;
    msg.classList.toggle("ok", !!ok);
    msg.classList.toggle("bad", !ok);
  }

  async function refresh() {
    try {
      const res = await fetch("/api/license");
      const data = await res.json();
      if (data.license_url) link.href = data.license_url;
      if (data.installed && data.edge_ok) {
        window.location.replace("/");
      } else if (data.installed) {
        show("License saved. Starting Visual Memory…", true);
        window.setTimeout(refresh, 1500);
      }
    } catch (_err) {
      show("Cannot reach Visual Memory. Start the app in App Lab.", false);
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const token = tokenEl.value.trim();
    if (!token) {
      show("Paste the license token first.", false);
      return;
    }
    btn.disabled = true;
    show("Saving license…", true);
    try {
      const body = new FormData();
      body.append("token", token);
      const res = await fetch("/api/license", { method: "POST", body });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) {
        throw new Error(data.error || data.detail || "Could not save the license.");
      }
      if (data.edge_ok) {
        show("License saved. Opening Visual Memory…", true);
        window.location.replace("/");
        return;
      }
      show("License saved. Starting Visual Memory…", true);
      window.setTimeout(refresh, 1500);
    } catch (err) {
      show(err.message || "Could not save the license.", false);
    } finally {
      btn.disabled = false;
    }
  });

  refresh();
})();
