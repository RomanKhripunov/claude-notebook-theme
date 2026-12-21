import type { EngineInterface, Register } from 'claude-code'

const PROFILES: Record<string, string> = { grid: 'Notebook Grid', ruled: 'Notebook Ruled' }
// Keep in step with notebook/config.py
const SIZES = ['16', '20', '24', '28']
const DEFAULT_SIZE = '20'

type Window = { id: string; profile: string; tty: string }

// The iTerm2 window the person sees. An empty tty means this process's own terminal
async function findWindow($: EngineInterface): Promise<Window | undefined> {
  if ((await $.env.get('TERM_PROGRAM')) === 'iTerm.app') {
    const id = (await $.env.get('ITERM_SESSION_ID')) ?? ''
    return { id, profile: (await $.env.get('ITERM_PROFILE')) ?? 'Default', tty: '' }
  }
  if (!(await $.env.get('CLAUDE_JOB_DIR'))) return undefined // not iTerm2 and not in the background
  const { exitCode, stdout } = await $.process.run(['python3', '-m', 'notebook.window'], { cwd: $.plugin.root })
  return exitCode === 0 ? (JSON.parse(stdout || 'null') ?? undefined) : undefined
}

// iTerm2 switches the profile of one session on this escape sequence
async function setProfile($: EngineInterface, profile: string, tty: string) {
  const script = `printf '\\033]1337;SetProfile=%s\\a' "$1" > "/dev/\${2:-$(ps -o tty= -p $PPID | tr -d ' ')}"`
  const { exitCode, stderr } = await $.process.run(['sh', '-c', script, 'sh', profile, tty])
  if (exitCode !== 0) throw new Error(stderr)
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
  await setProfile($, profile, window.tty)
  if (isLast) await $.store.delete('saved')
  else await $.store.set('saved', { ...saved, windows })
  return true
}

export const register: Register = on => {
  let isOn = false // in this session: the light theme paints a stripe behind messages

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
    await $.command.register({ name: 'notebook', description: 'Exercise-book look: /notebook [grid|ruled] [16|20|24|28] | off' })
    return next(e)
  })

  on('command.run', { command: 'notebook' }, async ($, e) => {
    const words = (e.args ?? '').trim().split(/\s+/).filter(Boolean)
    if (words.length === 1 && words[0] === 'off') {
      const left = await leave($, false)
      const reset = await unlight($, undefined)
      isOn = false
      $.ui.invalidate('ui.render') // rows already on screen
      return { text: left || reset ? 'Notebook is off.' : 'Notebook was not on.' }
    }
    const size = words.find(word => SIZES.includes(word)) ?? DEFAULT_SIZE
    const [style = 'grid', ...rest] = words.filter(word => !SIZES.includes(word))
    const base = PROFILES[style]
    if (!base || rest.length) return { text: 'Usage: /notebook [grid|ruled] [16|20|24|28] | off' }
    const profile = size === DEFAULT_SIZE ? base : `${base} ${size}`
    const window = await findWindow($)
    if (!window) return { text: 'Notebook needs iTerm2.' }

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

    // Keep what was there before the first switch, so "off" returns to it
    const saved = ((await $.store.get('saved')) as Saved | undefined) ?? { windows: {} }
    // Anything but our own "light" is the person's choice, newer than what was saved
    const theme = (await $.config.list()).find(row => row.key === 'theme')?.value as string | undefined
    if (theme !== 'light' || !saved.theme) saved.theme = theme
    saved.windows[window.id] ??= window.profile
    await $.store.set('saved', saved)
    await setProfile($, profile, window.tty)
    // The window has its final height only now: move the lines under the text
    const align = await $.process.run(
      ['python3', '-m', 'notebook.align', style, size, saved.windows[window.id]!],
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
    if (e.reason !== 'clear' && e.reason !== 'resume') await leave($, true)
    return next(e)
  })
}
