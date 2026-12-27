/** Inventory catalog search, sorting, detail/edit panel, and streaming AI query. */
import { escapeHtml, safeUrl, setupVoiceInput } from "./utils.js";

export function initInventory() {
  const searchEl = document.getElementById("search");
  const categoryEl = document.getElementById("category");
  const btnSearch = document.getElementById("btn-search");
  const tbody = document.getElementById("tbody");
  const resultsCount = document.getElementById("results-count");
  const aiQueryEl = document.getElementById("ai-query");
  const btnAi = document.getElementById("btn-ai");
  const aiAnswerEl = document.getElementById("ai-answer");
  const detailPanel = document.getElementById("detail-panel");
  const detailContent = document.getElementById("detail-content");
  const closeDetail = document.getElementById("close-detail");

  function loadCategories() {
    fetch("/api/categories")
      .then((r) => r.json())
      .then((data) => {
        const cats = data.categories || [];
        categoryEl.innerHTML = '<option value="">All categories</option>';
        cats.forEach((cat) => {
          const opt = document.createElement("option");
          opt.value = cat;
          opt.textContent = cat;
          categoryEl.appendChild(opt);
        });
        const invCat = document.getElementById("inventory-category");
        if (invCat) {
          invCat.innerHTML = '<option value="">All categories</option>';
          cats.forEach((cat) => {
            const opt = document.createElement("option");
            opt.value = cat;
            opt.textContent = cat;
            invCat.appendChild(opt);
          });
        }
      })
      .catch((err) => console.error(err));
  }

  function loadManufacturers() {
    const el = document.getElementById("inventory-manufacturer");
    if (!el) return;
    fetch("/api/items/manufacturers")
      .then((r) => r.json())
      .then((data) => {
        const list = data.manufacturers || [];
        el.innerHTML = '<option value="">All manufacturers</option>';
        list.forEach((m) => {
          const opt = document.createElement("option");
          opt.value = m;
          opt.textContent = m;
          el.appendChild(opt);
        });
      })
      .catch(() => {});
  }

  let inventorySortColumn = "category";
  let inventorySortOrder = "asc";

  function buildQueryParams() {
    const params = new URLSearchParams();
    const q = searchEl.value.trim();
    const cat = categoryEl.value.trim();
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    params.set("limit", "500");
    return params.toString();
  }

  function buildInventoryQueryParams() {
    const params = new URLSearchParams();
    const invSearch = document.getElementById("inventory-search");
    const invCat = document.getElementById("inventory-category");
    const invMfr = document.getElementById("inventory-manufacturer");
    const q = (invSearch && invSearch.value || "").trim();
    const cat = (invCat && invCat.value || "").trim();
    const mfr = (invMfr && invMfr.value || "").trim();
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    if (mfr) params.set("manufacturer", mfr);
    params.set("sort", inventorySortColumn);
    params.set("order", inventorySortOrder);
    params.set("limit", "500");
    return params.toString();
  }

  function renderTable(items) {
    resultsCount.textContent = items.total != null ? items.total : items.length;
    const list = items.items || items;
    tbody.innerHTML = list
      .map(
        (it) => `
      <tr data-id="${escapeHtml(it.id)}">
        <td class="name">${escapeHtml(it.name)}</td>
        <td class="category">${escapeHtml(it.category)}</td>
        <td class="qty">${it.quantity != null ? it.quantity : ""}</td>
        <td>${escapeHtml(it.part_number || "")}</td>
        <td>${escapeHtml(it.location || "")}</td>
        <td>${escapeHtml(it.manufacturer || "")}</td>
        <td>${safeUrl(it.datasheet_url) ? '<a href="' + escapeHtml(safeUrl(it.datasheet_url)) + '" target="_blank" rel="noopener">Link</a>' : ""}</td>
      </tr>
    `
      )
      .join("");

    tbody.querySelectorAll("tr").forEach((row) => {
      row.addEventListener("click", () => openDetail(row.dataset.id));
    });
  }

  function fetchItems(queryString) {
    const url = queryString ? "/api/items?" + queryString : "/api/items";
    fetch(url)
      .then((r) => {
        if (!r.ok) return r.json().then((j) => { throw new Error(j.error || r.statusText); });
        return r.json();
      })
      .then(renderTable)
      .catch((err) => {
        resultsCount.textContent = "—";
        tbody.innerHTML = "<tr><td colspan=\"6\">" + escapeHtml(err.message) + "</td></tr>";
      });
  }

  function runSearch() {
    fetchItems(buildQueryParams());
  }

  function runAiQuery() {
    const query = aiQueryEl.value.trim();
    if (!query) return;
    aiAnswerEl.textContent = "";
    aiAnswerEl.classList.add("has-content");
    fetch("/api/ai/query/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    })
      .then((r) => {
        if (!r.ok) return r.json().then((j) => { throw new Error(j.error || r.statusText); });
        return r.body.getReader();
      })
      .then((reader) => {
        const decoder = new TextDecoder();
        let buffer = "";
        let items = [];
        function pump() {
          return reader.read().then(({ done, value }) => {
            if (value) {
              buffer += decoder.decode(value, { stream: true });
              const lines = buffer.split("\n");
              buffer = lines.pop() || "";
              for (const line of lines) {
                if (line.startsWith("data: ")) {
                  try {
                    const data = JSON.parse(line.slice(6));
                    if (data.delta) aiAnswerEl.appendChild(document.createTextNode(data.delta));
                    if (data.done && data.items) {
                      items = data.items || [];
                      renderTable({ items, total: items.length });
                    }
                  } catch (e) { /* skip */ }
                }
              }
            }
            if (!done) return pump();
            if (buffer.startsWith("data: ")) {
              try {
                const data = JSON.parse(buffer.slice(6));
                if (data.delta) aiAnswerEl.appendChild(document.createTextNode(data.delta));
                if (data.done && data.items) {
                  items = data.items || [];
                  renderTable({ items, total: items.length });
                }
              } catch (e) { /* skip */ }
            }
          });
        }
        return pump();
      })
      .catch((err) => {
        aiAnswerEl.textContent = "Error: " + err.message;
      });
  }


  function showDetailEditForm(item) {
    const id = item.id;
    const catOpts = (window._detailCategories || []).map((c) => '<option value="' + escapeHtml(c) + '">' + escapeHtml(c) + "</option>").join("");
    detailContent.innerHTML = `
      <div class="detail-head-row">
        <h2>Edit item</h2>
      </div>
      <form id="detail-edit-form" class="detail-edit-form">
        <input type="hidden" name="id" value="${escapeHtml(id)}">
        <div class="detail-edit-field">
          <label for="detail-edit-name">Name</label>
          <input type="text" id="detail-edit-name" name="name" value="${escapeHtml(item.name || "")}" required>
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-category">Category</label>
          <input type="text" id="detail-edit-category" name="category" list="detail-edit-category-list" value="${escapeHtml(item.category || "")}" required>
          <datalist id="detail-edit-category-list">${catOpts}</datalist>
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-quantity">Quantity</label>
          <input type="number" id="detail-edit-quantity" name="quantity" min="0" value="${item.quantity != null ? item.quantity : 1}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-manufacturer">Manufacturer</label>
          <input type="text" id="detail-edit-manufacturer" name="manufacturer" value="${escapeHtml(item.manufacturer || "")}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-part_number">Part #</label>
          <input type="text" id="detail-edit-part_number" name="part_number" value="${escapeHtml(item.part_number || "")}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-model">Model</label>
          <input type="text" id="detail-edit-model" name="model" value="${escapeHtml(item.model || "")}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-location">Location</label>
          <input type="text" id="detail-edit-location" name="location" value="${escapeHtml(item.location || "")}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-datasheet_url">Datasheet URL</label>
          <input type="url" id="detail-edit-datasheet_url" name="datasheet_url" value="${escapeHtml(item.datasheet_url || "")}">
        </div>
        <div class="detail-edit-field">
          <label for="detail-edit-notes">Notes</label>
          <textarea id="detail-edit-notes" name="notes" rows="3">${escapeHtml(item.notes || "")}</textarea>
        </div>
        <div class="detail-edit-actions">
          <button type="submit" class="detail-save-btn">Save</button>
          <button type="button" class="detail-cancel-btn" id="detail-edit-cancel">Cancel</button>
          <span id="detail-edit-status" class="flash-status"></span>
        </div>
      </form>
    `;
    document.getElementById("detail-edit-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const statusEl = document.getElementById("detail-edit-status");
      const payload = {
        name: document.getElementById("detail-edit-name").value.trim(),
        category: (document.getElementById("detail-edit-category").value || "").trim(),
        quantity: parseInt(document.getElementById("detail-edit-quantity").value, 10) || 0,
        manufacturer: (document.getElementById("detail-edit-manufacturer").value || "").trim(),
        part_number: (document.getElementById("detail-edit-part_number").value || "").trim(),
        model: (document.getElementById("detail-edit-model").value || "").trim(),
        location: (document.getElementById("detail-edit-location").value || "").trim(),
        datasheet_url: (document.getElementById("detail-edit-datasheet_url").value || "").trim(),
        notes: (document.getElementById("detail-edit-notes").value || "").trim(),
      };
      if (!payload.name || !payload.category) {
        if (statusEl) { statusEl.textContent = "Name and category required."; statusEl.className = "flash-status flash-error"; }
        return;
      }
      if (statusEl) { statusEl.textContent = "Saving…"; statusEl.className = "flash-status"; }
      fetch("/api/items/" + encodeURIComponent(id), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.error) throw new Error(data.error);
          if (statusEl) { statusEl.textContent = "Saved."; statusEl.className = "flash-status flash-ok"; }
          openDetail(id);
          fetchItems(buildInventoryQueryParams());
        })
        .catch((err) => {
          if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
        });
    });
    document.getElementById("detail-edit-cancel").addEventListener("click", () => openDetail(id));
  }

  function openDetail(id) {
    fetch("/api/categories")
      .then((r) => r.json())
      .then((data) => { window._detailCategories = data.categories || []; })
      .catch(() => { window._detailCategories = []; });
    fetch("/api/items/" + encodeURIComponent(id))
      .then((r) => {
        if (!r.ok) throw new Error("Not found");
        return r.json();
      })
      .then((item) => {
        const specStr =
          item.specs && Object.keys(item.specs).length
            ? JSON.stringify(item.specs, null, 2)
            : "—";
        const tagsStr = item.tags && item.tags.length ? item.tags.join(", ") : "—";
        const usedInStr = item.used_in && item.used_in.length ? item.used_in.join(", ") : "—";
        const qty = item.quantity != null ? item.quantity : 1;
        detailContent.innerHTML = `
          <div class="detail-head-row">
            <h2>${escapeHtml(item.name)}</h2>
            <button type="button" class="detail-edit-btn" id="detail-edit-btn" data-item-id="${escapeHtml(item.id)}">Edit</button>
          </div>
          <dl>
            <dt>ID</dt><dd><code>${escapeHtml(item.id)}</code></dd>
            <dt>Category</dt><dd>${escapeHtml(item.category)}</dd>
            <dt>Quantity</dt><dd>${item.quantity != null ? item.quantity : "—"}</dd>
            <dt>Manufacturer</dt><dd>${escapeHtml(item.manufacturer || "—")}</dd>
            <dt>Part #</dt><dd>${escapeHtml(item.part_number || "—")}</dd>
            <dt>Model</dt><dd>${escapeHtml(item.model || "—")}</dd>
            <dt>Location</dt><dd>${escapeHtml(item.location || "—")}</dd>
            <dt>Used in</dt><dd>${escapeHtml(usedInStr)}</dd>
            <dt>Tags</dt><dd class="tags-list">${escapeHtml(tagsStr)}</dd>
            <dt>Specs</dt><dd><pre class="specs-json">${escapeHtml(specStr)}</pre></dd>
            <dt>Notes</dt><dd>${escapeHtml(item.notes || "—")}</dd>
            ${safeUrl(item.datasheet_url) ? "<dt>Datasheet</dt><dd><a href=\"" + escapeHtml(safeUrl(item.datasheet_url)) + "\" target=\"_blank\" rel=\"noopener\">Open</a></dd>" : ""}
          </dl>
          <div class="detail-add-to-project" id="detail-add-to-project">
            <h3>Add to project</h3>
            <p class="detail-add-hint">Add this item to a project&rsquo;s BOM.</p>
            <div class="detail-add-to-project-row">
              <select id="detail-add-to-project-select"><option value="">Select project…</option></select>
              <label for="detail-add-to-project-qty">Qty</label>
              <input type="number" id="detail-add-to-project-qty" min="1" value="${qty}">
              <button type="button" id="detail-add-to-project-btn">Add to project</button>
              <button type="button" id="detail-add-to-new-project-btn">Add to new project</button>
            </div>
            <span id="detail-add-to-project-status" class="flash-status"></span>
          </div>
        `;
        const sel = document.getElementById("detail-add-to-project-select");
        const statusEl = document.getElementById("detail-add-to-project-status");
        fetch("/api/projects")
          .then((r) => r.json())
          .then((data) => {
            (data.projects || []).forEach((p) => {
              const opt = document.createElement("option");
              opt.value = p.id;
              opt.textContent = p.title || p.id;
              sel.appendChild(opt);
            });
          })
          .catch(() => {});
        document.getElementById("detail-add-to-project-btn").addEventListener("click", () => {
          const projectId = (sel.value || "").trim();
          if (!projectId) {
            if (statusEl) { statusEl.textContent = "Select a project."; statusEl.className = "flash-status flash-error"; }
            return;
          }
          const qtyInput = document.getElementById("detail-add-to-project-qty");
          const quantity = Math.max(1, parseInt(qtyInput.value, 10) || 1);
          statusEl.textContent = "";
          fetch("/api/projects/" + encodeURIComponent(projectId) + "/bom/items", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ item_id: item.id, quantity }),
          })
            .then((r) => r.json())
            .then((data) => {
              if (data.error) throw new Error(data.error);
              if (statusEl) { statusEl.textContent = "Added to BOM."; statusEl.className = "flash-status flash-ok"; }
            })
            .catch((err) => {
              if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
            });
        });
        document.getElementById("detail-add-to-new-project-btn").addEventListener("click", () => {
          const qtyInput = document.getElementById("detail-add-to-project-qty");
          const quantity = Math.max(1, parseInt(qtyInput.value, 10) || 1);
          const newTitle = (item.name && item.name.trim()) ? item.name.trim() + " project" : "New project";
          statusEl.textContent = "Creating project…";
          statusEl.className = "flash-status";
          fetch("/api/projects", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: newTitle, description: "", parts_bom: [], conversation: [] }),
          })
            .then((r) => r.json())
            .then((data) => {
              if (data.error) throw new Error(data.error);
              const newId = data.id;
              const projectTitle = (data.project && data.project.title) ? data.project.title : newTitle;
              return fetch("/api/projects/" + encodeURIComponent(newId) + "/bom/items", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ item_id: item.id, quantity }),
              }).then((r) => r.json()).then((bomData) => {
                if (bomData.error) throw new Error(bomData.error);
                return { newId, projectTitle };
              });
            })
            .then(({ newId, projectTitle }) => {
              const opt = document.createElement("option");
              opt.value = newId;
              opt.textContent = projectTitle;
              opt.selected = true;
              sel.appendChild(opt);
              if (statusEl) { statusEl.textContent = "Created project and added item."; statusEl.className = "flash-status flash-ok"; }
            })
            .catch((err) => {
              if (statusEl) { statusEl.textContent = "Error: " + err.message; statusEl.className = "flash-status flash-error"; }
            });
        });
        document.getElementById("detail-edit-btn")?.addEventListener("click", () => showDetailEditForm(item));
        detailPanel.hidden = false;
      })
      .catch(() => {
        detailContent.innerHTML = "<p>Item not found.</p>";
        detailPanel.hidden = false;
      });
  }



  closeDetail.addEventListener("click", () => (detailPanel.hidden = true));
  btnSearch.addEventListener("click", runSearch);
  searchEl.addEventListener("keydown", (e) => e.key === "Enter" && runSearch());
  btnAi.addEventListener("click", runAiQuery);
  aiQueryEl.addEventListener("keydown", (e) => e.key === "Enter" && runAiQuery());


  document.getElementById("inventory-btn-apply")?.addEventListener("click", () => fetchItems(buildInventoryQueryParams()));
  document.querySelectorAll("#inventory-table .sortable").forEach((th) => {
    th.addEventListener("click", () => {
      const col = (th.getAttribute("data-sort") || "category").toLowerCase();
      if (inventorySortColumn === col) inventorySortOrder = inventorySortOrder === "asc" ? "desc" : "asc";
      else { inventorySortColumn = col; inventorySortOrder = "asc"; }
      fetchItems(buildInventoryQueryParams());
    });
  });

  setupVoiceInput(aiQueryEl, document.getElementById("btn-ai-voice"));
  loadCategories();
  fetchItems();

  return { loadCategories, loadManufacturers, fetchItems, buildInventoryQueryParams, openDetail };
}
