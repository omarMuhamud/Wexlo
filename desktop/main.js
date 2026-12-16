// Wexlo Business desktop app: a window onto the hosted Wexlo Business (same sign-in,
// same data as the phone apps). The address comes from config.json, written at build
// time from WEXLO_URL (see docs/apps.md). Links to other sites open in the browser.
const { app, BrowserWindow, shell, Menu } = require("electron");
const path = require("path");
const fs = require("fs");

function appUrl() {
  if (process.env.WEXLO_URL) return process.env.WEXLO_URL;
  try {
    return JSON.parse(fs.readFileSync(path.join(__dirname, "config.json"), "utf8")).url;
  } catch {
    return "http://localhost:5174";
  }
}

const URL_ = new URL(appUrl());
let win = null;

function createWindow() {
  win = new BrowserWindow({
    width: 1280, height: 860, minWidth: 380, minHeight: 600,
    backgroundColor: "#07090f", title: "Wexlo Business", autoHideMenuBar: true,
    icon: path.join(__dirname, "build", "icon.png"),
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  const sameApp = (u) => { try { return new URL(u).origin === URL_.origin; } catch { return false; } };
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^(https?|mailto|tel):/.test(url)) shell.openExternal(url);  // WhatsApp, M-Pesa help, etc.
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (e, url) => {
    if (!sameApp(url) && !url.startsWith("file:")) { e.preventDefault(); shell.openExternal(url); }
  });
  win.webContents.on("did-fail-load", (_e, code, _desc, url, isMainFrame) => {
    if (isMainFrame && code !== -3) win.loadFile(path.join(__dirname, "offline.html"), { query: { url: URL_.href } });
  });
  win.loadURL(URL_.href);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.whenReady().then(() => {
    if (process.platform === "darwin") {
      Menu.setApplicationMenu(Menu.buildFromTemplate([{ role: "appMenu" }, { role: "editMenu" }, { role: "viewMenu" }, { role: "windowMenu" }]));
    } else {
      Menu.setApplicationMenu(null);
    }
    createWindow();
    app.on("activate", () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
  });
  app.on("window-all-closed", () => { if (process.platform !== "darwin") app.quit(); });
}
