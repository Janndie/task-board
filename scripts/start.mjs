import { spawn, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const win = process.platform === 'win32'
const python = win ? '.venv/Scripts/python.exe' : '.venv/bin/python'
mkdirSync('.local', { recursive: true })
process.env.PIP_CACHE_DIR = resolve('.local/pip')
process.env.PIP_DISABLE_PIP_VERSION_CHECK = '1'
process.env.npm_config_cache = resolve('.local/npm')
function run(bin, args, optional = false) {
  const result = spawnSync(bin, args, { stdio: 'inherit' })
  if (result.error) throw result.error
  if (result.status !== 0 && !optional) process.exit(result.status || 1)
  return result.status === 0
}

if (!existsSync(python)) {
  const candidates = win ? [['py', '-3'], ['python']] : [['python3'], ['python']]
  const choice = candidates.find(
    ([bin, ...args]) =>
      spawnSync(bin, [...args, '-c', 'import sys; sys.exit(sys.version_info < (3,11))']).status ===
      0,
  )
  if (!choice) throw Error('Требуется Python 3.11 или новее с модулем venv')
  run(choice[0], [...choice.slice(1), '-m', 'venv', '.venv'])
}
const pip = ['-m', 'pip', 'install', '-r', 'backend/requirements.txt']
if (!run(python, [...pip, '--retries', '1', '--timeout', '10'], true)) {
  console.log('Повторная установка через зеркало PyPI (Aliyun)')
  run(python, [...pip, '--index-url', 'https://mirrors.aliyun.com/pypi/simple'])
}
const npm = (...args) =>
  run(process.execPath, [process.env.npm_execpath, '--prefix', 'frontend', ...args])
npm('ci', '--no-fund', '--no-audit')
npm('run', 'build')
const server = spawn(
  python,
  ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8000'],
  { stdio: 'inherit' },
)
// Windows distributes Ctrl+C to the entire console process group.
process.on('SIGINT', () => {
  if (!win) server.kill('SIGINT')
})
process.on('SIGTERM', () => server.kill('SIGTERM'))
server.on('exit', (code) => {
  process.exitCode = code ?? 0
})
