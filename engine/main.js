// Signal Desktop themes, main process. Serves the chosen theme's stylesheets
// in place of Signal's own, and makes the main window glass: transparent and
// frameless, with the theme's glass.css and window.css, so KWin can blur the
// desktop behind it, and its own title bar with a theme picker and the
// window buttons. Themes are built by gen.py into built/<id>/ next to this
// file; the picker's choice is kept in ~/.config/Signal/signal-themes.json.
// Glass is off when a file named no-glass sits next to this file. Errors go
// to ~/.config/Signal/logs/signal-themes.log.
const electron = require("electron");
const Module = require("module");
const fs = require("fs");
const os = require("os");
const path = require("path");

const BUILT = path.join(__dirname, "built");
const WINDOW_CSS = path.join(__dirname, "window.css");
const CHOICE = path.join(os.homedir(), ".config/Signal/signal-themes.json");
const LOG = path.join(os.homedir(), ".config/Signal/logs/signal-themes.log");
const GLASS = !fs.existsSync(path.join(__dirname, "no-glass"));

function log(msg) {
  try {
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${msg}\n`);
  } catch {}
}

function read(file) {
  try {
    return fs.readFileSync(file, "utf8");
  } catch (err) {
    log(`cannot read ${file}: ${err.message}`);
    return null;
  }
}

// --- themes -----------------------------------------------------------------

// The installed themes: id (their folder in built/) -> display name.
function themes() {
  const out = {};
  for (const id of fs.readdirSync(BUILT, { withFileTypes: true })) {
    if (!id.isDirectory() || id.name.startsWith(".")) continue;
    let name = id.name;
    try {
      name = JSON.parse(fs.readFileSync(path.join(BUILT, id.name, "theme.json"), "utf8")).name || name;
    } catch {}
    out[id.name] = name;
  }
  return out;
}

function chosenTheme() {
  const installed = themes();
  const candidates = [];
  try {
    candidates.push(JSON.parse(fs.readFileSync(CHOICE, "utf8")).theme);
  } catch {}
  try {
    candidates.push(fs.readFileSync(path.join(__dirname, "default"), "utf8").trim());
  } catch {}
  return candidates.find((id) => id in installed) ?? Object.keys(installed)[0] ?? null;
}

let theme = null;
try {
  theme = chosenTheme();
} catch (err) {
  log(`no themes: ${err.message}`);
}

// Signal's pages load these from its archive; the file handler below serves
// the theme's recoloured copies instead. A query string is ignored, so a
// page can load them again after a switch.
const STYLESHEET = /\/app\.asar\/stylesheets\/(manifest|tailwind|quill)\.css(?:[?#].*)?$/;

function themedFile(url) {
  const m = theme && STYLESHEET.exec(url);
  if (!m) return null;
  const file = path.join(BUILT, theme, m[1] + ".css");
  return fs.existsSync(file) ? file : null;
}

// Signal guards file:// with its own interceptFileProtocol handler; wrap
// that handler on every session, so the stylesheets come from the theme and
// everything else still goes through Signal's checks.
electron.app.once("ready", () => {
  const proto = Object.getPrototypeOf(electron.session.defaultSession.protocol);
  const intercept = proto.interceptFileProtocol;
  proto.interceptFileProtocol = function (scheme, handler, ...rest) {
    if (scheme !== "file") return intercept.call(this, scheme, handler, ...rest);
    return intercept.call(this, scheme, (request, callback) => {
      const file = themedFile(request.url);
      if (file) callback({ path: file });
      else handler(request, callback);
    }, ...rest);
  };
});

// --- the glass window ---------------------------------------------------------

// The main window is the one whose preload is the app's wrapper (or, in
// Signal's test builds, its tsx preload).
const isMainWindow = (options) => {
  const preload = options.webPreferences?.preload || "";
  return preload.endsWith(path.join("preload", "wrapper.js")) || preload.endsWith("tsx.preload.js");
};

// The frameless window draws its own theme/menu/minimise/maximise/close
// buttons in the space Signal keeps above its headers for macOS's title bar
// (--title-bar-drag-area-height, set by window.css). A click logs a fixed
// message, which the main process turns into the action on the window.
const WC_MESSAGE = "__signal_themes_window_control__:";
const ICONS = {
  theme: "<circle cx='8' cy='8' r='5.5'/><path d='M8 2.5a5.5 5.5 0 0 1 0 11z' fill='currentColor'/>",
  menu: "<path d='M3 4.5h10M3 8h10M3 11.5h10'/>",
  minimize: "<path d='M3 8h10'/>",
  maximize: "<rect x='3.5' y='3.5' width='9' height='9' rx='1.5'/>",
  close: "<path d='M4 4l8 8M12 4l-8 8'/>",
};
const WC_JS = `(() => {
  const add = () => {
    if (document.getElementById("st-wc") || !document.body) return;
    const drag = document.createElement("div");
    drag.id = "st-drag";
    document.body.appendChild(drag);
    const bar = document.createElement("div");
    bar.id = "st-wc";
    for (const [action, icon] of ${JSON.stringify(Object.entries(ICONS))}) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "st-wc-" + action;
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

const glassWindows = new Set();

// The theme's glass.css and window.css, inserted into a glass window;
// replaced when the theme changes.
async function insertGlass(win) {
  const css = [theme && read(path.join(BUILT, theme, "glass.css")), read(WINDOW_CSS)].filter(Boolean).join("\n");
  const old = win.__signalThemesCss;
  try {
    win.__signalThemesCss = await win.webContents.insertCSS(css);
    if (old) await win.webContents.removeInsertedCSS(old);
  } catch (err) {
    log(`insertCSS failed: ${err.message}`);
  }
}

function pickTheme(win, x, y) {
  const installed = themes();
  const menu = electron.Menu.buildFromTemplate(Object.entries(installed).map(([id, name]) => ({
    label: name,
    type: "radio",
    checked: id === theme,
    click: () => useTheme(id),
  })));
  menu.popup({ window: win, x, y });
}

// Switch every window to a theme in place: its pages load the stylesheets
// again, now served from the new theme, and glass windows get its glass.
function useTheme(id) {
  if (id === theme) return;
  theme = id;
  try {
    fs.mkdirSync(path.dirname(CHOICE), { recursive: true });
    fs.writeFileSync(CHOICE, JSON.stringify({ theme: id }) + "\n");
  } catch (err) {
    log(`cannot save the theme choice: ${err.message}`);
  }
  const reload = `(() => {
    const stamp = Date.now();
    for (const link of document.querySelectorAll('link[rel=stylesheet]')) {
      const m = /^(.*stylesheets\\/(?:manifest|tailwind|quill)\\.css)(?:[?#].*)?$/.exec(link.href);
      if (m) link.href = m[1] + "?theme=" + stamp;
    }
  })()`;
  // Every page, not BrowserWindow.getAllWindows(): that list is empty for
  // windows made from the glass subclass.
  for (const contents of electron.webContents.getAllWebContents()) {
    if (contents.isDestroyed() || !contents.getURL().startsWith("file:")) continue;
    contents.executeJavaScript(reload).catch((err) => log(`theme switch failed: ${err.message}`));
  }
  for (const win of glassWindows) if (!win.isDestroyed()) insertGlass(win);
}

function addWindowControls(win) {
  const contents = win.webContents;
  contents.executeJavaScript(WC_JS).catch((err) => log(`window controls failed: ${err && err.message}`));
  const setMaximized = () => contents
    .executeJavaScript(`document.documentElement.classList.toggle("st-maximized", ${win.isMaximized() || win.isFullScreen()})`)
    .catch(() => {});
  setMaximized();
  if (win.__signalThemesControls) return;
  win.__signalThemesControls = true;
  for (const event of ["maximize", "unmaximize", "enter-full-screen", "leave-full-screen"]) win.on(event, setMaximized);
  contents.on("console-message", (event, ...rest) => {
    const message = event.message ?? rest[1];
    if (typeof message !== "string" || !message.startsWith(WC_MESSAGE)) return;
    const [action, at] = message.slice(WC_MESSAGE.length).split(":");
    const [x, y] = at.split(",").map(Number);
    if (action === "theme") pickTheme(win, x, y + 4);
    else if (action === "menu") electron.Menu.getApplicationMenu()?.popup({ window: win, x, y: y + 4 });
    else if (action === "minimize") win.minimize();
    else if (action === "maximize") win.isMaximized() ? win.unmaximize() : win.maximize();
    else if (action === "close") win.close();
  });
}

class GlassBrowserWindow extends electron.BrowserWindow {
  constructor(options = {}) {
    const glass = GLASS && isMainWindow(options);
    if (glass) options = { ...options, transparent: true, frame: false, backgroundColor: "#00000000" };
    super(options);
    if (!glass) return;
    glassWindows.add(this);
    this.once("closed", () => glassWindows.delete(this));
    // Signal sets the background again when its light/dark setting changes.
    const setBackgroundColor = this.setBackgroundColor.bind(this);
    this.setBackgroundColor = () => setBackgroundColor("#00000000");
    this.webContents.on("dom-ready", () => {
      this.__signalThemesCss = null;
      insertGlass(this);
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
