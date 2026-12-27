/** Cyber-Lab web UI entrypoint — initializes tabs and domain ES modules. */
import { initAddDevice } from "./modules/add_device.js";
import { initDebug } from "./modules/debug.js";
import { initDeviceConfig } from "./modules/device_config.js";
import { initDocker } from "./modules/docker.js";
import { initEdu } from "./modules/edu.js";
import { initFlash } from "./modules/flash.js";
import { initInventory } from "./modules/inventory.js";
import { initProjects } from "./modules/projects.js";
import { initSettings } from "./modules/settings.js";
import { initSetupHelp } from "./modules/setup_help.js";
import { initWorkspace } from "./modules/workspace.js";

const TAB_STORAGE_KEY = "inventory-app-tab";

function boot() {
  const inventory = initInventory();
  const settings = initSettings();
  initDocker();
  const workspace = initWorkspace();
  const flash = initFlash();
  initDeviceConfig();
  initDebug();
  const edu = initEdu();
  const projects = initProjects();
  initSetupHelp();

  function switchTab(tabId) {
    const panels = document.querySelectorAll(".tab-panels .tab-panel");
    const buttons = document.querySelectorAll(".tabs .tab-btn");
    const targetPanel = document.getElementById("panel-" + tabId);
    const targetBtn = document.getElementById("tab-btn-" + tabId);
    if (!targetPanel || !targetBtn) return;

    panels.forEach((p) => {
      p.classList.remove("active");
      p.setAttribute("hidden", "");
      p.setAttribute("aria-hidden", "true");
    });
    buttons.forEach((b) => {
      b.classList.remove("active");
      b.setAttribute("aria-selected", "false");
    });
    targetPanel.classList.add("active");
    targetPanel.removeAttribute("hidden");
    targetPanel.setAttribute("aria-hidden", "false");
    targetBtn.classList.add("active");
    targetBtn.setAttribute("aria-selected", "true");

    try {
      sessionStorage.setItem(TAB_STORAGE_KEY, tabId);
    } catch {
      /* storage unavailable */
    }

    if (tabId === "inventory") {
      inventory.loadManufacturers();
      inventory.fetchItems(inventory.buildInventoryQueryParams());
    }
    if (tabId === "settings") {
      settings.loadAiSettings();
      settings.loadPathSettings();
      settings.loadAiStatus();
      settings.loadPathsStatus();
    }
    if (tabId === "flash") {
      flash.loadFlashPorts(false);
      flash.loadFlashDevices();
      flash.loadFlashBuildConfig();
    }
    if (tabId === "projects") {
      projects.onProjectsTabActive();
    }
    if (tabId === "edu") {
      edu.onEduTabActive();
    }
    if (tabId === "workspace") {
      workspace.onWorkspaceTabActive();
    } else {
      workspace.onWorkspaceTabHidden();
    }
  }

  initAddDevice({ switchTab, openDetail: inventory.openDetail });

  document.querySelectorAll(".tabs .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tabId = btn.getAttribute("data-tab");
      if (tabId) switchTab(tabId);
    });
  });

  let savedTab = null;
  try {
    savedTab = sessionStorage.getItem(TAB_STORAGE_KEY);
  } catch {
    /* ignore */
  }
  if (savedTab && document.getElementById("panel-" + savedTab)) {
    switchTab(savedTab);
  } else {
    switchTab("search");
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot);
} else {
  boot();
}
