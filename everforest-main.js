// Makes Signal's main window transparent and frameless and adds
// everforest-glass.css to it, so KWin can blur the desktop behind it, with
// the window's own title bar buttons in place of the system frame. The
// colours themselves are already in the patched stylesheets. Glass is off
// when everforest-glass.css is missing. Errors go to
// ~/.config/Signal/logs/everforest.log.
const electron = require("electron");
const Module = require("module");
const fs = require("fs");
const os = require("os");
const path = require("path");

const GLASS_CSS = path.join(__dirname, "everforest-glass.css");
const LOG = path.join(os.homedir(), ".config/Signal/logs/everforest.log");

function log(msg) {
  try {
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${msg}\n`);
  } catch {}
}

// The main window is the one whose preload is the app's wrapper (or, in
// Signal's test builds, its tsx preload).
const isMainWindow = (options) => {
  const preload = options.webPreferences?.preload || "";
  return preload.endsWith(path.join("preload", "wrapper.js")) || preload.endsWith("tsx.preload.js");
};

// The frameless window draws its own menu/minimise/maximise/close buttons in
// the space Signal keeps above its headers for macOS's title bar
// (--title-bar-drag-area-height, set by the glass sheet). A click logs a
// fixed message, which the main process turns into the action on the window.
const WC_MESSAGE = "__everforest_window_control__:";
const ICONS = {
  menu: "<path d='M3 4.5h10M3 8h10M3 11.5h10'/>",
  minimize: "<path d='M3 8h10'/>",
  maximize: "<rect x='3.5' y='3.5' width='9' height='9' rx='1.5'/>",
  close: "<path d='M4 4l8 8M12 4l-8 8'/>",
};
const WC_JS = `(() => {
  const add = () => {
    if (document.getElementById("ef-wc") || !document.body) return;
    const drag = document.createElement("div");
    drag.id = "ef-drag";
    document.body.appendChild(drag);
    const bar = document.createElement("div");
    bar.id = "ef-wc";
    for (const [action, icon] of ${JSON.stringify(Object.entries(ICONS))}) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ef-wc-" + action;
      b.setAttribute("aria-label", action);
      b.innerHTML = "<svg viewBox='0 0 16 16' width='14' height='14' fill='none' stroke='currentColor' stroke-width='1.4' stroke-linecap='round'>" + icon + "</svg>";
      b.addEventListener("click", () => {
        const r = b.getBoundingClientRect();
        console.log(${JSON.stringify(WC_MESSAGE)} + action + ":" + Math.round(r.left) + "," + Math.round(r.bottom));
      });
      bar.appendChild(b);
    }
    document.body.appendChild(bar);
  };
  add();
  new MutationObserver(add).observe(document.body || document.documentElement, { childList: true });
})()`;

function addWindowControls(win) {
  const contents = win.webContents;
  contents.executeJavaScript(WC_JS).catch((err) => log(`window controls failed: ${err && err.message}`));
  const setMaximized = () => contents
    .executeJavaScript(`document.documentElement.classList.toggle("ef-maximized", ${win.isMaximized() || win.isFullScreen()})`)
    .catch(() => {});
  setMaximized();
  if (win.__everforestControls) return;
  win.__everforestControls = true;
  for (const event of ["maximize", "unmaximize", "enter-full-screen", "leave-full-screen"]) win.on(event, setMaximized);
  contents.on("console-message", (event, ...rest) => {
    const message = event.message ?? rest[1];
    if (typeof message !== "string" || !message.startsWith(WC_MESSAGE)) return;
    const [action, at] = message.slice(WC_MESSAGE.length).split(":");
    if (action === "menu") {
      const [x, y] = at.split(",").map(Number);
      electron.Menu.getApplicationMenu()?.popup({ window: win, x, y: y + 4 });
    } else if (action === "minimize") win.minimize();
    else if (action === "maximize") win.isMaximized() ? win.unmaximize() : win.maximize();
    else if (action === "close") win.close();
  });
}

class GlassBrowserWindow extends electron.BrowserWindow {
  constructor(options = {}) {
    const glass = isMainWindow(options) && fs.existsSync(GLASS_CSS);
    if (glass) options = { ...options, transparent: true, frame: false, backgroundColor: "#00000000" };
    super(options);
    if (!glass) return;
    // Signal sets the background again when the theme changes.
    const setBackgroundColor = this.setBackgroundColor.bind(this);
    this.setBackgroundColor = () => setBackgroundColor("#00000000");
    this.webContents.on("dom-ready", () => {
      let css;
      try {
        css = fs.readFileSync(GLASS_CSS, "utf8");
      } catch (err) {
        log(`cannot read ${GLASS_CSS}: ${err.message}`);
        return;
      }
      this.webContents.insertCSS(css).catch((err) => log(`insertCSS failed: ${err.message}`));
      addWindowControls(this);
    });
  }
}

// The app's code gets electron through require, so it is handed a view of
// the module with BrowserWindow swapped for the glass one. It wraps an empty
// object, so no property of the real module constrains it.
const pick = (prop) => (prop === "BrowserWindow" ? GlassBrowserWindow : electron[prop]);
const electronView = new Proxy({}, {
  get: (_t, prop) => pick(prop),
  has: (_t, prop) => prop in electron,
  ownKeys: () => Reflect.ownKeys(electron),
  getOwnPropertyDescriptor: (_t, prop) =>
    prop in electron ? { configurable: true, enumerable: true, get: () => pick(prop) } : undefined,
});
const load = Module._load;
Module._load = function (request, ...rest) {
  return request === "electron" ? electronView : load.call(this, request, ...rest);
};
