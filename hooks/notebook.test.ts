import { expect, mock, test } from 'claude-code/testing'

function engine(on: any, env: Record<string, string>) {
  const store = new Map<string, unknown>()
  const calls = { followed: '', looks: 0, shownSize: '', profiles: [] as string[], themes: [] as unknown[], exitThemes: [] as string[], window: 'w1' }
  on('env.get', (_: any, e: any) => ({ value: env[e.name] }))
  on('store.get', (_: any, e: any) => ({ value: store.get(e.key) }))
  on('store.set', (_: any, e: any) => ({ value: void store.set(e.key, e.value) }))
  on('store.delete', (_: any, e: any) => ({ value: void store.delete(e.key) }))
  on('config.list', () => ({ value: [{ key: 'theme', value: 'dark' }] }))
  on('config.set', (_: any, e: any) => (calls.themes.push(e.value), { value: e.value }))
  on('process.run', (_: any, e: any) => {
    if (e.argv[3] === 'sh' && e.argv[2].startsWith('printf')) calls.profiles.push(e.argv[4]) // not the helpers
    if (e.argv[2] === 'notebook.window') {
      const stdout = JSON.stringify({ id: calls.window, profile: 'Hotkey', tty: 'ttys000' })
      return { value: { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    }
    if (e.argv[3] === 'size') {
      return { value: { exitCode: 0, stdout: calls.shownSize, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    }
    if (e.argv[3] === 'follow') {
      calls.looks += 1
      return { value: { exitCode: 0, stdout: calls.followed, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    }
    if (e.argv[2] === 'notebook.theme') calls.exitThemes.push(e.argv[3])
    return { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  return calls
}

const run = ($: any, args: string) => $.command.run({ command: 'notebook', args })
const ITERM = { TERM_PROGRAM: 'iTerm.app', ITERM_PROFILE: 'Hotkey' }

test('on switches this window, off restores profile and theme', async ($, on) => {
  const calls = engine(on, ITERM)
  await run($, '')
  await run($, 'ruled')
  await run($, 'off')
  expect(calls.profiles).toEqual(['Notebook Grid', 'Notebook Ruled', 'Hotkey'])
  expect(calls.themes).toEqual(['light', 'light', 'dark'])
})

test('size picks its own profile', async ($, on) => {
  const calls = engine(on, ITERM)
  await run($, 'ruled 24')
  await run($, '28')
  await run($, 'grid 20')
  expect(calls.profiles).toEqual(['Notebook Ruled 24', 'Notebook Grid 28', 'Notebook Grid'])
})

test('running it again keeps the text size', async ($, on) => {
  const calls = engine(on, ITERM)
  await run($, '')
  calls.shownSize = '18' // Cmd - twice
  await run($, '')
  await run($, 'off')
  await run($, 'ruled')
  expect(calls.profiles).toEqual(['Notebook Grid', 'Notebook Grid 18', 'Hotkey', 'Notebook Ruled 18'])
})

test('off without on changes nothing', async ($, on) => {
  const calls = engine(on, ITERM)
  await run($, 'off')
  expect(calls.profiles).toEqual([])
  expect(calls.themes).toEqual([])
})

test('another terminal is left alone', async ($, on) => {
  const calls = engine(on, { TERM_PROGRAM: 'Apple_Terminal' })
  const result = await run($, 'grid')
  expect(result.text).toBe('Notebook needs iTerm2.')
  expect(calls.profiles).toEqual([])
})

test('a background session switches the window that shows it', async ($, on) => {
  const calls = engine(on, { CLAUDE_JOB_DIR: '/tmp/job' })
  await run($, 'ruled')
  await run($, 'off')
  expect(calls.profiles).toEqual(['Notebook Ruled', 'Hotkey'])
})

test('a background session goes dark again in another window', async ($, on) => {
  const calls = engine(on, { CLAUDE_JOB_DIR: '/tmp/job' })
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  await run($, '')
  await $.prompt.submit({ text: 'same window' } as any)
  expect(calls.themes).toEqual(['light'])
  calls.window = 'w2' // iTerm2 was restarted
  await $.prompt.submit({ text: 'new window' } as any)
  expect(calls.themes).toEqual(['light', 'dark'])
})

test('only this session stays light; exit puts the profile back', async ($, on) => {
  const calls = engine(on, ITERM)
  on('session.end', () => ({ sessionId: 'test' }))
  await run($, '')
  await $.session.end({ reason: 'prompt_input_exit' } as any)
  expect(calls.profiles).toEqual(['Notebook Grid', 'Hotkey'])
  expect(calls.themes).toEqual(['light'])
  expect(calls.exitThemes).toEqual(['dark']) // the settings file, right after switching
})

const MESSAGE = {
  plugin: 'notebook-theme',
  surface: 'terminal',
  component: 'UserMessage',
  props: { text: 'hello', origin: { kind: 'composer' } },
} as const

test('another plugin drawing the messages keeps its look', async ($, on) => {
  engine(on, ITERM)
  on('ui.render', { component: 'UserMessage' }, (($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return h(Text, {}, 'their bubble')
  }) as any)
  await run($, '')
  const view = await $.ui.mount(MESSAGE as any)
  expect(await view.find({ text: 'their bubble' })).toBeDefined()
  expect(await view.find({ text: '❯' })).toBeUndefined()
})

test('the standard message is redrawn in the notebook', async ($, on) => {
  engine(on, ITERM)
  await run($, '')
  const view = await $.ui.mount(MESSAGE as any)
  expect(await view.find({ text: '❯' })).toBeDefined()
})

test('the paper follows Cmd +/- until the notebook is off', async ($, on) => {
  const clock = mock.clock(on)
  const calls = engine(on, ITERM)
  await run($, '')
  calls.followed = JSON.stringify({ grid: '30x1380', size: 18, changed: true })
  await clock.advance(2000)
  expect(calls.profiles).toEqual(['Notebook Grid', 'Notebook Grid 18'])
  calls.followed = '' // nothing changed since
  await clock.advance(2000)
  expect(calls.profiles.length).toEqual(2)
  await run($, 'off')
  const looks = calls.looks
  await clock.advance(10000)
  expect(calls.looks).toEqual(looks)
})

test('stopping a background session leaves the window as it is', async ($, on) => {
  const calls = engine(on, { CLAUDE_JOB_DIR: '/tmp/job' })
  on('session.end', () => ({ sessionId: 'test' }))
  await run($, '')
  await $.session.end({ reason: 'other' } as any)
  expect(calls.themes).toEqual(['light'])
  expect(calls.profiles).toEqual(['Notebook Grid'])
})
