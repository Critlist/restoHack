/* wasm/pre-restohack.js - restoHack-specific pre-js additions.
 *
 * Linked after the unix-tui-to-wasm pre.js (both are concatenated into the
 * module by --pre-js, in link order; see CMakeLists.txt). The browser has
 * no login identity (Emscripten defaults USER/LOGNAME to "web_user"):
 * unset both so the game's name lookup comes up empty and it asks the
 * player for a name instead of saving games as "web_user".
 *
 * Emscripten's IDBFS names each IndexedDB database after its mount point,
 * so every app mounting at /save on the same origin shares one database.
 * Prefix the name to keep restoHack's saves separate from protoHack's.
 *
 * NOTE: --pre-js content shares the module scope, so `Module`, `ENV` and
 * `IDBFS` are already in scope here. Do not redeclare them.
 */
Module["preRun"] = Module["preRun"] || [];
// Run before the template's preRun, which mounts IDBFS and starts syncing.
Module["preRun"].unshift(function () {
  if (typeof IDBFS === "undefined") return;
  var getDB = IDBFS.getDB;
  IDBFS.getDB = function (name, callback) {
    return getDB.call(this, "/restoHack" + name, callback);
  };
});
Module["preRun"].push(function () {
  if (typeof ENV !== "undefined") {
    ENV.USER = undefined;
    ENV.LOGNAME = undefined;
  }
});
