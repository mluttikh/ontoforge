// Runs the checks engine (checks.js) away from the page, so the editor stays responsive while a big
// project is checked. Receives {settings, files, external}; answers with checkProject's result.
import { checkProject } from "./checks.js";

self.onmessage = (e) => {
  try {
    self.postMessage({ id: e.data.id, result: checkProject(e.data.payload) });
  } catch (err) {
    self.postMessage({ id: e.data.id, error: String(err && err.message ? err.message : err) });
  }
};
