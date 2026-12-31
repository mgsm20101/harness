<#
.SYNOPSIS
  Quick install of the harness into a project, from a git repository or a local folder.
.DESCRIPTION
  Clones a git source (shallow) into a temporary staging folder, or uses a local folder as is,
  then runs tools/install.py. Without -Apply it only previews. The installer never overwrites:
  any differing file aborts the whole install. The staging clone is removed afterwards.
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app                     # preview from this folder
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Apply              # install from this folder
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Source https://github.com/mgsm20101/harness.git -Ref v1.9.0 -Apply
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Tool codex -Apply   # skills in .agents/skills, no Claude subagents
.EXAMPLE
  .\install.ps1 -Scope user -Apply                          # portable skills into ~/.claude/skills
.EXAMPLE
  .\install.ps1 -Scope user -Tool codex -Apply              # portable skills into ~/.agents/skills
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Tool antigravity -Apply   # .agents/skills, .agents/agents; hooks via /harness-start
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Tool any -Apply     # any other agent that reads AGENTS.md and .agents/skills
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Source https://github.com/mgsm20101/harness.git -Ref v1.9.0 -Update -Apply   # update an existing install
.EXAMPLE
  .\install.ps1 -Target D:\work\my-app -Enable rules,hooks -Apply   # also turn on the rules and the guards; your own content stays
#>
param(
    [string]$Target,
    [string]$Source = $PSScriptRoot,
    [string]$Ref,
    [ValidateSet('claude', 'codex', 'antigravity', 'any')][string]$Tool = 'claude',
    [ValidateSet('project', 'user')][string]$Scope = 'project',
    [string[]]$Enable = @(),
    [switch]$Update,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
if ($Scope -eq 'project' -and [string]::IsNullOrWhiteSpace($Target)) { throw 'Pass -Target <project folder> (or -Scope user).' }

function Find-Python {
    foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
        if (Get-Command $candidate[0] -ErrorAction SilentlyContinue) { return ,$candidate }
    }
    throw 'Python 3.10+ not found (tried py -3, python, python3).'
}

if ([string]::IsNullOrWhiteSpace($Source)) { throw 'Pass -Source <git URL or local folder>.' }
$isGit = $Source -match '^(https?://|ssh://|file://|git@)' -or $Source.EndsWith('.git')
$staging = $null
try {
    if ($isGit) {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'git is required for a git source.' }
        $staging = Join-Path ([IO.Path]::GetTempPath()) ('harness-' + [guid]::NewGuid().ToString('N'))
        $cloneArgs = @('-c', 'advice.detachedHead=false', 'clone', '--quiet', '--depth', '1')
        if ($Ref) { $cloneArgs += @('--branch', $Ref) }
        & git @cloneArgs -- $Source $staging
        if ($LASTEXITCODE -ne 0) { throw "git clone failed ($LASTEXITCODE)." }
        $root = $staging
    } else {
        $root = (Resolve-Path -LiteralPath $Source).Path
    }
    $installer = Join-Path $root 'tools/install.py'
    if (-not (Test-Path -LiteralPath $installer) -or -not (Test-Path -LiteralPath (Join-Path $root 'payload'))) {
        throw "Not a harness package (missing tools/install.py or payload): $root"
    }
    $py = Find-Python
    $pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
    $installArgs = $pyArgs + @($installer, '--tool', $Tool, '--scope', $Scope)
    if ($Target) { $installArgs += @('--target', $Target) }
    if ($Update) { $installArgs += '--update' }
    if ($Enable) { $installArgs += @('--enable', ($Enable -join ',')) }
    if ($Apply) { $installArgs += '--apply' }
    & $pyExe @installArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if ($Apply -and $Scope -eq 'user') {
        Write-Host "Next: restart $Tool so it loads the new skills."
    } elseif ($Apply) {
        $engine = '.claude/harness'
        if (-not (Test-Path -LiteralPath (Join-Path $Target "$engine/HARNESS-VERSION"))) { $engine = '.agents/harness' }
        & $pyExe @($pyArgs + @('-B', (Join-Path $Target "$engine/tools/validate.py"), '--root', $Target))
        $app = @{ claude = 'Claude Code'; codex = 'Codex'; antigravity = 'Antigravity'; any = 'your agent' }[$Tool]
        $instructions = if ($Tool -eq 'claude') { 'CLAUDE.md' } else { 'AGENTS.md' }
        if (($Enable -join ',') -match 'rules') {
            Write-Host "Next: restart $app, then just say what you want."
        } else {
            Write-Host "Next: run this again with -Update -Enable rules,hooks -Apply to turn on the rules and the guards, or merge $engine/CLAUDE.fragment.md into $instructions yourself. Then restart $app."
        }
    } else {
        Write-Host 'Preview only. Rerun with -Apply to install.'
    }
} finally {
    if ($staging -and (Test-Path -LiteralPath $staging)) { Remove-Item -LiteralPath $staging -Recurse -Force }
}
