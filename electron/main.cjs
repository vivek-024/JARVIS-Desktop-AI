const {
  app,
  BrowserWindow,
  ipcMain,
  session,
  dialog,
  screen,
} = require('electron')
const { join } = require('node:path')
const { pathToFileURL } = require('node:url')
const { createInterface } = require('node:readline')
const { spawn } = require('node:child_process')
const { existsSync } = require('node:fs')
const WebSocket = require('ws')
const root = join(__dirname, '..')
const index = join(root, 'dist', 'index.html')
const interpreter = join(
  root,
  '.venv',
  process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
)
let win,
  child,
  connection,
  socket,
  timer,
  owner = false,
  stopping = false,
  ready = false,
  failures = 0
let serial = 0,
  watchdog
const pending = new Map()
let state = { state: 'starting' }
function send(channel, payload) {
  if (ready && win && !win.isDestroyed()) win.webContents.send(channel, payload)
}
function report(next) {
  state = next
  send('link', state)
}
function watchEvents() {
  clearTimeout(timer)
  clearTimeout(watchdog)
  if (!connection || !ready || stopping) return
  if (socket) {
    socket.removeAllListeners('close')
    socket.terminate()
  }
  const { port, token } = connection
  socket = new WebSocket('ws://127.0.0.1:' + port + '/v1/events', {
    headers: { Authorization: 'Bearer ' + token },
    handshakeTimeout: 4500,
    perMessageDeflate: false,
    maxPayload: 2 * 1024 * 1024,
  })
  const current = socket
  function arm() {
    clearTimeout(watchdog)
    watchdog = setTimeout(() => {
      if (socket === current) current.terminate()
    }, 12000)
  }
  arm()
  socket.on('message', (buf) => {
    if (current !== socket) return
    arm()
    let event
    try {
      event = JSON.parse(buf.toString())
    } catch {
      return
    }
    if (event.type === 'hello') {
      failures = 0
      report({ state: 'online' })
    }
    send('hud-event', event)
  })
  socket.on('error', () => {})
  socket.on('close', () => {
    if (stopping || !connection) return
    report({ state: 'connecting' })
    timer = setTimeout(
      watchEvents,
      Math.min(5000, 250 * 2 ** Math.min(failures++, 5)),
    )
  })
}
function startEngine() {
  if (child || stopping) return
  report({ state: 'starting' })
  failures = 0
  if (!existsSync(interpreter)) {
    report({
      state: 'error',
      message: 'Missing .venv. Run the setup script in this project first.',
    })
    return
  }
  const proc = spawn(interpreter, ['-u', '-m', 'jarvis.host'], {
    cwd: root,
    windowsHide: true,
    stdio: ['pipe', 'pipe', 'pipe'],
    env: { ...process.env, PYTHONUTF8: '1' },
  })
  child = proc
  let portInUse = false
  // Read only the bootstrap record. Neither output stream goes to the renderer or a log.
  const lines = createInterface({ input: proc.stdout })
  let booting = true
  lines.on('line', (line) => {
    if (child !== proc || stopping) return
    let config
    try {
      config = JSON.parse(line)
    } catch {
      if (booting) proc.kill()
      return
    }
    if (!booting) {
      const entry = pending.get(config?.id)
      if (entry) entry.finish(config)
      return
    }
    booting = false
    if (!Number.isInteger(config.port) || !/^[\w-]{32,}$/.test(config.token))
      return proc.kill()
    connection = config
    watchEvents()
  })
  proc.stderr.on('data', (chunk) => {
    if (/already in use|10048|Errno 98/i.test(chunk.toString()))
      portInUse = true
  })
  proc.stdin.on('error', () => {})
  proc.on('error', () => {})
  proc.on('close', () => {
    if (child !== proc) return
    for (const entry of pending.values())
      entry.finish({ error: 'Python stopped. Check Activity before retrying.' })
    child = null
    connection = null
    clearTimeout(timer)
    if (socket) socket.terminate()
    if (stopping) {
      owner = true
      app.quit()
      return
    }
    report({
      state: 'error',
      message: portInUse
        ? 'The API port is in use. Stop the other JARVIS server, then retry.'
        : 'Engine stopped. Check .env and run python -m jarvis serve for diagnostics.',
    })
  })
}
const commands = {
  devices: ['GET', 'devices'],
  device: ['POST', 'device'],
  cancel: ['POST', 'cancel'],
  status: ['GET', 'status'],
  model: ['GET', 'model'],
  chat: ['POST', 'chat'],
  voice: ['POST', 'voice'],
  vision: ['POST', 'vision'],
  weather: ['POST', 'tools/get_weather'],
  open: ['POST', 'tools/open_app'],
  close: ['POST', 'tools/close_app'],
  media: ['POST', 'tools/control_media'],
  save: ['POST', 'tools/save_memory'],
  recall: ['POST', 'tools/recall_memory'],
  reminders: ['GET', 'reminders'],
}
async function request(op, arg = {}) {
  if (!connection) throw Error('Engine unavailable.')
  let method, path
  if (Object.hasOwn(commands, op)) {
    ;[method, path] = commands[op]
  } else if (
    op === 'decision' &&
    typeof arg.id === 'string' &&
    /^[\w-]{24}$/.test(arg.id)
  ) {
    method = 'POST'
    path = 'approvals/' + arg.id
    arg = { approve: arg.approve }
  } else if (
    (op === 'forget' || op === 'ack') &&
    Number.isSafeInteger(arg.id) &&
    arg.id > 0
  ) {
    method = op === 'forget' ? 'DELETE' : 'POST'
    path =
      op === 'forget' ? 'memories/' + arg.id : 'reminders/' + arg.id + '/ack'
    arg = {}
  } else throw Error('Unsupported operation.')
  const id = ++serial
  if (!child?.stdin.writable || pending.size >= 48)
    throw Error('Command channel unavailable.')
  const line =
    JSON.stringify({ id, method, path: '/v1/' + path, body: arg }) + '\n'
  return new Promise((resolve, reject) => {
    const finish = (msg) => {
      if (!pending.delete(id)) return
      clearTimeout(deadline)
      if (msg.error) reject(Error(msg.error))
      else resolve(msg.value)
    }
    const ms =
      op === 'chat'
        ? connection.timeout * 1000
        : op === 'status'
          ? 4800
          : op === 'model'
            ? 6000
            : 22000
    const deadline = setTimeout(
      () =>
        finish({
          error: op + ' timed out. Check Activity before repeating actions.',
        }),
      ms,
    )
    pending.set(id, { finish })
    child.stdin.write(line, 'utf8', (err) => {
      if (err) finish({ error: 'Python pipe closed.' })
    })
  })
}
function trusted(e) {
  return (
    !!win &&
    e.senderFrame === win.webContents.mainFrame &&
    e.senderFrame.url === pathToFileURL(index).href
  )
}
ipcMain.handle('invoke', async (e, op, arg) => {
  if (!trusted(e)) return { error: 'Invalid caller' }
  try {
    return { value: await request(op, arg) }
  } catch (err) {
    return { error: String(err.message || 'Connection lost.') }
  }
})
ipcMain.on('desktop', (e, action) => {
  if (!trusted(e)) return
  if (action === 'ready') {
    ready = true
    send('link', state)
    watchEvents()
  } else if (action === 'retry') {
    if (child) watchEvents()
    else startEngine()
  } else if (action === 'minimize') win.minimize()
  else if (action === 'maximize')
    win.isMaximized() ? win.unmaximize() : win.maximize()
  else if (action === 'fullscreen') win.setFullScreen(!win.isFullScreen())
  else if (action === 'quit') app.quit()
})
function boot() {
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) =>
    cb(false),
  )
  session.defaultSession.setPermissionCheckHandler(() => false)
  const { width, height } = screen.getPrimaryDisplay().workAreaSize
  win = new BrowserWindow({
    width: Math.min(width, 1520),
    height: Math.min(height, 940),
    minWidth: Math.min(1000, width),
    minHeight: Math.min(650, height),
    title: 'J.A.R.V.I.S.',
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    show: false,
    webPreferences: {
      preload: join(__dirname, 'preload.cjs'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      webSecurity: true,
      webviewTag: false,
      devTools: !app.isPackaged,
    },
  })
  win.removeMenu()
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event) => event.preventDefault())
  win.webContents.on('did-start-loading', () => {
    ready = false
  })
  win.on('closed', () => {
    win = null
    app.quit()
  })
  win.once('ready-to-show', () => win.show())
  if (!existsSync(index)) {
    dialog.showErrorBox(
      'J.A.R.V.I.S.',
      'Build the HUD with npm run build first.',
    )
    app.quit()
    return
  }
  win.loadFile(index)
  startEngine()
}
if (process.platform !== 'linux' && !app.requestSingleInstanceLock()) app.quit()
else {
  app.on('second-instance', () => {
    if (win) {
      win.restore()
      win.focus()
    }
  })
  app.on('before-quit', (e) => {
    if (owner || !child) return
    e.preventDefault()
    if (stopping) return
    stopping = true
    clearTimeout(timer)
    socket?.terminate()
    child.stdin.end()
    setTimeout(() => {
      if (child) child.kill()
      owner = true
      app.quit()
    }, 8000).unref()
  })
  app.whenReady().then(boot)
}
