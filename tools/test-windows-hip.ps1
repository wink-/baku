# Real Cycles render on a Windows host with an AMD adapter. Fails on CPU fallback.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Ba,
    [Parameter(Mandatory)][string]$OutDir,
    [switch]$RequireRT
)
$ErrorActionPreference = 'Stop'
$baPath = (Resolve-Path -LiteralPath $Ba).Path
if (Test-Path -LiteralPath $OutDir) { throw 'Use a new output folder' }
$work = (New-Item -ItemType Directory -Path $OutDir).FullName
$id = 'hip-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$program = Join-Path $work 'probe.js'
@'
const file = fs.stat('probe.js').path
const path = file.slice(0,-'probe.js'.length) + 'hip.png'
if (!C.scene.camera) throw Error('Factory scene camera missing')
const project = file.slice(0,-'probe.js'.length) + 'probe.blend'
await ba.session.save({path:project, compress:true})
await ba.session.open({path:project})
if (!C.scene.camera) throw Error('Reopened scene camera missing')
const frame = await ba.render.frame({path, engine:'CYCLES', device:'GPU', width:320, height:240,
  percentage:100, samples:4, attach:'none'})
if (frame.device !== 'HIP' || frame.device_fallback_reason || frame.stats?.is_blank !== false)
  throw Error('Expected a nonblank Cycles HIP frame')
return {device:frame.device, ms:frame.render_ms, path:frame.path, stats:frame.stats}
'@ | Set-Content -LiteralPath $program -Encoding ascii
$priorRuntime = $env:BAKU_RUNTIME_DIR
$priorConfig = $env:BAKU_CONFIG
$priorRT = $env:BAKU_HIPRT
$priorTrace = $env:BAKU_HIPRT_TRACE
# A Windows worker creates an AF_UNIX socket below scratch/<session>-<pid>.
# Keep runtime paths short even if the output folder is deeply nested.
$runtime = @($priorRuntime, (Join-Path $work 'run'), (Join-Path ([IO.Path]::GetTempPath()) 'ba-hip'),
    (Join-Path $env:LOCALAPPDATA 'ba-hip')) | Where-Object {
        $_ -and [IO.Path]::IsPathFullyQualified($_) -and [Text.Encoding]::UTF8.GetByteCount($_) -le 55
    } | Select-Object -First 1
if (!$runtime) { throw 'Set BAKU_RUNTIME_DIR to a short private local folder (<= 55 UTF-8 bytes, e.g. C:\baku-rt) for Windows GPU sockets.' }
try {
    $env:BAKU_RUNTIME_DIR = $runtime
    $env:BAKU_CONFIG = Join-Path $work 'config.json'
    $env:BAKU_HIPRT = if ($RequireRT) { '1' } else { '0' }
    $env:BAKU_HIPRT_TRACE = '1'
    & $baPath --session $id config.set --cycles_device HIP --apply_engine false | Out-Null
    if ($LASTEXITCODE) { throw 'Could not request HIP for the test session' }
    $output = & $baPath --session $id script $program --root $work --timeout_ms 600000
    if ($LASTEXITCODE) { throw "HIP render failed: $output" }
    $result = ($output | ConvertFrom-Json).result
    if ($result.device -ne 'HIP' -or !(Test-Path -LiteralPath "$work\hip.png")) { throw 'No HIP frame' }
    $logs = Get-ChildItem -LiteralPath "$runtime/logs" -Filter "$id.renderer-*.log" -File
    if (!$logs) { throw 'No render worker log. Cannot check traversal mode.' }
    $trace = $logs |
        Select-String -Pattern 'BAKU_HIPRT_DISPATCH (gfx[0-9a-f]+) ([1-9][0-9]*)' | Select-Object -First 1
    if ($RequireRT -and !$trace) { throw 'No HIP RT closest-hit dispatch in the render worker.' }
    if (!$RequireRT -and $trace) { throw 'HIP RT was active during the standard HIP control.' }
    if ($trace) {
        $result | Add-Member -NotePropertyName hiprt -NotePropertyValue $trace.Matches[0].Groups[1].Value
        $trace.Line | Set-Content -LiteralPath "$work/dispatch.log"
    }
    $result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath "$work/result.json"
    $result
} finally {
    try {
        $PSNativeCommandUseErrorActionPreference = $false
        & $baPath --session $id session.shutdown 2>$null | Out-Null
    } catch {
    } finally {
        $env:BAKU_RUNTIME_DIR = $priorRuntime
        $env:BAKU_CONFIG = $priorConfig
        $env:BAKU_HIPRT = $priorRT
        $env:BAKU_HIPRT_TRACE = $priorTrace
    }
}
