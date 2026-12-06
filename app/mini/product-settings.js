/* Settings categories move existing controls, not their state or command handlers. */
(function () {
  "use strict";
  const drawer = document.getElementById("settings"), box = drawer && drawer.querySelector(".dbox");
  if (!box) return;
  const note = box.querySelector(".hrall"), foot = box.querySelector(".dfoot");
  const groups = [
    ["sound", "Sound", "For every preset, including bypass. You hear changes now; Save to pedal keeps them."],
    ["controls", "Controls", "Footswitches, lights and MIDI messages. Save to pedal keeps changes to the pedal."],
    ["connections", "Connections", "Choose how the pedal connects. A change here restarts the pedal, or reconnects its USB port for a moment."],
    ["presets", "Presets", "Keep a backup of the pedal, restore one, or recover an earlier version of a preset."],
    ["app", "App & help", "Options for this app, connected services and help. These options do not change your presets."],
    ["maintenance", "Maintenance", "Firmware, audio-engine controls and diagnostics. Reports are shared only when you choose to send them."],
  ];
  let selected = "sound", serial = 0;
  const buttons = new Map(), sections = new Map();
  const nav = document.createElement("div"), empty = document.createElement("p");
  nav.className = "hrsettings-nav";
  nav.setAttribute("role", "group");
  nav.setAttribute("aria-label", "Settings categories");
  empty.className = "hrsettings-empty";
  empty.textContent = "Connect a compatible pedal to see these settings.";
  empty.hidden = true;
  box.querySelector(".dhead").after(nav);
  foot.before(empty);

  function split(id, title, group) {
    const control = document.getElementById(id), original = control && control.closest("section");
    if (!original) return;
    const section = document.createElement("section"), heading = document.createElement("h3");
    heading.textContent = title;
    section.dataset.hrSettingsGroup = group;
    section.append(heading, id === "kbdShort" ? control.closest("label") : control);
    original.before(section);
  }
  split("fsBtn", "Footswitches & lights", "controls");
  split("kbdShort", "Keyboard", "app");
  const transitions = document.getElementById("spill")?.closest("section")?.querySelector("h3");
  if (transitions) transitions.textContent = "Preset transitions";
  const maintenance = document.getElementById("audioBtn")?.closest("section")?.querySelector("h3");
  if (maintenance) maintenance.textContent = "Audio & diagnostics";

  function groupOf(section) {
    const has = ids => ids.some(id => section.id === id || !!section.querySelector("#" + id));
    if (section.dataset.hrSettingsGroup) return section.dataset.hrSettingsGroup;
    if (has(["geq", "hpf", "limSec", "spill"])) return "sound";
    if (has(["hrMidi", "fsBtn"])) return "controls";
    if (has(["hrUac", "hrBtStart"])) return "connections";
    if (has(["hrBook", "hrCopies"])) return "presets";
    if (has(["kbdShort", "tourBtn", "t3kSection"])) return "app";
    return "maintenance";
  }
  function show() {
    let available = false;
    for (const [section, group] of sections) {
      section.classList.toggle("hrsettings-off", group !== selected);
      if (group === selected && !section.hidden && section.style.display !== "none") available = true;
    }
    empty.hidden = available;
    for (const [group, button] of buttons) {
      button.setAttribute("aria-pressed", String(group === selected));
      button.setAttribute("aria-controls", [...sections].filter(([, value]) => value === group).map(([section]) => section.id).join(" "));
    }
    if (note) note.textContent = groups.find(([group]) => group === selected)[2];
  }
  function choose(group) {
    selected = group;
    show();
    box.scrollTop = 0;
  }
  for (const [group, label] of groups) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "hrsettings-choice";
    button.dataset.hrSettings = group;
    button.textContent = label;
    button.onclick = () => choose(group);
    buttons.set(group, button);
    nav.append(button);
  }
  nav.addEventListener("keydown", event => {
    const list = [...buttons.values()], index = list.indexOf(event.target);
    if (index < 0 || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    const next = event.key === "Home" ? 0 : event.key === "End" ? list.length - 1 :
      (index + (event.key === "ArrowRight" ? 1 : -1) + list.length) % list.length;
    list[next].focus();
    choose(list[next].dataset.hrSettings);
  });

  const visibility = new MutationObserver(show);
  function discover() {
    for (const section of box.querySelectorAll(":scope > section")) {
      if (sections.has(section)) continue;
      if (!section.id) section.id = "hrSettingsSection" + ++serial;
      sections.set(section, groupOf(section));
      visibility.observe(section, { attributes: true, attributeFilter: ["hidden", "style"] });
    }
    show();
  }
  // The desktop app adds Firmware after its asynchronous capability check.
  new MutationObserver(discover).observe(box, { childList: true });
  discover();
})();
