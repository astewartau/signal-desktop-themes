// Signal Desktop themes: run the engine's main-process code, then start the
// app. The engine lives outside the archive (root-owned), so changing it or
// its themes needs no new patch; any error in it never stops the app.
// SIGNAL_THEMES_DIR overrides where it is found, for testing a patched copy.
const dir = process.env.SIGNAL_THEMES_DIR || "/usr/local/share/signal-themes";
try {
  require(require("path").join(dir, "main.js"));
} catch (err) {
  try {
    require("fs").appendFileSync(
      require("path").join(require("os").homedir(), ".config/Signal/logs/signal-themes.log"),
      `${new Date().toISOString()} loader failed: ${err && err.stack}\n`);
  } catch {}
}

require(__REAL_MAIN__);
