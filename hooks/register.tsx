import type { EngineInterface, Register, Timer } from 'claude-code'

const PROFILES: Record<string, string> = { grid: 'Notebook Grid', ruled: 'Notebook Ruled' }
// Keep in step with notebook/config.py
const DEFAULT_SIZE = '20'
const isSize = (word: string) => /^\d+$/.test(word) && Number(word) >= 10 && Number(word) <= 40

type Window = { id: string; profile: string; tty: string }

// Looked up while Claude Code is alive: at exit its parent may be gone already and `ps` has no answer
let ownTty: string | undefined

// The iTerm2 window the person sees. An empty tty means this process's own terminal
async function findWindow($: EngineInterface): Promise<Window | undefined> {
  if ((await $.env.get('TERM_PROGRAM')) === 'iTerm.app') {
    const id = (await $.env.get('ITERM_SESSION_ID')) ?? ''
    if (!ownTty) {
      const { exitCode, stdout } = await $.process.run(['sh', '-c', "ps -o tty= -p $PPID | tr -d ' '"])
      ownTty = exitCode === 0 && /^ttys\d+$/.test(stdout.trim()) ? stdout.trim() : undefined
    }
    return { id, profile: (await $.env.get('ITERM_PROFILE')) ?? 'Default', tty: ownTty ?? '' }
  }
  if (!(await $.env.get('CLAUDE_JOB_DIR'))) return undefined // not iTerm2 and not in the background
  const { exitCode, stdout } = await $.process.run(['python3', '-m', 'notebook.window'], { cwd: $.plugin.root })
  return exitCode === 0 ? (JSON.parse(stdout || 'null') ?? undefined) : undefined
}

// The text size the window shows now, Cmd +/- included
async function currentSize($: EngineInterface, tty: string) {
  const { exitCode, stdout } = await $.process.run(['python3', '-m', 'notebook.align', 'size', tty], { cwd: $.plugin.root })
  const size = stdout.trim()
  return exitCode === 0 && isSize(size) ? size : undefined
}

// iTerm2 switches the profile of one session on this escape sequence
async function setProfile($: EngineInterface, profile: string, tty: string) {
  const script = `printf '\\033]1337;SetProfile=%s\\a' "$1" > "/dev/\${2:-$(ps -o tty= -p $PPID | tr -d ' ')}"`
  const { exitCode, stderr } = await $.process.run(['sh', '-c', script, 'sh', profile, tty])
  if (exitCode !== 0) throw new Error(stderr)
}

// Claude Code can be stopped without running its exit hooks (killed, Ctrl+C pressed again and again).
// A tiny shell waits for it to end and puts the profile back; "off" and a clean exit call it off.
const RESTORE = '"${TMPDIR:-/tmp}/notebook-theme-restore-$PPID"'

async function arm($: EngineInterface, profile: string, tty: string) {
  const script = `pid=$PPID; tty=\${3:-$(ps -o tty= -p $pid | tr -d ' ')}; file=${RESTORE}
printf '%s\\n%s\\n' "$1" "$tty" > "$file"
nohup sh -c 'while kill -0 "$0" 2>/dev/null; do sleep 1; done; sleep 1
  [ -f "$1" ] || exit 0; { read -r profile; read -r tty; } < "$1"; rm -f "$1"
  printf "\\033]1337;SetProfile=%s\\a" "$profile" > "/dev/$tty"' "$pid" "$file" > /dev/null 2>&1 &`
  await $.process.run(['sh', '-c', script, 'sh', profile, '', tty])
}

async function disarm($: EngineInterface) {
  await $.process.run(['sh', '-c', `rm -f ${RESTORE}`])
}

// Shared by all sessions: the theme is global, the profile belongs to a window
type Saved = { theme?: string; windows: Record<string, string> }

// A background session outlives its window and would keep the light theme in the next one
type Lit = { window: string; theme: string }

async function litKey($: EngineInterface) {
  const job = await $.env.get('CLAUDE_JOB_DIR')
  return job ? `lit:${job}` : undefined
}

// Puts this session's theme back once it is shown outside the window it was switched in
async function unlight($: EngineInterface, shownIn: string | undefined) {
  const key = await litKey($)
  const lit = key ? ((await $.store.get(key)) as Lit | undefined) : undefined
  if (!key || !lit || lit.window === shownIn) return false
  await $.config.set({ key: 'theme', value: lit.theme })
  await $.store.delete(key)
  return true
}

// What the window showed at the last look; the paper follows resizing and Cmd +/-
type Watch = { timer?: Timer; busy?: boolean; grid: string; size: string }
type Shown = { window: Window; style: string }

const profileName = (style: string, size: string) =>
  size === DEFAULT_SIZE ? PROFILES[style]! : `${PROFILES[style]} ${size}`

function unwatch(watch: Watch) {
  watch.timer?.cancel()
  watch.timer = undefined
}

async function follow($: EngineInterface, watch: Watch, { window, style }: Shown) {
  const saved = (await $.store.get('saved')) as Saved | undefined
  const before = saved?.windows[window.id]
  if (before === undefined) return unwatch(watch) // switched off elsewhere
  const { exitCode, stdout } = await $.process.run(
    ['python3', '-m', 'notebook.align', 'follow', style, before, window.tty || '-', watch.grid],
    { cwd: $.plugin.root, timeoutMs: 30000 },
  )
  if (exitCode !== 0 || !stdout.trim()) return
  const state = JSON.parse(stdout) as { grid: string; size: number; changed: boolean }
  const size = String(state.size)
  watch.grid = state.grid
  if (!state.changed && size === watch.size) return
  watch.size = size
  await $.store.set('size', size)
  await $.process.run(['sleep', '1']) // iTerm2 reloads the profile file
  await setProfile($, profileName(style, size), window.tty)
}

function startWatch($: EngineInterface, watch: Watch, shown: Shown, size: string) {
  unwatch(watch)
  Object.assign(watch, { grid: '-', size, busy: false })
  watch.timer = $.clock.every(2000, () => {
    if (watch.busy) return
    watch.busy = true
    void follow($, watch, shown)
      .catch(() => {}) // the window may be gone; the next look tries again
      .finally(() => (watch.busy = false))
  })
}

// Restores this window's profile and this session's theme
async function leave($: EngineInterface, isExit: boolean) {
  const saved = (await $.store.get('saved')) as Saved | undefined
  if (!saved) return false
  const window = await findWindow($)
  const id = window?.id ?? ''
  const profile = saved.windows[id]
  if (!window || profile === undefined) return false

  const { [id]: _, ...windows } = saved.windows
  const isLast = Object.keys(windows).length === 0
  if (!isExit && saved.theme) await $.config.set({ key: 'theme', value: saved.theme })
  try {
    await setProfile($, profile, window.tty)
    await disarm($)
  } catch (error) {
    if (!isExit) throw error // on exit the window is going away: the shell left behind tries again
  }
  if (isLast) await $.store.delete('saved')
  else await $.store.set('saved', { ...saved, windows })
  return true
}

export const register: Register = on => {
  let isOn = false // in this session: the light theme paints a stripe behind messages
  const watch: Watch = { grid: '-', size: DEFAULT_SIZE }

  // The person's messages drawn without a background, so the paper shows through
  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    // A reload forgets isOn; a background session also keeps it in the store
    const key = isOn ? undefined : await litKey($)
    if (key && (await $.store.get(key))) isOn = true
    if (!isOn || (e.props.origin.kind !== 'composer' && e.props.origin.kind !== 'bridge')) return next(e)
    // Another plugin beneath already draws these messages: its look wins
    const below = await next(e)
    if (below.type !== 'engine') return below
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box marginTop={1}>
        <Box width={2} flexShrink={0}>
          <Text>❯</Text>
        </Box>
        <Text>{e.props.text.replace(/^<\/?pasted_content id="[^"\n]*">(\n|$)/gm, '').trim()}</Text>
      </Box>
    )
  })

  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'notebook',
      description: 'Exercise-book look: /notebook [grid|ruled] [size] | off',
      argumentHint: '[grid|ruled] [10-40] | off',
    })
    // A reload stops the timer: pick the window up again
    const shown = (await $.store.get('saved')) as Saved | undefined
    const window = shown ? await findWindow($) : undefined
    const style = window ? ((await $.store.get(`style:${window.id}`)) as string | undefined) : undefined
    if (window && style && shown?.windows[window.id] !== undefined) {
      startWatch($, watch, { window, style }, ((await $.store.get('size')) as string | undefined) ?? DEFAULT_SIZE)
    }
    return next(e)
  })

  on('command.run', { command: 'notebook' }, async ($, e) => {
    const words = (e.args ?? '').trim().split(/\s+/).filter(Boolean)
    if (words.length === 1 && words[0] === 'off') {
      unwatch(watch)
      const window = await findWindow($)
      const shown = (await $.store.get('saved')) as Saved | undefined
      if (window && shown?.windows[window.id] !== undefined) {
        const size = await currentSize($, window.tty)
        if (size) await $.store.set('size', size) // the next /notebook starts with it
      }
      const left = await leave($, false)
      const reset = await unlight($, undefined)
      isOn = false
      $.ui.invalidate('ui.render') // rows already on screen
      return { text: left || reset ? 'Notebook is off.' : 'Notebook was not on.' }
    }
    const asked = words.find(isSize)
    const [style = 'grid', ...rest] = words.filter(word => !isSize(word))
    const base = PROFILES[style]
    if (!base || rest.length) return { text: 'Usage: /notebook [grid|ruled] [10-40] | off' }
    const window = await findWindow($)
    if (!window) return { text: 'Notebook needs iTerm2.' }
    unwatch(watch) // no looking while the profile is being switched

    const installed = await $.process.run([
      'sh', '-c', 'grep -q claude-notebook-ruled-28 "$HOME/Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json"',
    ])
    if (installed.exitCode !== 0) {
      const result = await $.process
        .run(['uv', 'run', '--no-dev', '--frozen', 'python', '-m', 'notebook', 'install'], {
          cwd: $.plugin.root,
          timeoutMs: 120000,
        })
        .catch((error: unknown) => ({ exitCode: 1, stderr: `${error}\nIs uv installed? https://docs.astral.sh/uv/` }))
      if (result.exitCode !== 0) return { text: `Install failed: ${result.stderr}` }
      await $.process.run(['sleep', '3']) // iTerm2 needs a moment to load new profiles
    }

    // Without a size in the command, the text keeps the size it has
    const isShown = ((await $.store.get('saved')) as Saved | undefined)?.windows[window.id] !== undefined
    const size =
      asked ??
      (isShown ? await currentSize($, window.tty) : undefined) ??
      ((await $.store.get('size')) as string | undefined) ??
      DEFAULT_SIZE
    await $.store.set('size', size)
    const profile = size === DEFAULT_SIZE ? base : `${base} ${size}`
    const ensured = await $.process.run(['python3', '-m', 'notebook.align', 'ensure', style, size], { cwd: $.plugin.root })
    if (ensured.exitCode !== 0) return { text: `Profile failed: ${ensured.stderr}` }
    if (ensured.stdout.trim()) await $.process.run(['sleep', '1']) // iTerm2 loads the new profile

    // Keep what was there before the first switch, so "off" returns to it
    const saved = ((await $.store.get('saved')) as Saved | undefined) ?? { windows: {} }
    // Anything but our own "light" is the person's choice, newer than what was saved
    const theme = (await $.config.list()).find(row => row.key === 'theme')?.value as string | undefined
    if (theme !== 'light' || !saved.theme) saved.theme = theme
    saved.windows[window.id] ??= window.profile
    await $.store.set('saved', saved)
    await setProfile($, profile, window.tty)
    await arm($, saved.windows[window.id]!, window.tty)
    // The window has its final height only now: move the lines under the text
    const align = await $.process.run(
      ['python3', '-m', 'notebook.align', style, size, saved.windows[window.id]!, window.tty],
      { cwd: $.plugin.root, timeoutMs: 30000 },
    )
    // Misplaced lines are no reason to stop half-way: go on and say so
    const warning = align.exitCode === 0 ? '' : ` Lines are not aligned: ${align.stderr}`
    if (align.stdout.trim()) {
      await $.process.run(['sleep', '1']) // iTerm2 reloads the profile file
      await setProfile($, profile, window.tty)
    }
    // The theme is global: set it for this session, then put the file back for the others
    await $.config.set({ key: 'theme', value: 'light' })
    if (saved.theme && saved.theme !== 'light') {
      await $.process.run(['sleep', '1']) // the setting has to reach the file first
      await $.process.run(['python3', '-m', 'notebook.theme', saved.theme], { cwd: $.plugin.root })
    }
    await $.store.set(`style:${window.id}`, style)
    startWatch($, watch, { window, style }, size)
    isOn = true
    $.ui.invalidate('ui.render') // rows already on screen
    const key = await litKey($)
    if (key && saved.theme) await $.store.set(key, { window: window.id, theme: saved.theme })
    return { text: `${profile} is on. /notebook off to return.${warning}` }
  })

  on('prompt.submit', async ($, e, next) => {
    const key = await litKey($)
    if (key && (await $.store.get(key)) && (await unlight($, (await findWindow($))?.id))) isOn = false
    return next(e)
  })

  on('session.end', async ($, e, next) => {
    if (e.reason !== 'clear' && e.reason !== 'resume') {
      unwatch(watch)
      // A background session is stopped from the agent list (Ctrl+X twice): the window may still
      // show other sessions, so only this session's mark goes; the look ends with /notebook off
      // or with the window
      const own = await litKey($)
      if (own) await $.store.delete(own)
      else await leave($, true)
    }
    return next(e)
  })
}
