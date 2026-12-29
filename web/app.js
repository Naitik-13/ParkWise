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

  const REG_PATTERN = /^[A-Z0-9-]{4,19}$/;

  let state = loadState();
  let failedAttempts = 0;
  let lockedUntil = 0;
  let modalRegNo = null;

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

    // Seed two realistic vehicles on first visit so the dashboard looks alive.
    slots[0] = {
      slot_no: 1,
      vehicle_type: "CAR",
      is_occupied: true,
      ticket_id: 1001,
      reg_no: "MH12AB1234",
      owner_name: "Rahul Sharma",
      entry_time: nowSec - 7200,
    };
    slots[14] = {
      slot_no: 15,
      vehicle_type: "BIKE",
      is_occupied: true,
      ticket_id: 1002,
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
    ];

    return {
      next_ticket_id: 1003,
      slots,
      history,
    };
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

  function buildTicketBox(record, isReceipt) {
    const box = el("div", "ticket-box");
    box.appendChild(
      el("div", "ticket-title", isReceipt ? "PARKWISE CHECKOUT RECEIPT" : "PARKWISE PARKING TICKET")
    );

    const rows = [
      ["Ticket ID", `PW-${record.ticket_id}`],
      [isReceipt ? "Slot Freed" : "Slot Number", record.slot_no],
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
      box.appendChild(el("div", "ticket-foot", "Thank you! Drive safely."));
    } else {
      box.appendChild(el("div", "ticket-foot", "Please keep this ticket for checkout."));
    }

    return box;
  }

  function showBanner(message, type) {
    const banner = document.getElementById("banner");
    banner.textContent = message;
    banner.className = `alert ${type === "error" ? "alert-error" : "alert-success"}`;
    window.clearTimeout(showBanner._timer);
    showBanner._timer = window.setTimeout(() => {
      banner.classList.add("hidden");
    }, 4500);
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

  function switchTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${tabName}`);
    });
    if (tabName === "checkout") updateFarePreview();
    if (tabName === "report") renderReport();
  }

  function openTicketModal(slot) {
    modalRegNo = slot.reg_no;
    const body = document.getElementById("modal-body");
    body.replaceChildren(buildTicketBox(slot, false));
    document.getElementById("ticket-modal").classList.remove("hidden");
  }

  function closeModal() {
    document.getElementById("ticket-modal").classList.add("hidden");
    modalRegNo = null;
  }

  function renderKPIs() {
    const carOcc = state.slots.slice(0, CAR_SLOTS).filter((s) => s.is_occupied).length;
    const bikeOcc = state.slots.slice(CAR_SLOTS).filter((s) => s.is_occupied).length;
    const totalOcc = carOcc + bikeOcc;
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);

    document.getElementById("kpi-total").textContent = TOTAL_SLOTS;
    document.getElementById("kpi-occupied").textContent = totalOcc;
    document.getElementById("kpi-occ-pct").textContent = `${((totalOcc / TOTAL_SLOTS) * 100).toFixed(1)}% full`;
    document.getElementById("kpi-available").textContent = TOTAL_SLOTS - totalOcc;
    document.getElementById("kpi-avail-meta").textContent = `Cars: ${CAR_SLOTS - carOcc} · Bikes: ${BIKE_SLOTS - bikeOcc}`;
    document.getElementById("kpi-revenue").textContent = `Rs. ${totalRev}`;
    document.getElementById("kpi-checkouts").textContent = `${state.history.length} completed checkout${state.history.length === 1 ? "" : "s"}`;
  }

  function renderSlotGrid(containerId, slots) {
    const grid = document.getElementById(containerId);
    const nodes = slots.map((slot) => {
      const btn = el("button", `slot-tile ${slot.is_occupied ? "busy" : "free"}`);
      btn.type = "button";
      btn.appendChild(el("div", "slot-num", `Slot ${String(slot.slot_no).padStart(2, "0")}`));
      btn.appendChild(el("div", "slot-state", slot.is_occupied ? "BUSY" : "FREE"));
      btn.appendChild(
        el("div", "slot-reg", slot.is_occupied ? slot.reg_no : `Rs.${getRate(slot.vehicle_type)}/hr`)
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

    if (occupied.length === 0) {
      const tr = el("tr");
      const td = el("td", "muted", "No vehicles are currently parked.");
      td.colSpan = 7;
      tr.appendChild(td);
      tbody.replaceChildren(tr);
      return;
    }

    const rows = occupied.map((s) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", s.slot_no));
      tr.appendChild(el("td", "mono", `PW-${s.ticket_id}`));

      const typeTd = el("td");
      typeTd.appendChild(el("span", `pill ${s.vehicle_type === "CAR" ? "pill-car" : "pill-bike"}`, s.vehicle_type));
      tr.appendChild(typeTd);

      tr.appendChild(el("td", "mono", s.reg_no));
      tr.appendChild(el("td", "", s.owner_name));
      tr.appendChild(el("td", "mono", formatTimestamp(s.entry_time)));

      const actTd = el("td");
      const group = el("div", "btn-group");
      const ticketBtn = el("button", "btn btn-ghost btn-sm", "Ticket");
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
    const opts = [el("option", "", "-- Choose a parked vehicle --")];
    opts[0].value = "";
    state.slots
      .filter((s) => s.is_occupied)
      .forEach((s) => {
        const opt = el("option", "", `${s.reg_no} — Slot ${s.slot_no} (${s.vehicle_type})`);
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
    const regRaw = document.getElementById("checkout-reg").value;
    const idx = findActiveIndexByReg(regRaw);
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
    preview.textContent = `Estimated Bill for ${slot.reg_no} (${slot.vehicle_type}, Slot ${slot.slot_no}): ${hours} hr × Rs. ${rate} = Rs. ${hours * rate}`;
    preview.classList.remove("hidden");
  }

  function renderHistory() {
    const tbody = document.getElementById("history-tbody");
    const totals = document.getElementById("history-totals");
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);
    const carCount = state.history.filter((r) => r.vehicle_type === "CAR").length;
    const bikeCount = state.history.filter((r) => r.vehicle_type === "BIKE").length;

    totals.replaceChildren(
      el("span", "stat-pill", `Checkouts: ${state.history.length}`),
      el("span", "stat-pill", `Cars: ${carCount} | Bikes: ${bikeCount}`),
      el("span", "stat-pill", `Revenue: Rs. ${totalRev}`)
    );

    if (state.history.length === 0) {
      const tr = el("tr");
      const td = el("td", "muted", "No completed checkouts recorded yet.");
      td.colSpan = 9;
      tr.appendChild(td);
      tbody.replaceChildren(tr);
      return;
    }

    const rows = state.history.map((r) => {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", `PW-${r.ticket_id}`));
      tr.appendChild(el("td", "mono", r.slot_no));

      const typeTd = el("td");
      typeTd.appendChild(el("span", `pill ${r.vehicle_type === "CAR" ? "pill-car" : "pill-bike"}`, r.vehicle_type));
      tr.appendChild(typeTd);

      tr.appendChild(el("td", "mono", r.reg_no));
      tr.appendChild(el("td", "", r.owner_name));
      tr.appendChild(el("td", "mono", r.hours));
      tr.appendChild(el("td", "mono", `Rs.${r.rate_per_hour}`));
      tr.appendChild(el("td", "mono", `Rs.${r.total_charge}`));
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
    const occPct = ((totalOcc / TOTAL_SLOTS) * 100).toFixed(1);
    const carPct = ((carOcc / CAR_SLOTS) * 100).toFixed(1);
    const bikePct = ((bikeOcc / BIKE_SLOTS) * 100).toFixed(1);
    const carHist = state.history.filter((r) => r.vehicle_type === "CAR").length;
    const bikeHist = state.history.filter((r) => r.vehicle_type === "BIKE").length;
    const totalRev = state.history.reduce((sum, r) => sum + r.total_charge, 0);
    const generatedOn = formatTimestamp(Math.floor(Date.now() / 1000));

    return {
      generatedOn,
      carOcc,
      bikeOcc,
      totalOcc,
      occPct,
      carPct,
      bikePct,
      text: [
        "PARKWISE OCCUPANCY REPORT",
        `Generated On          : ${generatedOn}`,
        "--------------------------------------------------",
        `Total Capacity        : ${TOTAL_SLOTS} slots`,
        `Currently Occupied    : ${totalOcc} slots (${occPct}%)`,
        `Currently Available   : ${totalFree} slots`,
        `CAR Zone              : ${carOcc} / ${CAR_SLOTS} occupied (${carPct}%)`,
        `BIKE Zone             : ${bikeOcc} / ${BIKE_SLOTS} occupied (${bikePct}%)`,
        `Completed Checkouts   : ${state.history.length} (Cars: ${carHist} | Bikes: ${bikeHist})`,
        `Total Revenue Earned  : Rs. ${totalRev}`,
      ].join("\n") + "\n",
    };
  }

  function renderReport() {
    const rpt = buildReportText();
    document.getElementById("report-timestamp").textContent = `Generated on ${rpt.generatedOn}`;
    document.getElementById("report-text").textContent = rpt.text;

    const bars = [
      ["Overall Lot Utilization", `${rpt.totalOcc} / ${TOTAL_SLOTS} (${rpt.occPct}%)`, rpt.occPct],
      ["Car Zone (Slots 1–14)", `${rpt.carOcc} / ${CAR_SLOTS} (${rpt.carPct}%)`, rpt.carPct],
      ["Bike Zone (Slots 15–20)", `${rpt.bikeOcc} / ${BIKE_SLOTS} (${rpt.bikePct}%)`, rpt.bikePct],
    ].map(([label, meta, pct]) => {
      const wrap = el("div");
      const head = el("div", "bar-head");
      head.append(el("span", "", label), el("span", "mono", meta));
      const track = el("div", "bar-track");
      const fill = el("div", "bar-fill");
      fill.style.width = `${pct}%`;
      track.appendChild(fill);
      wrap.append(head, track);
      return wrap;
    });
    document.getElementById("report-bars").replaceChildren(...bars);
  }

  function renderAll() {
    renderKPIs();
    renderSlotGrid("car-grid", state.slots.slice(0, CAR_SLOTS));
    renderSlotGrid("bike-grid", state.slots.slice(CAR_SLOTS));
    renderOccupiedTable();
    renderCheckoutDropdown();
    renderHistory();
    renderReport();
    updateFarePreview();
  }

  function showApp() {
    document.getElementById("login-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    renderAll();
  }

  function showLogin() {
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("login-screen").classList.remove("hidden");
  }

  // Event Bindings
  document.getElementById("login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const now = Date.now();
    if (now < lockedUntil) {
      const secs = Math.ceil((lockedUntil - now) / 1000);
      setError("login-error", `Too many failed attempts. Please wait ${secs} second(s).`);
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
      showApp();
      return;
    }

    failedAttempts += 1;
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
      setError("park-error", `No ${vtype} slots are currently available.`);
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

    document.getElementById("park-ticket-view").replaceChildren(buildTicketBox(slot, false));
    document.getElementById("park-reg").value = "";
    document.getElementById("park-owner").value = "";
    renderAll();
    showBanner(`Vehicle ${slot.reg_no} parked in Slot ${slot.slot_no} (PW-${slot.ticket_id}).`, "success");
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
      out.textContent = `No vehicle or ticket found matching "${raw}".`;
      return;
    }

    out.className = "";
    const box = buildTicketBox(match, isHistory);
    const wrap = el("div");
    wrap.appendChild(box);
    if (!isHistory) {
      const btn = el("button", "btn btn-primary btn-sm", "Proceed to Checkout");
      btn.type = "button";
      btn.style.marginTop = "12px";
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
    if (e.target.value) {
      document.getElementById("checkout-reg").value = e.target.value;
    }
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

    document.getElementById("receipt-view").replaceChildren(buildTicketBox(receipt, true));
    document.getElementById("checkout-reg").value = "";
    document.getElementById("checkout-select").value = "";
    renderAll();
    showBanner(`Checked out ${receipt.reg_no}. Slot ${receipt.slot_no} freed. Total: Rs. ${receipt.total_charge}.`, "success");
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
    showBanner("Downloaded occupancy_report.txt.", "success");
  });

  document.getElementById("reset-demo-btn").addEventListener("click", () => {
    document.getElementById("reset-confirm").classList.remove("hidden");
  });
  document.getElementById("confirm-reset-no").addEventListener("click", () => {
    document.getElementById("reset-confirm").classList.add("hidden");
  });
  document.getElementById("confirm-reset-yes").addEventListener("click", () => {
    state = {
      next_ticket_id: INITIAL_TICKET_ID,
      slots: createEmptySlots(),
      history: [],
    };
    saveState();
    document.getElementById("reset-confirm").classList.add("hidden");
    document.getElementById("park-ticket-view").textContent = "Park a vehicle to generate its ticket here.";
    document.getElementById("receipt-view").textContent = "Complete a checkout to view the itemized receipt.";
    renderAll();
    showBanner("Demo data cleared. Next ticket ID reset to PW-1001.", "success");
  });

  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("ticket-modal").addEventListener("click", (e) => {
    if (e.target.id === "ticket-modal") closeModal();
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

  // Auto-open if already logged in during this browser session
  if (sessionStorage.getItem(SESSION_KEY) === "1") {
    showApp();
  } else {
    showLogin();
  }
})();
