// Everforest for Signal Desktop: run the theme's main-process code, then
// start the app. The theme code lives outside the archive (root-owned), so
// changing it needs no new patch; any error in it never stops the app.
// EVERFOREST_DIR overrides where it is found, for testing a patched copy.
const dir = process.env.EVERFOREST_DIR || "/usr/local/share/signal-everforest";
try {
  require(require("path").join(dir, "everforest-main.js"));
} catch (err) {
  try {
    require("fs").appendFileSync(
      require("path").join(require("os").homedir(), ".config/Signal/logs/everforest.log"),
      `${new Date().toISOString()} loader failed: ${err && err.stack}\n`);
  } catch {}
}

require(__REAL_MAIN__);
