(() => {
  "use strict";

  const TOTAL_SLOTS = 20;
  const CAR_SLOTS = 14;
  const BIKE_SLOTS = 6;
  const RATE_CAR = 30;
  const RATE_BIKE = 15;
  const INITIAL_TICKET_ID = 1001;
  const MAX_MANUAL_HOURS = 720;
  const MAX_LOGIN_ATTEMPTS = 3;
  const LOCKOUT_MS = 30_000;
  const STORAGE_KEY = "parkwise_demo_state_v1";
  const SESSION_KEY = "parkwise_demo_session_v1";
  const GAUGE_CIRCUMFERENCE = 2 * Math.PI * 72; // 452.39
  const REG_PATTERN = /^[A-Z0-9-]{4,19}$/;
  const SVG_NS = "http://www.w3.org/2000/svg";

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let state = loadState();
  let failedAttempts = 0;
  let lockedUntil = 0;
  let modalRegNo = null;
  let historyFilter = "ALL";
  let currentTab = "map";
  const kpiCurrent = { total: 0, occupied: 0, available: 0, revenue: 0 };

  function createEmptySlots() {
    const slots = [];
    for (let i = 1; i <= TOTAL_SLOTS; i++) {
      slots.push({
        slot_no: i,
        vehicle_type: i <= CAR_SLOTS ? "CAR" : "BIKE",
        is_occupied: false,
        ticket_id: null,
        reg_no: "",
        owner_name: "",
        entry_time: null,
      });
    }
    return slots;
  }

  function createInitialState() {
    const nowSec = Math.floor(Date.now() / 1000);
    const slots = createEmptySlots();

    slots[0] = {
      slot_no: 1,
      vehicle_type: "CAR",
      is_occupied: true,
      ticket_id: 1001,
      reg_no: "MH12AB1234",
      owner_name: "Rahul Sharma",
      entry_time: nowSec - 7200,
    };
    slots[3] = {
      slot_no: 4,
      vehicle_type: "CAR",
      is_occupied: true,
      ticket_id: 1002,
      reg_no: "TS09EK4421",
      owner_name: "Ananya Reddy",
      entry_time: nowSec - 5400,
    };
    slots[14] = {
      slot_no: 15,
      vehicle_type: "BIKE",
      is_occupied: true,
      ticket_id: 1003,
      reg_no: "KA05XY9999",
      owner_name: "Priya Nair",
      entry_time: nowSec - 3600,
    };

    const history = [
      {
        ticket_id: 1000,
        slot_no: 2,
        vehicle_type: "CAR",
        reg_no: "DL01CD5678",
        owner_name: "Amit Verma",
        entry_time: nowSec - 14400,
        exit_time: nowSec - 3600,
        hours: 3,
        rate_per_hour: RATE_CAR,
        total_charge: 90,
      },
      {
        ticket_id: 999,
        slot_no: 16,
        vehicle_type: "BIKE",
        reg_no: "MH14GH2020",
        owner_name: "Kabir Mehta",
        entry_time: nowSec - 10800,
        exit_time: nowSec - 4200,
        hours: 2,
        rate_per_hour: RATE_BIKE,
        total_charge: 30,
      },
    ];

    return { next_ticket_id: 1004, slots, history };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return createInitialState();
      const parsed = JSON.parse(raw);
      if (!parsed || !Array.isArray(parsed.slots) || parsed.slots.length !== TOTAL_SLOTS) {
        return createInitialState();
      }
      if (!Array.isArray(parsed.history)) parsed.history = [];
      if (typeof parsed.next_ticket_id !== "number" || parsed.next_ticket_id < INITIAL_TICKET_ID) {
        parsed.next_ticket_id = INITIAL_TICKET_ID;
      }
      return parsed;
    } catch {
      return createInitialState();
    }
  }

  function saveState() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  }

  function getRate(vehicleType) {
    return vehicleType === "BIKE" ? RATE_BIKE : RATE_CAR;
  }

  function formatTimestamp(epochSec) {
    if (!epochSec) return "N/A";
    const d = new Date(epochSec * 1000);
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function findActiveIndexByReg(regNo) {
    const query = regNo.trim().toUpperCase();
    return state.slots.findIndex((s) => s.is_occupied && s.reg_no === query);
  }

  function findAvailableIndex(vehicleType) {
    const start = vehicleType === "CAR" ? 0 : CAR_SLOTS;
    const end = vehicleType === "CAR" ? CAR_SLOTS : TOTAL_SLOTS;
    for (let i = start; i < end; i++) {
      if (!state.slots[i].is_occupied) return i;
    }
    return -1;
  }

  function validateReg(raw) {
    const reg = raw.trim().toUpperCase();
    if (reg.length < 4) {
      return { error: "Registration number must be at least 4 characters (e.g., MH12AB1234)." };
    }
    if (!REG_PATTERN.test(reg)) {
      return { error: "Use only letters, digits, or '-' in registration number (no spaces)." };
    }
    return { value: reg };
  }

  function validateOwner(raw) {
    const owner = raw.trim();
    if (!owner) return { error: "Owner name cannot be empty." };
    if (owner.includes("|")) return { error: "The '|' character is not allowed in owner name." };
    if (owner.length > 39) return { error: "Owner name must be at most 39 characters." };
    return { value: owner };
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svgEl(tag, attrs = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    return node;
  }

  function buildVehicleSVG(type) {
    if (type === "BIKE") {
      const svg = svgEl("svg", { viewBox: "0 0 60 30", class: "vehicle-svg", "aria-hidden": "true" });
      svg.appendChild(svgEl("rect", { x: 4, y: 10, width: 14, height: 10, rx: 5, fill: "#fb7185" }));
      svg.appendChild(svgEl("rect", { x: 42, y: 10, width: 14, height: 10, rx: 5, fill: "#fb7185" }));
      svg.appendChild(svgEl("rect", { x: 14, y: 9, width: 32, height: 12, rx: 6, fill: "#e2e8f0" }));
      svg.appendChild(svgEl("rect", { x: 24, y: 11, width: 14, height: 8, rx: 3, fill: "#1e293b" }));
      svg.appendChild(svgEl("line", { x1: 44, y1: 4, x2: 44, y2: 26, stroke: "#cbd5e1", "stroke-width": 2.5, "stroke-linecap": "round" }));
      return svg;
    }
    const svg = svgEl("svg", { viewBox: "0 0 64 32", class: "vehicle-svg", "aria-hidden": "true" });
    svg.appendChild(svgEl("rect", { x: 2, y: 5, width: 60, height: 22, rx: 7, fill: "#f43f5e", opacity: "0.9" }));
    svg.appendChild(svgEl("rect", { x: 13, y: 7, width: 36, height: 18, rx: 5, fill: "#0f172a", opacity: "0.78" }));
    svg.appendChild(svgEl("rect", { x: 22, y: 9, width: 18, height: 14, rx: 3, fill: "#fb7185", opacity: "0.65" }));
    svg.appendChild(svgEl("rect", { x: 58, y: 7, width: 4, height: 5, rx: 1.5, fill: "#fef08a" }));
    svg.appendChild(svgEl("rect", { x: 58, y: 20, width: 4, height: 5, rx: 1.5, fill: "#fef08a" }));
    return svg;
  }

  function buildBarcodeSVG(seedNumber) {
    const svg = svgEl("svg", { viewBox: "0 0 220 36", class: "ticket-barcode", "aria-hidden": "true" });
    let x = 6;
    let seed = Number(seedNumber) || 1001;
    while (x < 210) {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      const w = (seed % 3) + 1.5;
      const gap = ((seed >> 3) % 3) + 1.8;
      if (x + w < 214) {
        svg.appendChild(svgEl("rect", { x: x.toFixed(1), y: 2, width: w.toFixed(1), height: 32, fill: "#0f172a" }));
      }
      x += w + gap;
    }
    return svg;
  }

  function buildTicketBox(record, isReceipt) {
    const wrap = el("div", "ticket-wrap");
    const box = el("div", "ticket-box");

    const head = el("div", "ticket-head");
    head.appendChild(el("div", "ticket-brand", "PARKWISE"));
    head.appendChild(
      el("div", "ticket-sub", isReceipt ? "CHECKOUT PAYMENT RECEIPT" : "SMART PARKING ENTRY PASS")
    );
    box.appendChild(head);

    const rows = [
      ["Ticket ID", `PW-${record.ticket_id}`],
      [isReceipt ? "Bay Freed" : "Assigned Bay", `Slot ${String(record.slot_no).padStart(2, "0")}`],
      ["Vehicle Type", record.vehicle_type],
      ["Reg Number", record.reg_no],
      ["Owner Name", record.owner_name],
      ["Entry Time", formatTimestamp(record.entry_time)],
    ];

    if (isReceipt) {
      rows.push(["Exit Time", formatTimestamp(record.exit_time)]);
      rows.push(["Duration", `${record.hours} hour(s)`]);
      rows.push(["Rate", `Rs. ${record.rate_per_hour} / hr`]);
    } else {
      rows.push(["Hourly Rate", `Rs. ${getRate(record.vehicle_type)} / hr (min 1 hr)`]);
    }

    for (const [k, v] of rows) {
      const row = el("div", "ticket-row");
      row.appendChild(el("span", "", k));
      row.appendChild(el("strong", "", v));
      box.appendChild(row);
    }

    if (isReceipt) {
      const total = el("div", "ticket-row ticket-total");
      total.appendChild(el("span", "", "TOTAL CHARGE"));
      total.appendChild(el("span", "", `Rs. ${record.total_charge}`));
      box.appendChild(total);
    }

    box.appendChild(buildBarcodeSVG(record.ticket_id));
    box.appendChild(
      el("div", "ticket-foot", isReceipt ? "Thank you for parking with ParkWise. Drive safely." : "Keep this pass handy for instant checkout.")
    );

    wrap.appendChild(box);
    return wrap;
  }

  /* Animated Toast Notifications */
  function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    const toast = el("div", `toast toast-${type}`, message);
    toast.appendChild(el("div", "toast-progress"));
    container.appendChild(toast);

    window.setTimeout(() => {
      toast.classList.add("leaving");
      window.setTimeout(() => toast.remove(), 300);
    }, 4200);
  }

  function setError(id, message) {
    const node = document.getElementById(id);
    if (!message) {
      node.textContent = "";
      node.classList.add("hidden");
    } else {
      node.textContent = message;
      node.classList.remove("hidden");
    }
  }

  /* Smooth Count-Up Animation for KPI Numbers */
  function animateNumber(elementId, key, target, prefix = "") {
    const node = document.getElementById(elementId);
    const startVal = kpiCurrent[key];
    kpiCurrent[key] = target;

    if (prefersReducedMotion || startVal === target) {
      node.textContent = `${prefix}${target}`;
      return;
    }

    const duration = 560;
    const startTime = performance.now();
    const tick = (now) => {
      const t = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      const val = Math.round(startVal + (target - startVal) * eased);
      node.textContent = `${prefix}${val}`;
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  /* Sliding Pill Tab Indicator */
  function positionTabIndicator() {
    const activeBtn = document.querySelector(`.tab-btn[data-tab="${currentTab}"]`);
    const indicator = document.getElementById("tab-indicator");
    const shell = document.querySelector(".tabs-shell");
    if (!activeBtn || !indicator || !shell) return;

    const btnRect = activeBtn.getBoundingClientRect();
    const shellRect = shell.getBoundingClientRect();
    const x = btnRect.left - shellRect.left - 6;
    const y = btnRect.top - shellRect.top - 6;
    indicator.style.width = `${btnRect.width}px`;
    indicator.style.height = `${btnRect.height}px`;
    indicator.style.transform = `translate(${x}px, ${y}px)`;
  }

  function switchTab(tabName) {
    currentTab = tabName;
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${tabName}`);
    });
    positionTabIndicator();
    if (tabName === "checkout") updateFarePreview();
    if (tabName === "report") renderReport();
  }

  function openTicketModal(slot) {
    modalRegNo = slot.reg_no;
    document.getElementById("modal-title").textContent = `Bay ${String(slot.slot_no).padStart(2, "0")} · ${slot.reg_no}`;
    document.getElementById("modal-body").replaceChildren(buildTicketBox(slot, false));
    document.getElementById("ticket-modal").classList.remove("hidden");
  }

  function closeModal() {
    document.getElementById("ticket-modal").classList.add("hidden");
    modalRegNo = null;
  }

  /* Mouse Spotlight Effect on Glass Cards & Bay Tiles */
  document.addEventListener("pointermove", (e) => {
    const target = e.target.closest(".spotlight, .slot-tile");
    if (!target) return;
    const rect = target.getBoundingClientRect();
    target.style.setProperty("--mx", `${e.clientX - rect.left}px`);
    target.style.setProperty("--my", `${e.clientY - rect.top}px`);
  });

  /* Rendering Functions */
  function renderKPIs() {
    const carOcc = state.slots.slice(0, CAR_SLOTS).filter((s) => s.is_occupied).length;
    const bikeOcc = state.slots.slice(CAR_SLOTS).filter((s) => s.is_occupied).length;
    const totalOcc = carOcc + bikeOcc;
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);

    animateNumber("kpi-total", "total", TOTAL_SLOTS);
    animateNumber("kpi-occupied", "occupied", totalOcc);
    animateNumber("kpi-available", "available", TOTAL_SLOTS - totalOcc);
    animateNumber("kpi-revenue", "revenue", totalRev, "Rs. ");

    document.getElementById("kpi-occ-pct").textContent = `${((totalOcc / TOTAL_SLOTS) * 100).toFixed(1)}% utilization`;
    document.getElementById("kpi-avail-meta").textContent = `Cars: ${CAR_SLOTS - carOcc} · Bikes: ${BIKE_SLOTS - bikeOcc}`;
    document.getElementById("kpi-checkouts").textContent = `${state.history.length} completed checkout${state.history.length === 1 ? "" : "s"}`;
  }

  function renderOverview() {
    const occupiedSlots = state.slots.filter((slot) => slot.is_occupied).length;
    const availableSlots = TOTAL_SLOTS - occupiedSlots;
    const hour = new Date().getHours();
    const greeting = hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening";

    document.getElementById("overview-greeting").textContent = greeting;
    document.getElementById("overview-ready-count").textContent = availableSlots;
    document.getElementById("overview-map-summary").textContent = `${occupiedSlots} occupied · ${availableSlots} available`;
    document.getElementById("overview-map").setAttribute(
      "aria-label",
      `Live facility map showing ${occupiedSlots} occupied and ${availableSlots} available parking bays.`
    );

    const renderMiniBays = (containerId, slots) => {
      const bays = slots.map((slot) => el("span", `mini-bay ${slot.is_occupied ? "busy" : "free"}`));
      document.getElementById(containerId).replaceChildren(...bays);
    };

    renderMiniBays("overview-car-bays", state.slots.slice(0, CAR_SLOTS));
    renderMiniBays("overview-bike-bays", state.slots.slice(CAR_SLOTS));
  }

  function renderSlotGrid(containerId, slots) {
    const grid = document.getElementById(containerId);
    const nodes = slots.map((slot, i) => {
      const btn = el("button", `slot-tile ${slot.is_occupied ? "busy" : "free"}`);
      btn.type = "button";
      btn.style.animationDelay = `${Math.min(i * 0.03, 0.36)}s`;

      const top = el("div", "slot-top");
      top.append(el("span", "slot-num", `BAY ${String(slot.slot_no).padStart(2, "0")}`), el("span", "slot-led"));
      btn.appendChild(top);

      const iconWrap = el("div", "slot-icon-wrap");
      if (slot.is_occupied) {
        iconWrap.appendChild(buildVehicleSVG(slot.vehicle_type));
      } else {
        iconWrap.appendChild(el("div", "slot-open-lines", "OPEN"));
      }
      btn.appendChild(iconWrap);

      btn.appendChild(
        el("div", "slot-meta", slot.is_occupied ? slot.reg_no : `Rs. ${getRate(slot.vehicle_type)}/hr`)
      );

      btn.addEventListener("click", () => {
        if (slot.is_occupied) {
          openTicketModal(slot);
        } else {
          document.getElementById("park-type").value = slot.vehicle_type;
          switchTab("park");
          document.getElementById("park-reg").focus();
        }
      });
      return btn;
    });
    grid.replaceChildren(...nodes);
  }

  function renderOccupiedTable() {
    const tbody = document.getElementById("occupied-tbody");
    const occupied = state.slots.filter((s) => s.is_occupied);
    const carOcc = occupied.filter((s) => s.vehicle_type === "CAR").length;
    const bikeOcc = occupied.filter((s) => s.vehicle_type === "BIKE").length;

    document.getElementById("car-zone-counter").textContent = `${carOcc} / ${CAR_SLOTS} busy`;
    document.getElementById("bike-zone-counter").textContent = `${bikeOcc} / ${BIKE_SLOTS} busy`;
    document.getElementById("active-count-badge").textContent = `${occupied.length} active`;

    if (occupied.length === 0) {
      const tr = el("tr");
      const td = el("td", "muted", "All 20 bays are currently open.");
      td.colSpan = 7;
      tr.appendChild(td);
      tbody.replaceChildren(tr);
      return;
    }

    const rows = occupied.map((s) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", `Bay ${String(s.slot_no).padStart(2, "0")}`));
      tr.appendChild(el("td", "mono", `PW-${s.ticket_id}`));

      const typeTd = el("td");
      typeTd.appendChild(el("span", `pill ${s.vehicle_type === "CAR" ? "pill-car" : "pill-bike"}`, s.vehicle_type));
      tr.appendChild(typeTd);

      tr.appendChild(el("td", "mono", s.reg_no));
      tr.appendChild(el("td", "", s.owner_name));
      tr.appendChild(el("td", "mono", formatTimestamp(s.entry_time)));

      const actTd = el("td");
      const group = el("div", "btn-group");
      const ticketBtn = el("button", "btn btn-glass btn-sm", "Pass");
      ticketBtn.type = "button";
      ticketBtn.addEventListener("click", () => openTicketModal(s));

      const outBtn = el("button", "btn btn-outline btn-sm", "Checkout");
      outBtn.type = "button";
      outBtn.addEventListener("click", () => {
        document.getElementById("checkout-reg").value = s.reg_no;
        document.getElementById("checkout-select").value = s.reg_no;
        switchTab("checkout");
        updateFarePreview();
      });

      group.append(ticketBtn, outBtn);
      actTd.appendChild(group);
      tr.appendChild(actTd);
      return tr;
    });

    tbody.replaceChildren(...rows);
  }

  function renderCheckoutDropdown() {
    const sel = document.getElementById("checkout-select");
    const current = sel.value;
    const first = el("option", "", "-- Choose a parked vehicle --");
    first.value = "";
    const opts = [first];

    state.slots
      .filter((s) => s.is_occupied)
      .forEach((s) => {
        const opt = el("option", "", `${s.reg_no} — Bay ${String(s.slot_no).padStart(2, "0")} (${s.vehicle_type})`);
        opt.value = s.reg_no;
        opts.push(opt);
      });
    sel.replaceChildren(...opts);
    if (state.slots.some((s) => s.is_occupied && s.reg_no === current)) {
      sel.value = current;
    }
  }

  function updateFarePreview() {
    const preview = document.getElementById("fare-preview");
    const idx = findActiveIndexByReg(document.getElementById("checkout-reg").value);
    if (idx === -1) {
      preview.classList.add("hidden");
      return;
    }
    const slot = state.slots[idx];
    const mode = document.getElementById("checkout-mode").value;
    let hours = 1;
    if (mode === "auto") {
      const elapsed = Math.floor(Date.now() / 1000) - slot.entry_time;
      hours = elapsed <= 0 ? 1 : Math.min(MAX_MANUAL_HOURS, Math.ceil(elapsed / 3600));
    } else {
      const parsed = parseInt(document.getElementById("checkout-hours").value, 10);
      hours = Number.isInteger(parsed) && parsed >= 1 && parsed <= MAX_MANUAL_HOURS ? parsed : 1;
    }
    const rate = getRate(slot.vehicle_type);
    preview.textContent = `${slot.reg_no} · Bay ${String(slot.slot_no).padStart(2, "0")} · ${hours} hr × Rs. ${rate} = Rs. ${hours * rate}`;
    preview.classList.remove("hidden");
  }

  function renderHistory() {
    const tbody = document.getElementById("history-tbody");
    const totals = document.getElementById("history-totals");
    const filtered = historyFilter === "ALL"
      ? state.history
      : state.history.filter((r) => r.vehicle_type === historyFilter);
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);
    const carCount = state.history.filter((r) => r.vehicle_type === "CAR").length;
    const bikeCount = state.history.filter((r) => r.vehicle_type === "BIKE").length;

    totals.replaceChildren(
      el("span", "stat-pill", `Total: ${state.history.length}`),
      el("span", "stat-pill", `Cars: ${carCount} · Bikes: ${bikeCount}`),
      el("span", "stat-pill", `Earned: Rs. ${totalRev}`)
    );

    if (filtered.length === 0) {
      const tr = el("tr");
      const td = el("td", "muted", "No matching checkout records yet.");
      td.colSpan = 9;
      tr.appendChild(td);
      tbody.replaceChildren(tr);
      return;
    }

    const rows = filtered.map((r) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", `PW-${r.ticket_id}`));
      tr.appendChild(el("td", "mono", `Bay ${String(r.slot_no).padStart(2, "0")}`));

      const typeTd = el("td");
      typeTd.appendChild(el("span", `pill ${r.vehicle_type === "CAR" ? "pill-car" : "pill-bike"}`, r.vehicle_type));
      tr.appendChild(typeTd);

      tr.appendChild(el("td", "mono", r.reg_no));
      tr.appendChild(el("td", "", r.owner_name));
      tr.appendChild(el("td", "mono", r.hours));
      tr.appendChild(el("td", "mono", `Rs.${r.rate_per_hour}`));
      tr.appendChild(el("td", "mono text-gold", `Rs.${r.total_charge}`));
      tr.appendChild(el("td", "mono", formatTimestamp(r.exit_time)));
      return tr;
    });
    tbody.replaceChildren(...rows);
  }

  function buildReportText() {
    const carOcc = state.slots.slice(0, CAR_SLOTS).filter((s) => s.is_occupied).length;
    const bikeOcc = state.slots.slice(CAR_SLOTS).filter((s) => s.is_occupied).length;
    const totalOcc = carOcc + bikeOcc;
    const totalFree = TOTAL_SLOTS - totalOcc;
    const occNum = (totalOcc / TOTAL_SLOTS) * 100;
    const carNum = (carOcc / CAR_SLOTS) * 100;
    const bikeNum = (bikeOcc / BIKE_SLOTS) * 100;
    const carHist = state.history.filter((r) => r.vehicle_type === "CAR").length;
    const bikeHist = state.history.filter((r) => r.vehicle_type === "BIKE").length;
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);
    const generatedOn = formatTimestamp(Math.floor(Date.now() / 1000));

    return {
      generatedOn,
      carOcc,
      bikeOcc,
      totalOcc,
      occNum,
      carNum,
      bikeNum,
      text: [
        "PARKWISE OCCUPANCY REPORT",
        `Generated On          : ${generatedOn}`,
        "--------------------------------------------------",
        `Total Capacity        : ${TOTAL_SLOTS} slots`,
        `Currently Occupied    : ${totalOcc} slots (${occNum.toFixed(1)}%)`,
        `Currently Available   : ${totalFree} slots`,
        `CAR Zone              : ${carOcc} / ${CAR_SLOTS} occupied (${carNum.toFixed(1)}%)`,
        `BIKE Zone             : ${bikeOcc} / ${BIKE_SLOTS} occupied (${bikeNum.toFixed(1)}%)`,
        `Completed Checkouts   : ${state.history.length} (Cars: ${carHist} | Bikes: ${bikeHist})`,
        `Total Revenue Earned  : Rs. ${totalRev}`,
      ].join("\n") + "\n",
    };
  }

  function renderReport() {
    const rpt = buildReportText();
    document.getElementById("report-timestamp").textContent = `Snapshot generated at ${rpt.generatedOn}`;
    document.getElementById("report-text").textContent = rpt.text;
    document.getElementById("gauge-pct").textContent = `${rpt.occNum.toFixed(1)}%`;

    const progress = document.getElementById("gauge-progress");
    const offset = GAUGE_CIRCUMFERENCE * (1 - rpt.occNum / 100);
    requestAnimationFrame(() => {
      progress.style.strokeDashoffset = String(offset);
    });

    const barNodes = [
      ["Overall Lot Utilization", `${rpt.totalOcc} / ${TOTAL_SLOTS} (${rpt.occNum.toFixed(1)}%)`, rpt.occNum],
      ["Car Zone (Bays 01–14)", `${rpt.carOcc} / ${CAR_SLOTS} (${rpt.carNum.toFixed(1)}%)`, rpt.carNum],
      ["Bike Zone (Bays 15–20)", `${rpt.bikeOcc} / ${BIKE_SLOTS} (${rpt.bikeNum.toFixed(1)}%)`, rpt.bikeNum],
    ].map(([label, meta, pct]) => {
      const wrap = el("div");
      const head = el("div", "bar-head");
      head.append(el("span", "", label), el("span", "mono", meta));
      const track = el("div", "bar-track");
      const fill = el("div", "bar-fill");
      fill.style.width = "0%";
      track.appendChild(fill);
      requestAnimationFrame(() => {
        fill.style.width = `${pct.toFixed(1)}%`;
      });
      wrap.append(head, track);
      return wrap;
    });
    document.getElementById("report-bars").replaceChildren(...barNodes);
  }

  function renderAll() {
    renderKPIs();
    renderOverview();
    renderSlotGrid("car-grid", state.slots.slice(0, CAR_SLOTS));
    renderSlotGrid("bike-grid", state.slots.slice(CAR_SLOTS));
    renderOccupiedTable();
    renderCheckoutDropdown();
    renderHistory();
    renderReport();
    updateFarePreview();
  }

  function showApp(instant = false) {
    const loginScreen = document.getElementById("login-screen");
    const appShell = document.getElementById("app-shell");

    const revealApp = () => {
      loginScreen.classList.add("hidden");
      loginScreen.classList.remove("leaving");
      appShell.classList.remove("hidden");
      renderAll();
      requestAnimationFrame(() => {
        appShell.classList.add("ready");
        positionTabIndicator();
      });
    };

    if (instant || prefersReducedMotion) {
      revealApp();
      return;
    }

    loginScreen.classList.add("leaving");
    window.setTimeout(revealApp, 380);
  }

  function showLogin() {
    const appShell = document.getElementById("app-shell");
    appShell.classList.remove("ready");
    appShell.classList.add("hidden");
    document.getElementById("login-screen").classList.remove("hidden");
  }

  /* Live System Clock */
  function startClock() {
    const node = document.getElementById("live-clock-text");
    const update = () => {
      const now = new Date();
      node.textContent = now.toTimeString().slice(0, 8);
    };
    update();
    window.setInterval(update, 1000);
  }

  /* Subtle Ambient Particle Network Canvas */
  function initParticles() {
    if (prefersReducedMotion) return;
    const canvas = document.getElementById("particle-canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = 0;
    let height = 0;
    const count = 26;
    const points = [];

    const resize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", () => {
      resize();
      positionTabIndicator();
    });

    for (let i = 0; i < count; i++) {
      points.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.32,
        vy: (Math.random() - 0.5) * 0.32,
        r: Math.random() * 1.8 + 0.8,
      });
    }

    const frame = () => {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < count; i++) {
        const p = points[i];
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > width) p.vx *= -1;
        if (p.y < 0 || p.y > height) p.vy *= -1;

        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(147, 197, 253, 0.55)";
        ctx.fill();

        for (let j = i + 1; j < count; j++) {
          const q = points[j];
          const dx = p.x - q.x;
          const dy = p.y - q.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 145) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = `rgba(94, 234, 212, ${(1 - dist / 145) * 0.14})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  /* Event Bindings */
  document.getElementById("login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const card = document.querySelector(".login-card");
    const now = Date.now();

    if (now < lockedUntil) {
      const secs = Math.ceil((lockedUntil - now) / 1000);
      setError("login-error", `Account locked. Try again in ${secs} second(s).`);
      card.classList.remove("shake");
      void card.offsetWidth;
      card.classList.add("shake");
      return;
    }

    const user = document.getElementById("login-user").value.trim();
    const pass = document.getElementById("login-pass").value.trim();

    if (user === "admin" && pass === "park123") {
      failedAttempts = 0;
      lockedUntil = 0;
      setError("login-error", "");
      sessionStorage.setItem(SESSION_KEY, "1");
      document.getElementById("login-pass").value = "";
      showApp(false);
      showToast("Welcome back, Admin. Command center online.");
      return;
    }

    failedAttempts += 1;
    card.classList.remove("shake");
    void card.offsetWidth;
    card.classList.add("shake");

    if (failedAttempts >= MAX_LOGIN_ATTEMPTS) {
      lockedUntil = now + LOCKOUT_MS;
      failedAttempts = 0;
      setError("login-error", "Locked after 3 failed attempts. Please wait 30 seconds.");
    } else {
      setError(
        "login-error",
        `Invalid username or password. ${MAX_LOGIN_ATTEMPTS - failedAttempts} attempt(s) remaining.`
      );
    }
  });

  document.getElementById("logout-btn").addEventListener("click", () => {
    sessionStorage.removeItem(SESSION_KEY);
    showLogin();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll("[data-dashboard-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.dashboardTab));
  });

  document.querySelectorAll(".filter-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      historyFilter = chip.dataset.filter;
      document.querySelectorAll(".filter-chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderHistory();
    });
  });

  document.getElementById("park-form").addEventListener("submit", (e) => {
    e.preventDefault();
    setError("park-error", "");

    const vtype = document.getElementById("park-type").value;
    const regCheck = validateReg(document.getElementById("park-reg").value);
    if (regCheck.error) {
      setError("park-error", regCheck.error);
      return;
    }
    const ownerCheck = validateOwner(document.getElementById("park-owner").value);
    if (ownerCheck.error) {
      setError("park-error", ownerCheck.error);
      return;
    }

    const slotIdx = findAvailableIndex(vtype);
    if (slotIdx === -1) {
      setError("park-error", `No ${vtype} bays are currently available.`);
      return;
    }
    if (findActiveIndexByReg(regCheck.value) !== -1) {
      setError("park-error", `Vehicle ${regCheck.value} is already parked inside!`);
      return;
    }

    const slot = state.slots[slotIdx];
    slot.is_occupied = true;
    slot.ticket_id = state.next_ticket_id;
    slot.reg_no = regCheck.value;
    slot.owner_name = ownerCheck.value;
    slot.entry_time = Math.floor(Date.now() / 1000);
    state.next_ticket_id += 1;
    saveState();

    const preview = document.getElementById("park-ticket-view");
    preview.className = "";
    preview.replaceChildren(buildTicketBox(slot, false));
    document.getElementById("park-reg").value = "";
    document.getElementById("park-owner").value = "";
    renderAll();
    showToast(`${slot.reg_no} assigned to Bay ${String(slot.slot_no).padStart(2, "0")} (PW-${slot.ticket_id}).`);
  });

  document.getElementById("search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    setError("search-error", "");
    const raw = document.getElementById("search-input").value.trim().toUpperCase();
    const out = document.getElementById("search-result");

    if (!raw) {
      setError("search-error", "Please enter a registration number or ticket ID.");
      return;
    }

    let match = null;
    let isHistory = false;
    if (/^(PW-)?\d+$/.test(raw)) {
      const id = parseInt(raw.replace("PW-", ""), 10);
      match = state.slots.find((s) => s.is_occupied && s.ticket_id === id) || null;
      if (!match) {
        match = state.history.find((h) => h.ticket_id === id) || null;
        isHistory = Boolean(match);
      }
    } else {
      const idx = findActiveIndexByReg(raw);
      if (idx !== -1) match = state.slots[idx];
    }

    if (!match) {
      out.className = "empty-state";
      out.replaceChildren(el("div", "empty-icon", "⚠"), el("span", "", `No vehicle or ticket found matching "${raw}".`));
      return;
    }

    out.className = "";
    const wrap = el("div");
    wrap.appendChild(buildTicketBox(match, isHistory));
    if (!isHistory) {
      const btn = el("button", "btn btn-shimmer btn-sm", "Proceed to Checkout");
      btn.type = "button";
      btn.style.marginTop = "14px";
      btn.addEventListener("click", () => {
        document.getElementById("checkout-reg").value = match.reg_no;
        document.getElementById("checkout-select").value = match.reg_no;
        switchTab("checkout");
        updateFarePreview();
      });
      wrap.appendChild(btn);
    }
    out.replaceChildren(wrap);
  });

  document.getElementById("checkout-select").addEventListener("change", (e) => {
    if (e.target.value) document.getElementById("checkout-reg").value = e.target.value;
    updateFarePreview();
  });
  document.getElementById("checkout-reg").addEventListener("input", updateFarePreview);
  document.getElementById("checkout-hours").addEventListener("input", updateFarePreview);
  document.getElementById("checkout-mode").addEventListener("change", (e) => {
    document.getElementById("manual-hours-wrap").classList.toggle("hidden", e.target.value !== "manual");
    updateFarePreview();
  });

  document.getElementById("checkout-form").addEventListener("submit", (e) => {
    e.preventDefault();
    setError("checkout-error", "");

    const regCheck = validateReg(document.getElementById("checkout-reg").value);
    if (regCheck.error) {
      setError("checkout-error", regCheck.error);
      return;
    }
    const idx = findActiveIndexByReg(regCheck.value);
    if (idx === -1) {
      setError("checkout-error", `Vehicle '${regCheck.value}' is not currently parked.`);
      return;
    }

    const slot = state.slots[idx];
    const mode = document.getElementById("checkout-mode").value;
    const exitTime = Math.floor(Date.now() / 1000);
    let hours;

    if (mode === "auto") {
      const elapsed = exitTime - slot.entry_time;
      hours = elapsed <= 0 ? 1 : Math.min(MAX_MANUAL_HOURS, Math.ceil(elapsed / 3600));
    } else {
      const parsed = Number(document.getElementById("checkout-hours").value);
      if (!Number.isInteger(parsed) || parsed < 1 || parsed > MAX_MANUAL_HOURS) {
        setError("checkout-error", `Enter valid parked hours between 1 and ${MAX_MANUAL_HOURS}.`);
        return;
      }
      hours = parsed;
    }

    const rate = getRate(slot.vehicle_type);
    const receipt = {
      ticket_id: slot.ticket_id,
      slot_no: slot.slot_no,
      vehicle_type: slot.vehicle_type,
      reg_no: slot.reg_no,
      owner_name: slot.owner_name,
      entry_time: slot.entry_time,
      exit_time: exitTime,
      hours,
      rate_per_hour: rate,
      total_charge: hours * rate,
    };

    state.history.unshift(receipt);
    slot.is_occupied = false;
    slot.ticket_id = null;
    slot.reg_no = "";
    slot.owner_name = "";
    slot.entry_time = null;
    saveState();

    const receiptView = document.getElementById("receipt-view");
    receiptView.className = "";
    receiptView.replaceChildren(buildTicketBox(receipt, true));
    document.getElementById("checkout-reg").value = "";
    document.getElementById("checkout-select").value = "";
    renderAll();
    showToast(`Checked out ${receipt.reg_no}. Bay ${String(receipt.slot_no).padStart(2, "0")} freed · Rs. ${receipt.total_charge}.`);
  });

  document.getElementById("download-report-btn").addEventListener("click", () => {
    const { text } = buildReportText();
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "occupancy_report.txt";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showToast("Downloaded occupancy_report.txt.");
  });

  document.getElementById("reset-demo-btn").addEventListener("click", () => {
    document.getElementById("reset-confirm").classList.remove("hidden");
  });
  document.getElementById("confirm-reset-no").addEventListener("click", () => {
    document.getElementById("reset-confirm").classList.add("hidden");
  });
  document.getElementById("confirm-reset-yes").addEventListener("click", () => {
    state = { next_ticket_id: INITIAL_TICKET_ID, slots: createEmptySlots(), history: [] };
    saveState();
    document.getElementById("reset-confirm").classList.add("hidden");

    const pView = document.getElementById("park-ticket-view");
    pView.className = "empty-state";
    pView.replaceChildren(el("div", "empty-icon", "🎟"), el("span", "", "Park a vehicle to print its animated entry ticket."));

    const rView = document.getElementById("receipt-view");
    rView.className = "empty-state";
    rView.replaceChildren(el("div", "empty-icon", "🧾"), el("span", "", "Complete a checkout to print the itemized receipt."));

    renderAll();
    showToast("Demo reset cleanly. Next ticket ID is PW-1001.");
  });

  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("ticket-modal").addEventListener("click", (e) => {
    if (e.target.id === "ticket-modal") closeModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeModal();
  });
  document.getElementById("modal-checkout-btn").addEventListener("click", () => {
    if (modalRegNo) {
      document.getElementById("checkout-reg").value = modalRegNo;
      document.getElementById("checkout-select").value = modalRegNo;
    }
    closeModal();
    switchTab("checkout");
    updateFarePreview();
  });

  startClock();
  initParticles();

  if (sessionStorage.getItem(SESSION_KEY) === "1") {
    showApp(true);
  } else {
    showLogin();
  }
})();
