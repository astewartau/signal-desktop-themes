// Makes Signal's main window transparent and adds everforest-glass.css to
// it, so KWin can blur the desktop behind it. The colours themselves are
// already in the patched stylesheets. Glass is off when everforest-glass.css
// is missing. Errors go to ~/.config/Signal/logs/everforest.log.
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

class GlassBrowserWindow extends electron.BrowserWindow {
  constructor(options = {}) {
    const glass = isMainWindow(options) && fs.existsSync(GLASS_CSS);
    if (glass) options = { ...options, transparent: true, backgroundColor: "#00000000" };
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
