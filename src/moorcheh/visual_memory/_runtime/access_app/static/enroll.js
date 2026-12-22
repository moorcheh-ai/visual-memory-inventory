(() => {
  const enrollForm = document.getElementById("enrollForm");
  const enrollBtn = document.getElementById("enrollBtn");
  const enrollMsg = document.getElementById("enrollMsg");
  const photoInput = document.getElementById("photoInput");
  const fileList = document.getElementById("fileList");
  const dropZone = document.getElementById("dropZone");
  const dropText = document.getElementById("dropText");
  const peopleList = document.getElementById("peopleList");

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderPeople(people) {
    peopleList.innerHTML = "";
    if (!people || !people.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "No enrolled people yet — add photos above.";
      peopleList.appendChild(li);
      return;
    }
    for (const person of people) {
      const li = document.createElement("li");
      li.innerHTML =
        `<span class="name">${escapeHtml(person.name)}</span>` +
        `<span class="count">${person.photo_count} photo${person.photo_count === 1 ? "" : "s"}</span>`;
      peopleList.appendChild(li);
    }
  }

  async function loadFaces() {
    const res = await fetch("/api/faces");
    const data = await res.json();
    renderPeople(data.people || []);
  }

  function refreshFileList() {
    fileList.innerHTML = "";
    const files = photoInput.files;
    if (!files || !files.length) {
      dropText.textContent = "Drop photos here or click to choose";
      return;
    }
    dropText.textContent = `${files.length} file${files.length === 1 ? "" : "s"} selected`;
    for (const f of files) {
      const li = document.createElement("li");
      li.textContent = `${f.name} (${Math.round(f.size / 1024)} KB)`;
      fileList.appendChild(li);
    }
  }

  photoInput.addEventListener("change", refreshFileList);
  ["dragenter", "dragover"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.add("drag");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.remove("drag");
    });
  });
  dropZone.addEventListener("drop", (e) => {
    if (e.dataTransfer?.files?.length) {
      photoInput.files = e.dataTransfer.files;
      refreshFileList();
    }
  });

  enrollForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    enrollMsg.hidden = true;
    enrollBtn.disabled = true;
    enrollBtn.textContent = "Inserting…";

    const fd = new FormData();
    fd.append("name", document.getElementById("personName").value.trim());
    fd.append("role", document.getElementById("personRole").value.trim());
    fd.append("department", document.getElementById("personDept").value.trim());
    fd.append("shift_end", document.getElementById("personShiftEnd").value.trim());
    fd.append("next_person", document.getElementById("personNext").value.trim());
    for (const f of photoInput.files) {
      fd.append("photos", f, f.name);
    }

    try {
      const res = await fetch("/api/faces/enroll", { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail =
          typeof data.detail === "string"
            ? data.detail
            : data.detail?.message || JSON.stringify(data.detail || data);
        throw new Error(detail || `HTTP ${res.status}`);
      }
      enrollMsg.hidden = false;
      enrollMsg.className = "enroll-msg ok";
      enrollMsg.textContent = `Enrolled ${data.enrolled} face embedding(s) for ${data.name}.`;
      renderPeople(data.people || []);
      enrollForm.reset();
      refreshFileList();
    } catch (err) {
      enrollMsg.hidden = false;
      enrollMsg.className = "enroll-msg err";
      enrollMsg.textContent = err.message || String(err);
    } finally {
      enrollBtn.disabled = false;
      enrollBtn.textContent = "Insert & authorize";
    }
  });

  document.getElementById("refreshFaces").addEventListener("click", () => {
    loadFaces().catch(() => {});
  });

  const objectForm = document.getElementById("objectForm");
  const itemBtn = document.getElementById("itemBtn");
  const itemMsg = document.getElementById("itemMsg");
  const itemPhotos = document.getElementById("itemPhotos");
  const itemFileList = document.getElementById("itemFileList");
  const itemDrop = document.getElementById("itemDrop");
  const itemDropText = document.getElementById("itemDropText");
  const itemList = document.getElementById("itemList");

  function renderItems(items) {
    itemList.innerHTML = "";
    if (!items || !items.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "No items yet — add a photo and a shelf above.";
      itemList.appendChild(li);
      return;
    }
    for (const item of items) {
      const li = document.createElement("li");
      const shelf = item.shelf ? ` · ${item.shelf}` : "";
      const sku = item.sku ? ` · ${item.sku}` : "";
      li.innerHTML =
        `<span class="name">${escapeHtml(item.name)}${escapeHtml(shelf)}${escapeHtml(sku)}</span>` +
        `<span class="count">${item.photo_count} photo${item.photo_count === 1 ? "" : "s"}</span>`;
      itemList.appendChild(li);
    }
  }

  function refreshItemFiles() {
    itemFileList.innerHTML = "";
    const files = itemPhotos.files;
    if (!files || !files.length) {
      itemDropText.textContent = "Drop item photos or click to choose";
      return;
    }
    itemDropText.textContent = `${files.length} file${files.length === 1 ? "" : "s"} selected`;
    for (const f of files) {
      const li = document.createElement("li");
      li.textContent = `${f.name} (${Math.round(f.size / 1024)} KB)`;
      itemFileList.appendChild(li);
    }
  }

  itemPhotos.addEventListener("change", refreshItemFiles);
  ["dragenter", "dragover"].forEach((evt) => {
    itemDrop.addEventListener(evt, (e) => {
      e.preventDefault();
      itemDrop.classList.add("drag");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    itemDrop.addEventListener(evt, (e) => {
      e.preventDefault();
      itemDrop.classList.remove("drag");
    });
  });
  itemDrop.addEventListener("drop", (e) => {
    if (e.dataTransfer?.files?.length) {
      itemPhotos.files = e.dataTransfer.files;
      refreshItemFiles();
    }
  });

  objectForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    itemMsg.hidden = true;
    itemBtn.disabled = true;
    itemBtn.textContent = "Adding…";
    const fd = new FormData();
    fd.append("name", document.getElementById("itemName").value.trim());
    fd.append("shelf", document.getElementById("itemShelf").value.trim());
    const desc = document.getElementById("itemDescription").value.trim();
    if (desc) fd.append("description", desc);
    const sku = document.getElementById("itemSku").value.trim();
    if (sku) fd.append("sku", sku);
    const count = document.getElementById("itemCount").value.trim();
    if (count) fd.append("count", count);
    const restock = document.getElementById("itemRestock").value.trim();
    if (restock) fd.append("restock", restock);
    for (const f of itemPhotos.files) {
      fd.append("photos", f, f.name);
    }

    try {
      const res = await fetch("/api/objects/enroll", { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail =
          typeof data.detail === "string"
            ? data.detail
            : data.detail?.message || JSON.stringify(data.detail || data);
        throw new Error(detail || `HTTP ${res.status}`);
      }
      itemMsg.hidden = false;
      itemMsg.className = "enroll-msg ok";
      itemMsg.textContent = `Added ${data.name}. It belongs on ${data.shelf}.`;
      renderItems(data.items || []);
      objectForm.reset();
      refreshItemFiles();
    } catch (err) {
      itemMsg.hidden = false;
      itemMsg.className = "enroll-msg err";
      itemMsg.textContent = err.message || String(err);
    } finally {
      itemBtn.disabled = false;
      itemBtn.textContent = "Add item";
    }
  });

  async function loadItems() {
    const res = await fetch("/api/objects");
    const data = await res.json();
    renderItems(data.items || []);
  }

  async function uploadRecord(formId, inputId, msgId, url, okText) {
    const form = document.getElementById(formId);
    const input = document.getElementById(inputId);
    const msg = document.getElementById(msgId);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.hidden = true;
      const file = input.files && input.files[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file, file.name);
      try {
        const res = await fetch(url, { method: "POST", body: fd });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          const detail =
            typeof data.detail === "string"
              ? data.detail
              : data.detail?.message || JSON.stringify(data.detail || data);
          throw new Error(detail || `HTTP ${res.status}`);
        }
        msg.hidden = false;
        msg.className = "enroll-msg ok";
        msg.textContent = `${okText} (${data.count || 0}).`;
        form.reset();
      } catch (err) {
        msg.hidden = false;
        msg.className = "enroll-msg err";
        msg.textContent = err.message || String(err);
      }
    });
  }

  uploadRecord("rosterUploadForm", "rosterFile", "rosterUploadMsg", "/api/records/roster", "Roster loaded");
  uploadRecord(
    "inspectionsUploadForm",
    "inspectionsFile",
    "inspectionsUploadMsg",
    "/api/records/inspections",
    "Inspections loaded"
  );
  uploadRecord("catalogUploadForm", "catalogFile", "catalogUploadMsg", "/api/records/catalog", "Catalog loaded");

  loadFaces().catch(() => {});
  loadItems().catch(() => {});
})();
