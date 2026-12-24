/**
 * Py2EXE Online frontend configuration.
 *
 * apiBase:
 *   - ""            : use the same origin. Works when the page is served by the
 *                     FastAPI backend itself (python backend/run.py).
 *   - "https://..." : URL of a separately deployed Windows build node.
 *
 * GitHub Pages only serves static files. If this page is hosted there, open
 * "转换服务设置" in the top-right corner and enter the HTTPS URL of your
 * Windows build node, or set it here before deploying.
 */
window.PY2EXE_CONFIG = {
  // Temporary public build node exposed through a Cloudflare quick tunnel.
  // Replace with your permanent HTTPS backend URL when deploying a Windows server.
  apiBase: "https://config-advertiser-culture-cas.trycloudflare.com",
};
