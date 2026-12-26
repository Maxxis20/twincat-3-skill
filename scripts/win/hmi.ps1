# hmi.ps1 - the project's own HMI server and a headless browser, on the TwinCAT machine (tc.sh hmi, tc.sh hmi-shot).
#   hmi.ps1 map <AMS NetId> <symbols.json>          the PLC's address, map the symbols, histories; reads every symbol once
#   hmi.ps1 shot <png> <width> <height> [wait s] [steps]   picture of the running page, after the steps of a file
# Steps, one a line:  click <control id> | wait <s> | until <s> <js> | js <expression, printed> | text <id> | shot <name.png>
#   type <text>: into the number box clicked before, then Enter
# A click is a real mouse click in the middle of the control; it fails when something else lies on top. until: true within s.
# The server answers a local client without a login. It writes what it is told into the project's files itself.
# Names are not case sensitive: $a, $b, $c, $d, $e are the parameters.
param([Parameter(Mandatory)][string]$Do, [string]$A, [string]$B, [string]$C, [string]$D = '4', [string]$E = '', [int]$Port = 3000)
trap { "ERROR line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"; exit 1 }
$me = [Net.IPAddress]::Loopback.ToString()
$ErrorActionPreference = 'Stop'; $none = [Threading.CancellationToken]::None
function WsOpen([string]$url, [string]$origin){
  $w = New-Object Net.WebSockets.ClientWebSocket; if($origin){ $w.Options.SetRequestHeader('Origin', $origin) }
  try { [void]$w.ConnectAsync([Uri]$url, $none).Wait(5000) } catch { throw "no answer at $url" }
  if($w.State -ne 'Open'){ throw "no answer at $url" }; $w }
function WsGet($w, [int]$ms = 20000){
  $m = New-Object IO.MemoryStream; $buf = New-Object byte[] 262144
  do { $t = $w.ReceiveAsync((New-Object ArraySegment[byte] (,$buf)), $none); if(-not $t.Wait($ms)){ throw 'no answer in time' }; $m.Write($buf, 0, $t.Result.Count) } until($t.Result.EndOfMessage)
  [Text.Encoding]::UTF8.GetString($m.ToArray()) }
function WsPut($w, [string]$s){ $x = [Text.Encoding]::UTF8.GetBytes($s); [void]$w.SendAsync((New-Object ArraySegment[byte] (,$x)), 'Text', $true, $none).Wait(5000) }
$script:id = 0
# Hmi <symbol> [value]: one command to the HMI server; its error stops the script
function Hmi([string]$symbol, $value, [switch]$soft){
  $q = @{ symbol = $symbol }; if($PSBoundParameters.ContainsKey('value')){ $q.writeValue = $value }
  $script:id++; $n = $script:id
  WsPut $script:srv (@{ id = $n; requestType = 'ReadWrite'; commands = @($q) } | ConvertTo-Json -Depth 20 -Compress)
  do { $r = WsGet $script:srv | ConvertFrom-Json } until([int]$r.id -eq $n)
  $x = $r.commands[0]; $er = $x.error; if(-not $er){ $er = $r.error }
  if($er -and -not $soft){ throw "HMI server, ${symbol}: $($er.domain) $($er.code) $($er.message) $($er.reason)" }
  $x }
switch($Do){
  'map' {
    $j = Get-Content $B -Raw | ConvertFrom-Json; $plc = $j.plc
    $script:srv = WsOpen "ws://${me}:$Port/" "http://${me}:$Port"
    [void](Hmi "ADS.Config::RUNTIMES::${plc}::NETID" $A); Start-Sleep 3
    $bad = 0
    foreach($s in $j.symbols){
      $new = @{ ACCESS = 3; AUTOMAP = $true; DOMAIN = 'ADS'; MAPPING = "${plc}::" + ($s -replace '\.', '::'); NAME = "$plc.$s" }
      if((Hmi "$plc.$s" -soft).error){ $r = Hmi 'AddSymbol' $new -soft; if($r.error){ "not mapped: $s"; $bad++; continue } }
      if((Hmi "$plc.$s" -soft).error){ "mapped, but no value: $s"; $bad++ } }
    if(@($j.history.PSObject.Properties).Count){
      $h = @{}; foreach($p in $j.history.PSObject.Properties){ $h["$plc.$($p.Name)"] = $p.Value }
      [void](Hmi 'TcHmiSqliteHistorize.Config::historizedSymbolList' $h) }
    "$(@($j.symbols).Count) symbols, $bad bad, $(@($j.history.PSObject.Properties).Count) with history"
    $script:srv.Dispose(); if($bad){ exit 1 } }
  'shot' {
    $exe = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Google\Chrome\Application\chrome.exe") | ? { Test-Path $_ } | select -First 1
    $dbg = 9333; $prof = "$env:TEMP\hmi-shot-$PID"
    $args_ = "--headless=new --no-first-run --disable-gpu --remote-allow-origins=* --remote-debugging-port=$dbg --user-data-dir=`"$prof`" --window-size=$B,$C about:blank"
    if([Security.Principal.WindowsIdentity]::GetCurrent().IsSystem){ throw 'Edge does not start for SYSTEM: run this in the desktop session' }
    $si = New-Object Diagnostics.ProcessStartInfo $exe, $args_; $si.UseShellExecute = $true; $si.WindowStyle = 'Hidden'
    $p = [Diagnostics.Process]::Start($si)
    try {
      $tab = $null; $end = (Get-Date).AddSeconds(20)
      while(-not $tab -and (Get-Date) -lt $end){ try { $tab = @(Invoke-RestMethod "http://${me}:$dbg/json" -TimeoutSec 3 | % { $_ } | ? { $_.type -eq 'page' -and $_.url -eq 'about:blank' })[0] } catch { Start-Sleep -Milliseconds 300 } }
      if(-not $tab){ throw 'the browser did not start' }
      $w = WsOpen $tab.webSocketDebuggerUrl ''; $script:cd = 0; $script:log = @()
      function Cdp([string]$m, $q = @{}){
        $script:cd++; $n = $script:cd; WsPut $w (@{ id = $n; method = $m; params = $q } | ConvertTo-Json -Depth 10 -Compress)
        while($true){ $r = WsGet $w | ConvertFrom-Json
          if($r.method -eq 'Runtime.exceptionThrown'){ $script:log += 'page error: ' + $r.params.exceptionDetails.exception.description }
          if($r.method -eq 'Runtime.consoleAPICalled' -and $r.params.type -eq 'error'){ $script:log += 'console: ' + ((@($r.params.args) | % { "$($_.value)$($_.description)" }) -join ' ') }
          if($r.id -eq $n){ if($r.error){ throw "$m : $($r.error.message)" }; return $r.result } } }
      function Js([string]$x){ $r = Cdp 'Runtime.evaluate' @{ expression = $x; awaitPromise = $true; returnByValue = $true }
        if($r.exceptionDetails){ throw 'page: ' + $r.exceptionDetails.exception.description }; $r.result.value }
      [void](Cdp 'Page.enable'); [void](Cdp 'Runtime.enable')
      [void](Cdp 'Emulation.setDeviceMetricsOverride' @{ width = [int]$B; height = [int]$C; deviceScaleFactor = 1; mobile = $false })
      # the live view waits for the designer for ever unless it is told that it is not in it
      [void](Cdp 'Page.addScriptToEvaluateOnNewDocument' @{ source = "Object.defineProperty(window,'TCHMI_ENGINEERING',{get:()=>false,set:()=>{}});" })
      # a build writes liveview_<id>.html into the project; the one this server knows belongs to the open project
      $url = $null
      foreach($f in @(Get-ChildItem "$(Split-Path $PSScriptRoot)\prj\*\HMI\liveview_*.html" | sort LastWriteTime -Descending)){
        try { [void](Invoke-WebRequest "http://${me}:$Port/$($f.Name)" -UseBasicParsing -TimeoutSec 5); $url = "http://${me}:$Port/$($f.Name)"; break } catch {} }
      if(-not $url){ throw "no page of the open project answers on port $Port" }
      [void](Cdp 'Page.navigate' @{ url = $url })
      $end = (Get-Date).AddSeconds(30); $ok = $false
      while(-not $ok -and (Get-Date) -lt $end){ Start-Sleep -Milliseconds 500; $ok = Js "!!(window.TcHmi && TcHmi.View && TcHmi.View.get && TcHmi.View.get())" }
      if($ok){ Start-Sleep ([int]$D) } else { "THE PAGE DID NOT START: " + (Js "location.href + ' | ' + document.title + ' | ' + (document.body ? document.body.innerText.slice(0,300) : '')") }
      function Shot([string]$to){ [IO.File]::WriteAllBytes($to, [Convert]::FromBase64String((Cdp 'Page.captureScreenshot' @{ format = 'png' }).data)) }
      $bad = 0
      if($E -and $ok){ foreach($l in @(Get-Content $E -Encoding UTF8 | ? { $_.Trim() -and $_ -notlike '#*' })){
        $v, $x = $l.Trim() -split '\s+', 2
        switch($v){
          'wait' { Start-Sleep -Milliseconds ([int](1000 * [double]$x)) }
          'js' { "$(Js $x)" }
          'text' { "${x}: " + (Js "TcHmi.Controls.get('$x').getText()") }
          'shot' { Shot (Join-Path (Split-Path $A) (Split-Path $x -Leaf)); "shot $x" }
          'click' {
            $q = Js "(()=>{const c=document.getElementById('$x');if(!c)return 'no control';const r=c.getBoundingClientRect(),a=r.left+r.width/2,b=r.top+r.height/2,t=document.elementFromPoint(a,b);return c.contains(t)?a+' '+b:'covered by '+(t?t.id||t.className:'nothing')})()"
            if($q -notmatch '^[\d.]+ [\d.]+$'){ "FAIL click ${x}: $q"; $bad++ } else {
              $px, $py = $q -split ' ' | % { [double]$_ }
              foreach($ev in 'mouseMoved', 'mousePressed', 'mouseReleased'){ [void](Cdp 'Input.dispatchMouseEvent' @{ type = $ev; x = $px; y = $py; button = $(if($ev -eq 'mouseMoved'){ 'none' } else { 'left' }); clickCount = 1 }); Start-Sleep -Milliseconds 120 }
              "clicked $x" } }
          'type' { [void](Js "document.activeElement && document.activeElement.select && document.activeElement.select()"); [void](Cdp 'Input.insertText' @{ text = $x })
            foreach($ev in 'keyDown', 'keyUp'){ [void](Cdp 'Input.dispatchKeyEvent' @{ type = $ev; key = 'Enter'; code = 'Enter'; windowsVirtualKeyCode = 13; text = $(if($ev -eq 'keyDown'){ "`r" } else { '' }) }) }; "typed $x" }
          'until' { $s, $j = $x -split '\s+', 2; $t0 = Get-Date; $y = $false
            while(-not $y -and ((Get-Date) - $t0).TotalSeconds -lt [double]$s){ $y = [bool](Js "!!($j)"); if(-not $y){ Start-Sleep -Milliseconds 150 } }
            if($y){ 'ok after {0:N1} s: {1}' -f ((Get-Date) - $t0).TotalSeconds, $j } else { "FAIL not true within $s s: $j"; $bad++ } }
          default { "FAIL unknown step: $l"; $bad++ } } } }
      Shot $A
      if(@($script:log).Count){ $bad++ }
      $script:log | % { $_ -replace '\[\d{4}-[^\]]*\]', '' } | select -Unique -First 8
      try { [void](Cdp 'Browser.close') } catch {}
      if(-not $ok -or $bad){ exit 1 }; 'PAGE OK'
    } finally { Start-Sleep 1; Get-CimInstance Win32_Process -Filter "Name='$(Split-Path $exe -Leaf)'" | ? { $_.CommandLine -like "*hmi-shot-$PID*" } | % { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
      Remove-Item $prof -Recurse -Force -ErrorAction SilentlyContinue } }
  default { "hmi.ps1 map | shot"; exit 2 }
}
