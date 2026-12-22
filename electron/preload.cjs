const { contextBridge, ipcRenderer } = require('electron')
const receive = (channel, fn) => {
  const handler = (_event, value) => fn(value)
  ipcRenderer.on(channel, handler)
  return () => ipcRenderer.removeListener(channel, handler)
}
contextBridge.exposeInMainWorld('jarvis', {
  request: async (op, arg) => {
    const result = await ipcRenderer.invoke('invoke', op, arg)
    if (result.error) throw Error(result.error)
    return result.value
  },
  events: (fn) => receive('hud-event', fn),
  link: (fn) => receive('link', fn),
  window: (action) => ipcRenderer.send('desktop', action),
})
