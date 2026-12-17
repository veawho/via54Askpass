<#
.SYNOPSIS
    Local release driver for via54Askpass, built on the GitHub CLI (gh).

.DESCRIPTION
    Dry run by default. Runs the whole local chain and prints the git/gh plan:

        1. version consistency (scripts/check_version.py --tag)
        2. workspace cleanliness
        3. byte-compile all python sources
        4. smoke tests (tests/smoke.py, tk cases auto-skipped without a GUI)
        5. packaging (scripts/build_release.py --clean)
        6. artifact verification (scripts/verify_release.py)
        7. gh environment (installed + authenticated) and tag/remote resolution

    Nothing is tagged, pushed or published unless -Push is given. With -Push the
    script additionally runs:

        git tag -a <tag> -m "via54Askpass <version>"
        git push <remote> <tag>
        gh release create <tag> dist/* --title ... --generate-notes --verify-tag
        gh release download <tag> --dir <tmp>   + verify_release.py --dist <tmp>

    The last step is a read-back check: the published assets are downloaded again
    and re-verified, so "uploaded but broken" cannot pass silently.

.PARAMETER Tag
    Tag to release, e.g. v1.2.1. Defaults to "v" + version from askpass.py.

.PARAMETER Push
    Really tag, push and publish. Without it the script is a rehearsal.

.PARAMETER Draft
    Create the GitHub Release as a draft (only with -Push).

.PARAMETER SkipSmoke
    Skip tests/smoke.py (not recommended).

.PARAMETER AllowDirty
    Allow a dirty working tree. Ignored unless -Push is also given; the check is
    a hard failure for a real release because a tag must point at committed code.

.PARAMETER NotesFile
    Markdown file used as release notes. Default: --generate-notes.

.PARAMETER Remote
    Git remote to push the tag to. Default: "github" if present, else "origin".

.EXAMPLE
    pwsh scripts/release.ps1

.EXAMPLE
    pwsh scripts/release.ps1 -Tag v1.2.1

.EXAMPLE
    pwsh scripts/release.ps1 -Push
#>
[CmdletBinding()]
param(
    [string]$Tag = "",
    [switch]$Push,
    [switch]$Draft,
    [switch]$SkipSmoke,
    [switch]$AllowDirty,
    [string]$NotesFile = "",
    [string]$Remote = ""
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# Make native tool output deterministic and UTF-8 safe on Windows runners.
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$script:StepIndex = 0

function Write-Step {
    param([string]$Message)
    $script:StepIndex++
    Write-Host ""
    Write-Host ("[{0}] {1}" -f $script:StepIndex, $Message) -ForegroundColor Cyan
}

function Write-Info {
    param([string]$Message)
    Write-Host ("     " + $Message) -ForegroundColor DarkGray
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @()
    )
    Write-Info ("$Exe " + (Format-Args $Arguments))
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw ("command failed with exit code {0}: {1} {2}" -f $LASTEXITCODE, $Exe, ($Arguments -join ' '))
    }
}

function Format-Args {
    param([string[]]$Arguments = @())
    ($Arguments | ForEach-Object {
        if ($_ -match '\s') { '"{0}"' -f $_ } else { $_ }
    }) -join ' '
}

function Invoke-Python {
    param([string[]]$Arguments = @())
    Invoke-Native -Exe $script:PythonExe -Arguments $Arguments
}

# --------------------------------------------------------------------------
# 0. locate the repo
# --------------------------------------------------------------------------
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root

if (-not (Test-Path (Join-Path $Root '.git'))) {
    throw "not a git repository: $Root"
}

$script:PythonExe = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $script:PythonExe) { throw "python is not on PATH" }
$script:PythonExe = $script:PythonExe.Source

Write-Host "via54Askpass local release driver" -ForegroundColor Green
Write-Info ("repo   : " + $Root)
Write-Info ("python : " + $script:PythonExe)
Write-Info ("mode   : " + $(if ($Push) { "PUSH (tag + push + GitHub Release)" } else { "DRY RUN (nothing is tagged, pushed or published)" }))

# --------------------------------------------------------------------------
# 1. version
# --------------------------------------------------------------------------
Write-Step "Read version from askpass.py"
$version = (& $script:PythonExe (Join-Path $Root 'scripts/check_version.py') '--print-version').Trim()
if ($LASTEXITCODE -ne 0 -or -not $version) {
    throw "cannot read version from askpass.py"
}
Write-Info ("version : " + $version)

if (-not $Tag) { $Tag = "v$version" }
if ($Tag -notmatch '^v\d+\.\d+\.\d+$') {
    throw "tag '$Tag' is not of the form vX.Y.Z"
}
Write-Info ("tag     : " + $Tag)

# --------------------------------------------------------------------------
# 2. version consistency across the three sources (+ tag)
# --------------------------------------------------------------------------
Write-Step "Version consistency (askpass.py / askpass_brand.py / README.md / tag)"
Invoke-Python @('scripts/check_version.py', '--tag', $Tag)

# --------------------------------------------------------------------------
# 3. workspace state
# --------------------------------------------------------------------------
Write-Step "Check working tree"
$status = @(& git status --porcelain)
if ($LASTEXITCODE -ne 0) { throw "git status failed" }
if ($status.Count -gt 0) {
    Write-Info ("dirty entries: " + $status.Count)
    $status | ForEach-Object { Write-Info ("  " + $_) }
    if ($Push -and -not $AllowDirty) {
        throw "working tree is dirty; commit the changes first (or pass -AllowDirty)"
    }
    if (-not $Push) {
        Write-Warning "working tree is dirty - a real release (-Push) would refuse until it is committed"
    }
} else {
    Write-Info "clean"
}

# --------------------------------------------------------------------------
# 4. byte-compile
# --------------------------------------------------------------------------
Write-Step "Byte-compile python sources"
Invoke-Python @('-m', 'compileall', '-q', 'askpass.py', 'askpass_brand.py', 'askpass_brand_assets.py', 'examples', 'tests', 'tools', 'scripts')

# --------------------------------------------------------------------------
# 5. smoke tests
# --------------------------------------------------------------------------
if ($SkipSmoke) {
    Write-Step "Smoke tests (skipped by -SkipSmoke)"
} else {
    Write-Step "Smoke tests (tests/smoke.py)"
    Invoke-Python @('tests/smoke.py')
}

# --------------------------------------------------------------------------
# 6. package
# --------------------------------------------------------------------------
Write-Step "Build release artifacts"
Invoke-Python @('scripts/build_release.py', '--clean')

# --------------------------------------------------------------------------
# 7. verify artifacts
# --------------------------------------------------------------------------
Write-Step "Verify artifacts (checksums, zip members, zipapp runs)"
Invoke-Python @('scripts/verify_release.py')

# --------------------------------------------------------------------------
# 8. gh environment, tag and remote resolution
# --------------------------------------------------------------------------
Write-Step "Check gh CLI"
$gh = Get-Command gh -ErrorAction SilentlyContinue
if (-not $gh) {
    throw "gh CLI not found; install it from https://cli.github.com/"
}
Invoke-Native -Exe $gh.Source -Arguments @('--version')
# Dry runs (and CI rehearsals) do not need credentials; a real -Push does.
& $gh.Source 'auth' 'status' 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    if ($Push) {
        throw "gh CLI is not authenticated; run 'gh auth login' (or set GH_TOKEN) first"
    }
    Write-Warning "gh CLI is not authenticated - dry run continues, but -Push would refuse to publish"
} else {
    Write-Info "gh CLI authenticated"
}

Write-Step "Check tag is not taken yet"
$existingTag = @(& git tag --list $Tag)
if ($LASTEXITCODE -ne 0) { throw "git tag --list failed" }
if ($existingTag.Count -gt 0) {
    if ($Push) {
        throw "tag '$Tag' already exists locally; bump the version or delete the tag first"
    }
    Write-Warning "tag '$Tag' already exists locally - a real -Push would refuse until the version is bumped"
} else {
    Write-Info "tag '$Tag' is free"
}

Write-Step "Resolve push remote"
$remotes = @(& git remote)
if ($LASTEXITCODE -ne 0) { throw "git remote failed" }
if ($remotes.Count -eq 0) { throw "no git remote configured" }
if ($Remote) {
    if ($remotes -notcontains $Remote) { throw "remote '$Remote' does not exist (have: $($remotes -join ', '))" }
    $remoteName = $Remote
} elseif ($remotes -contains 'github') {
    $remoteName = 'github'
} elseif ($remotes -contains 'origin') {
    $remoteName = 'origin'
} else {
    $remoteName = $remotes[0]
}
$remoteUrl = (& git remote get-url $remoteName).Trim()
Write-Info ("remote  : $remoteName  $remoteUrl")

# --------------------------------------------------------------------------
# 9. compose the release plan
# --------------------------------------------------------------------------
$assets = @(Get-ChildItem -Path (Join-Path $Root 'dist') -File | Sort-Object Name | ForEach-Object { $_.FullName })
if ($assets.Count -eq 0) { throw "dist/ is empty" }

$title = "via54Askpass $version"
$notesArgs = @()
if ($NotesFile) {
    if (-not (Test-Path $NotesFile)) { throw "notes file not found: $NotesFile" }
    $notesArgs = @('--notes-file', (Resolve-Path $NotesFile).Path)
} else {
    $notesArgs = @('--generate-notes')
}
$draftArgs = @()
if ($Draft) { $draftArgs = @('--draft') }

$tagMessage = "via54Askpass $version"
$createArgs = @('release', 'create', $Tag) + $assets + @('--title', $title, '--verify-tag') + $notesArgs + $draftArgs

Write-Step "Release plan"
Write-Info ("git tag -a {0} -m `"{1}`"" -f $Tag, $tagMessage)
Write-Info ("git push {0} {1}" -f $remoteName, $Tag)
Write-Info ("gh " + (Format-Args $createArgs))
Write-Info ("gh release download {0} --dir <tmp>  then  python scripts/verify_release.py --dist <tmp>" -f $Tag)
Write-Info ("assets ({0}):" -f $assets.Count)
$assets | ForEach-Object { Write-Info ("  " + (Split-Path -Leaf $_)) }

if (-not $Push) {
    Write-Host ""
    Write-Host "DRY RUN complete: checks and packaging passed, nothing was tagged, pushed or published." -ForegroundColor Yellow
    Write-Host "Re-run with -Push to tag, push and create the GitHub Release." -ForegroundColor Yellow
    exit 0
}

# --------------------------------------------------------------------------
# 10. real release
# --------------------------------------------------------------------------
Write-Step "Create annotated tag"
Invoke-Native -Exe 'git' -Arguments @('tag', '-a', $Tag, '-m', $tagMessage)

Write-Step "Push tag to $remoteName"
Invoke-Native -Exe 'git' -Arguments @('push', $remoteName, $Tag)

Write-Step "Create GitHub Release (or upload to the existing one)"
& $gh.Source 'release' 'view' $Tag 2>$null | Out-Null
$releaseExists = ($LASTEXITCODE -eq 0)
if ($releaseExists) {
    Write-Info "release $Tag already exists, uploading assets with --clobber"
    Invoke-Native -Exe $gh.Source -Arguments (@('release', 'upload', $Tag) + $assets + @('--clobber'))
} else {
    Invoke-Native -Exe $gh.Source -Arguments $createArgs
}

Write-Step "Read back the published release"
Invoke-Native -Exe $gh.Source -Arguments @('release', 'view', $Tag, '--json', 'tagName,name,url,isDraft,assets')

$verifyDir = Join-Path ([System.IO.Path]::GetTempPath()) ("via54askpass-verify-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
Write-Step "Download published assets and re-verify"
Invoke-Native -Exe $gh.Source -Arguments @('release', 'download', $Tag, '--dir', $verifyDir, '--clobber')
Invoke-Python @('scripts/verify_release.py', '--dist', $verifyDir)

Write-Host ""
Write-Host "Release $Tag published and verified." -ForegroundColor Green
