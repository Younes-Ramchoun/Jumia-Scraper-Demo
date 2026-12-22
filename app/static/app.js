const state = {
  page: 1,
  pageSize: 20,
  selected: new Set(),
  searchTimer: null,
};
let lastRefreshedFinish = null;
let statusPollTimer = null;
let statusPollInFlight = false;
let statusPollFailureLogged = false;

const $ = (selector) => document.querySelector(selector);

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("visible");
  window.setTimeout(() => toast.classList.remove("visible"), 2600);
}

function formatPrice(value) {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("fr-MA", {
    style: "currency",
    currency: "MAD",
    maximumFractionDigits: 2,
  }).format(value);
}

function escapeHtml(value) {
  const element = document.createElement("div");
  element.textContent = value ?? "";
  return element.innerHTML;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = "Erreur de communication";
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return response;
}

function switchView(view) {
  document.querySelectorAll(".view").forAll?.();
  document.querySelectorAll(".view").forEach((element) => {
    element.classList.toggle("active", element.id === `${view}-view`);
  });
  document.querySelectorAll(".nav-item").forEach((element) => {
    element.classList.toggle("active", element.dataset.view === view);
  });
  $("#page-title").textContent =
    view === "dashboard" ? "Tableau de bord" : "Gestion des produits";
}

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.view));
});
document.querySelectorAll("[data-view-link]").forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.viewLink));
});

async function loadStats() {
  const response = await api("/api/stats");
  const stats = await response.json();
  $("#stat-total").textContent = stats.total.toLocaleString("fr-FR");
  $("#stat-average").textContent = formatPrice(stats.avg_price);
  $("#stat-min").textContent = formatPrice(stats.min_price);
  $("#stat-max").textContent = formatPrice(stats.max_price);
  $("#latest-date").textContent = stats.latest
    ? `Dernière mise à jour: ${new Date(stats.latest).toLocaleString("fr-FR")}`
    : "Aucune collecte enregistrée";

  const chart = $("#query-chart");
  chart.innerHTML = "";
  if (!stats.queries.length) {
    chart.innerHTML = '<span style="color:#9aa0ab;font-size:12px">Aucune donnée collectée</span>';
    return;
  }
  const max = Math.max(...stats.queries.map((item) => item.count));
  stats.queries.forEach((item) => {
    const element = document.createElement("div");
    element.className = "bar-item";
    element.innerHTML = `
      <span class="bar-value">${item.count}</span>
      <div class="bar" style="height:${Math.max(8, item.count / max * 120)}px"></div>
      <span class="bar-label" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
    `;
    chart.appendChild(element);
  });
}

async function loadCategories(syncIfEmpty = false) {
  const response = await api("/api/categories");
  const data = await response.json();
  const categorySelect = $("#category-input");
  const filterSelect = $("#category-filter");
  const selectedCategory = categorySelect.value;
  const selectedFilter = filterSelect.value;

  categorySelect.innerHTML = '<option value="">Mot-clé seulement</option>';
  filterSelect.innerHTML = '<option value="">Toutes les catégories</option>';
  data.items.forEach((category) => {
    const option = document.createElement("option");
    option.value = category.id;
    option.textContent = category.name;
    categorySelect.appendChild(option);
    filterSelect.appendChild(option.cloneNode(true));
  });
  categorySelect.value = selectedCategory;
  filterSelect.value = selectedFilter;

  $("#categories-status").textContent = data.total
    ? `${data.total} catégories disponibles`
    : "Aucune catégorie chargée";

  if (!data.total && syncIfEmpty) await syncCategories();
}

async function syncCategories() {
  const button = $("#sync-categories");
  button.disabled = true;
  $("#categories-status").textContent = "Récupération des catégories Jumia...";
  try {
    const response = await api("/api/categories/sync", { method: "POST" });
    const result = await response.json();
    await loadCategories();
    showToast(`${result.total} catégories synchronisées`);
  } catch (error) {
    $("#categories-status").textContent = `Synchronisation impossible : ${error.message}`;
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
}

async function loadRecent() {
  const response = await api("/api/products?page_size=4");
  const data = await response.json();
  const container = $("#recent-products");
  container.innerHTML = "";
  data.items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "recent-card";
    card.innerHTML = `
      <img src="${escapeHtml(item.image_url)}" alt="" onerror="this.style.opacity=.15">
      <div>
        <strong title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</strong>
        <span>${escapeHtml(item.price)}</span>
      </div>
    `;
    container.appendChild(card);
  });
  if (!data.items.length) {
    container.innerHTML = '<span style="color:#9aa0ab;font-size:12px">Aucun produit récent</span>';
  }
}

async function loadProducts() {
  const search = $("#search-input").value.trim();
  const params = new URLSearchParams({
    page: state.page,
    page_size: state.pageSize,
    search,
  });
  const categoryId = $("#category-filter").value;
  if (categoryId) params.set("category_id", categoryId);
  const response = await api(`/api/products?${params}`);
  const data = await response.json();
  if (state.page > data.pages) {
    state.page = data.pages;
    return loadProducts();
  }
  const body = $("#products-body");
  body.innerHTML = "";

  data.items.forEach((item) => {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td><input type="checkbox" class="row-check" value="${item.id}" ${state.selected.has(item.id) ? "checked" : ""}></td>
      <td>
        <div class="product-cell">
          <img src="${escapeHtml(item.image_url)}" alt="" onerror="this.style.opacity=.15">
          <a href="${escapeHtml(item.product_url)}" target="_blank" rel="noopener">${escapeHtml(item.name)}</a>
        </div>
      </td>
      <td class="price-cell">${escapeHtml(item.price)}</td>
      <td><span class="category-tag">${escapeHtml(item.category || "Non classé")}</span></td>
      <td><span class="query-tag">${escapeHtml(item.query || "—")}</span></td>
      <td>
        <div class="row-actions">
          <button class="open-row" data-url="${escapeHtml(item.product_url)}" title="Ouvrir">↗</button>
          <button class="delete-row" data-id="${item.id}" title="Supprimer">🗑</button>
        </div>
      </td>
    `;
    body.appendChild(row);
  });

  $("#empty-state").hidden = data.items.length !== 0;
  $("#empty-state span").textContent = search
    ? "Aucun résultat pour cette recherche."
    : categoryId
      ? "Aucun produit dans cette catégorie."
      : "Lancez une collecte pour afficher les résultats.";
  $("table").style.display = data.items.length ? "table" : "none";
  $("#pagination-label").textContent = `${data.total.toLocaleString("fr-FR")} produits`;
  $("#page-label").textContent = `Page ${data.page} / ${data.pages}`;
  $("#previous-page").disabled = data.page <= 1;
  $("#next-page").disabled = data.page >= data.pages;
  $("#select-all").checked = false;
  updateSelectionActions();
}

function updateSelectionActions() {
  $("#delete-selected").disabled = state.selected.size === 0;
  $("#delete-selected").textContent =
    state.selected.size ? `Supprimer (${state.selected.size})` : "Supprimer la sélection";
}

async function refreshAll() {
  await Promise.all([loadStats(), loadRecent(), loadProducts()]);
}

$("#refresh-button").addEventListener("click", () => {
  refreshAll();
  loadCategories();
  showToast("Données actualisées");
});

$("#sync-categories").addEventListener("click", syncCategories);

$("#search-input").addEventListener("input", () => {
  window.clearTimeout(state.searchTimer);
  state.searchTimer = window.setTimeout(() => {
    state.page = 1;
    loadProducts();
  }, 250);
});

$("#category-filter").addEventListener("change", () => {
  state.page = 1;
  loadProducts();
});

$("#previous-page").addEventListener("click", () => {
  if (state.page > 1) {
    state.page -= 1;
    loadProducts();
  }
});
$("#next-page").addEventListener("click", () => {
  state.page += 1;
  loadProducts();
});

$("#products-body").addEventListener("change", (event) => {
  if (!event.target.classList.contains("row-check")) return;
  const id = Number(event.target.value);
  event.target.checked ? state.selected.add(id) : state.selected.delete(id);
  updateSelectionActions();
});

$("#select-all").addEventListener("change", (event) => {
  document.querySelectorAll(".row-check").forEach((checkbox) => {
    const id = Number(checkbox.value);
    checkbox.checked = event.target.checked;
    event.target.checked ? state.selected.add(id) : state.selected.delete(id);
  });
  updateSelectionActions();
});

$("#products-body").addEventListener("click", async (event) => {
  if (event.target.classList.contains("open-row")) {
    window.open(event.target.dataset.url, "_blank", "noopener");
  }
  if (event.target.classList.contains("delete-row")) {
    if (!window.confirm("Supprimer ce produit ?")) return;
    await api(`/api/products/${event.target.dataset.id}`, { method: "DELETE" });
    state.selected.delete(Number(event.target.dataset.id));
    await refreshAll();
    showToast("Produit supprimé");
  }
});

$("#delete-selected").addEventListener("click", async () => {
  if (!state.selected.size || !window.confirm(`Supprimer ${state.selected.size} produit(s) ?`)) return;
  await api("/api/products/delete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids: [...state.selected] }),
  });
  state.selected.clear();
  await refreshAll();
  showToast("Sélection supprimée");
});

$("#delete-all").addEventListener("click", async () => {
  if (!window.confirm("Supprimer tous les produits de la base ?")) return;
  await api("/api/products", { method: "DELETE" });
  state.selected.clear();
  await refreshAll();
  showToast("Produits supprimés");
});

$("#export-csv").addEventListener("click", () => window.open("/api/export?format=csv", "_blank"));
$("#export-xlsx").addEventListener("click", () => window.open("/api/export?format=xlsx", "_blank"));

async function startScrape() {
  const query = $("#query-input").value.trim();
  const categoryId = $("#category-input").value;
  const pages = Number($("#pages-input").value);
  if (!query && !categoryId) {
    return showToast("Saisissez un mot-clé ou choisissez une catégorie");
  }
  try {
    const response = await api("/api/scrape", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: query || null,
        category_id: categoryId ? Number(categoryId) : null,
        pages,
      }),
    });
    const result = await response.json();
    showToast(result.message);
  } catch (error) {
    showToast(error.message);
  }
}

$("#start-button").addEventListener("click", startScrape);
$("#stop-button").addEventListener("click", async () => {
  await api("/api/scrape/stop", { method: "POST" });
  showToast("Arrêt demandé");
});

async function pollStatus() {
  if (statusPollInFlight) return;
  statusPollInFlight = true;
  let running = false;
  try {
    const response = await api("/api/status");
    const status = await response.json();
    running = status.running;
    statusPollFailureLogged = false;
    $("#start-button").disabled = running;
    $("#stop-button").disabled = !running;
    $("#progress-wrap").hidden = !running && status.finished_at === null;
    $("#live-status").innerHTML = running
      ? "<i></i> Collecte en cours"
      : "<i></i> Prêt";
    $("#footer-status").textContent = running ? "Scraping" : "Disponible";
    $("#progress-message").textContent = status.message;
    $("#progress-page").textContent =
      `${status.current_page} / ${status.pages_requested}`;
    $("#progress-bar").style.width =
      `${status.pages_requested ? status.current_page / status.pages_requested * 100 : 0}%`;

    if (
      !running &&
      status.finished_at &&
      status.finished_at !== lastRefreshedFinish
    ) {
      lastRefreshedFinish = status.finished_at;
      await refreshAll();
    }
  } catch (error) {
    if (!statusPollFailureLogged) {
      console.error("Impossible de récupérer l'état du scraper.", error);
      statusPollFailureLogged = true;
    }
  } finally {
    statusPollInFlight = false;
    const delay = document.hidden ? 30000 : running ? 2000 : 15000;
    statusPollTimer = window.setTimeout(pollStatus, delay);
  }
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    window.clearTimeout(statusPollTimer);
    pollStatus();
  }
});

refreshAll();
loadCategories(true).catch((error) => {
  $("#categories-status").textContent = `Chargement impossible : ${error.message}`;
  showToast(error.message);
});
pollStatus();
