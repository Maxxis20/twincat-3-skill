# host.ps1 - a PowerShell process that stays alive in the desktop session, holds one XAE Shell and runs the command
# files it is given (tc.sh starts it). What is proven: reference/findings.md.
# In a command: $dte, $sln, $sm (ITcSysManager), $plc and $iec (the PLC project's two tree items), functions Tc* below.
# Commands: <work>\host\cmd\<id>.ps1 -> <id>.out, then <id>.done (exit code). Variables set with $global: stay.
# For Windows PowerShell 5.1 started with -Sta: the shell's COM interface needs an STA thread.
param([string]$Work = 'C:\agentwork\tc', [string]$Mode = 'ui', [string]$ProgId = 'TcXaeShell.DTE.17.0')
$ErrorActionPreference = 'Stop'
$h = "$Work\host"; $cmd = "$h\cmd"
New-Item -ItemType Directory -Force $cmd | Out-Null
Remove-Item "$cmd\*", "$h\host.ready", "$h\host.failed" -ErrorAction SilentlyContinue
function Log($m){ Add-Content "$h\host.log" ((Get-Date -Format 'HH:mm:ss') + ' ' + $m) }
function err($e){ $x = $e.Exception; while($x){ 'ERROR ' + $x.GetType().Name + ': ' + $x.Message; $x = $x.InnerException } }
Set-Content "$h\host.log" ((Get-Date -Format 'HH:mm:ss') + " start pid $PID")
Set-Content "$h\host.pid" $PID
try {
  if([Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA'){ throw 'the host must run in an STA thread' }
  # A busy shell rejects calls: ask again. A dialog on its screen rejects every call: give up after two minutes.
  Add-Type @'
using System; using System.Runtime.InteropServices;
[ComImport, Guid("00000016-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IOleMessageFilter {
  [PreserveSig] int HandleInComingCall(int type, IntPtr caller, int tick, IntPtr info);
  [PreserveSig] int RetryRejectedCall(IntPtr callee, int tick, int rejectType);
  [PreserveSig] int MessagePending(IntPtr callee, int tick, int pendingType);
}
public class TcFilter : IOleMessageFilter {
  [DllImport("Ole32.dll")] static extern int CoRegisterMessageFilter(IOleMessageFilter n, out IOleMessageFilter o);
  static TcFilter keep;
  public static int GiveUpMs = 120000;
  public static int Register(){ IOleMessageFilter o; keep = new TcFilter(); return CoRegisterMessageFilter(keep, out o); }
  int IOleMessageFilter.HandleInComingCall(int a, IntPtr b, int c, IntPtr d){ return 0; }
  int IOleMessageFilter.RetryRejectedCall(IntPtr a, int tick, int reject){ return (reject == 2 && tick < GiveUpMs) ? 99 : -1; }
  int IOleMessageFilter.MessagePending(IntPtr a, int b, int c){ return 2; }
}
'@
  if([TcFilter]::Register() -ne 0){ throw 'the message filter was not accepted' }
  try { $global:dte = [Runtime.InteropServices.Marshal]::GetActiveObject($ProgId); Log 'attached to the running shell' }
  catch { $global:dte = New-Object -ComObject $ProgId; Log 'started a shell' }
  $dte.SuppressUI = $true
  $dte.UserControl = $true                                   # the shell stays open when this process ends
  $dte.MainWindow.Visible = ($Mode -eq 'ui')
  $dte.GetObject('TcAutomationSettings').SilentMode = $true

  # TcAttach: $sln, $sm, $plc, $iec of the open solution
  function TcAttach {
    $global:sln = $dte.Solution
    if(-not $sln.IsOpen){ throw 'no solution is open' }
    $global:prj = $null                                      # an operator page project may come first in the list
    for($i = 1; $i -le $sln.Projects.Count; $i++){ $q = $sln.Projects.Item($i); if("$($q.FullName)" -like '*.tsproj'){ $global:prj = $q; break } }
    if(-not $prj){ throw 'no TwinCAT project in the solution' }
    $global:sm = $prj.Object; $global:plc = $null; $global:iec = $null
    $p = $sm.LookupTreeItem('TIPC')
    if($p.ChildCount -gt 0){
      $global:plc = $p.Child(1); $global:iec = $sm.LookupTreeItem("TIPC^$($plc.Name)^$($plc.Name) Project") }
    "solution $($sln.FullName), PLC $(if($plc){ $plc.Name } else { 'none' })" }
  function TcOpen([string]$file){
    $dte.Solution.Open($file); $end = (Get-Date).AddSeconds(60)
    while($true){ try { return TcAttach } catch { if((Get-Date) -gt $end){ throw }; Start-Sleep 1 } } }
  # TcNew <folder> <name>: a new solution with one TwinCAT project and one PLC project; the folder must not exist yet
  function TcNew([string]$dir, [string]$name){
    if(Test-Path $dir){ throw "$dir exists: choose another name" }
    $tpl = 'C:\Program Files (x86)\Beckhoff\TwinCAT\3.1\Components\Base\PrjTemplate\TwinCAT Project.tsproj'
    if(-not (Test-Path $tpl)){ throw "project template not found: $tpl" }
    New-Item -ItemType Directory $dir | Out-Null
    $s = $dte.Solution; $s.Create($dir, $name)
    [void]$s.AddFromTemplate($tpl, "$dir\$name", $name); $s.SaveAs("$dir\$name.sln")
    [void]$s.Projects.Item(1).Object.LookupTreeItem('TIPC').CreateChild('PLC1', 0, '', 'Standard PLC Template')
    TcAttach }
  # TcTree [item]: every item below, with its type. Type 0 = a file the shell could not read (it does not say so itself)
  function TcTree($item = $iec, [int]$level = 0){
    for($i = 1; $i -le $item.ChildCount; $i++){ $c = $item.Child($i)
      [pscustomobject]@{ Path = $c.PathName; Name = $c.Name; Type = $c.ItemType; Sub = $c.ItemSubType; Level = $level }
      TcTree $c ($level + 1) } }
  # unreadable objects, and tasks that call no program: a build passes with both
  function TcNoBad {
    $a = @(TcTree); $b = @($a | ? { $_.Type -eq 0 }); if($b.Count){ throw ('unreadable objects: ' + (($b | % Path) -join ', ')) }
    foreach($k in @($a | ? { $_.Type -eq 621 })){ if($sm.LookupTreeItem($k.Path).ChildCount -eq 0){ throw "the task $($k.Name) calls no program" } } }
  # TcImport <files>: .TcDUT, .TcGVL, .TcPOU. An object of the same name is replaced where it is; a new one goes to the
  # standard folder of its kind. Only program units, data types, lists and interfaces count: a task holds an item with the
  # name of the program it calls, and deleting that one would leave a program that never runs.
  function TcImport([string[]]$files){
    $kinds = 602, 603, 604, 605, 606, 607, 615, 618, 623
    foreach($f in $files){
      $n = [IO.Path]::GetFileNameWithoutExtension($f); $to = $iec; $tree = @(TcTree)
      $dir = @{ '.TcPOU' = 'POUs'; '.TcGVL' = 'GVLs'; '.TcDUT' = 'DUTs' }[[IO.Path]::GetExtension($f)]
      $o = @($tree | ? { $_.Level -eq 0 -and $_.Type -eq 601 -and $_.Name -eq $dir }); if($o.Count){ $to = $sm.LookupTreeItem($o[0].Path) }
      $o = @($tree | ? { $_.Name -eq $n -and $kinds -contains $_.Type }); $what = 'imported'
      if($o.Count -gt 1){ throw "$n is in the project more than once: " + (($o | % Path) -join ', ') }
      if($o.Count){ $to = $sm.LookupTreeItem($o[0].Path.Substring(0, $o[0].Path.LastIndexOf('^'))); $to.DeleteChild($n); $what = 'replaced' }
      [void]$to.CreateChild($null, 58, $null, $f)
      if(-not (TcTree | ? { $_.Name -eq $n -and $kinds -contains $_.Type })){ throw "$f is not in the project, or was not readable" }
      "$what $n in $($to.Name)" }
    TcNoBad }
  # TcPlcOpen <xml> [option]: PLCopenXML. 1 = replace; one manual page has 1 and 2 (rename) swapped, so look at the list
  function TcPlcOpen([string]$file, [int]$option = 1){
    $old = @(TcTree | % Path); $iec.PlcOpenImport($file, $option, '', $true)
    'new objects: ' + ((TcTree | ? { $old -notcontains $_.Path } | % { "$($_.Name) (type $($_.Type))" }) -join ', ')
    TcNoBad }
  # the error list cannot be read from PowerShell directly: a small compiled helper
  $refs = @('envdte.dll', 'envdte80.dll', 'Microsoft.VisualStudio.Interop.dll' | % { "C:\Program Files\Beckhoff\TcXaeShell\Common7\IDE\PublicAssemblies\$_" } | ? { Test-Path $_ })
  if($refs.Count -eq 3){ try { $refs | % { [void][Reflection.Assembly]::LoadFrom($_) }; Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System.Collections.Generic;
public static class TcErr { public static string[] All(object dte){
  var r = new List<string>(); var it = ((EnvDTE80.DTE2)dte).ToolWindows.ErrorList.ErrorItems;
  for(int i = 1; i <= it.Count; i++){ var e = it.Item(i); r.Add(e.ErrorLevel + " | " + e.FileName + ":" + e.Line + " | " + e.Description); }
  return r.ToArray(); } }
'@ } catch { Log ('error list helper: ' + $_.Exception.Message) } } else { Log 'error list helper: envdte.dll not found' }
  function TcErrors { if(-not ('TcErr' -as [type])){ throw 'the error list helper is missing, see host.log' }; [TcErr]::All($dte) }
  # an error of the build; what the runtime reported (time stamp, 'sender' (port):), maybe long ago, stands in the same list and is only shown
  function IsBuildErr([string]$x){ $x -like 'vsBuildErrorLevelHigh*' -and $x -notmatch "^\w+ \| [^|]*\| \d[^|]* ms +\| '[^']*' \(\d+\):" }
  # TcBuild [platform]: check all objects, build, error list. The user-mode runtime takes 'TwinCAT OS (x64)'
  function TcBuild([string]$platform = 'TwinCAT OS (x64)'){
    TcNoBad
    try { $dte.ExecuteCommand('OtherContextMenus.ErrorList.Clear') } catch { Log 'the error list was not cleared' }
    $sm.ConfigurationManager.ActiveTargetPlatform = $platform
    $all = $iec.CheckAllObjects(); $c = @(if(-not $all){ Start-Sleep 1; TcErrors })   # objects nobody calls are checked only here,
    # and the build empties the list
    $sln.SolutionBuild.BuildProject("Release|$platform", $prj.FullName, $true)
    $failed = $sln.SolutionBuild.LastBuildInfo; $e = @(@($c) + @(TcErrors) | ? { $_ } | select -Unique); $e
    $n = @($e | ? { IsBuildErr $_ }).Count
    if(-not $all -or $failed -ne 0 -or $n){ throw "BUILD FAILED: all objects ok: $all, failed projects: $failed, errors: $n" }
    'BUILD OK' }
  # TwinCAT HMI. PowerShell cannot read the HMI project's object, compiled code can; the HMI library asks for an older envdte.
  $hmi = "${env:ProgramFiles(x86)}\Beckhoff\TwinCAT\Functions\TE2000-HMI-Engineering"
  $hmiDll = "$hmi\VisualStudio\TcXaeShell\TcHmiAutomation.dll"
  function TcHmiLib {
    if('TcHmiX' -as [type]){ return }
    if(-not (Test-Path $hmiDll)){ throw 'TwinCAT HMI engineering (TE2000) is not installed' }
    $l = @($refs) + $hmiDll; $l | % { [void][Reflection.Assembly]::LoadFrom($_) }
    Add-Type -TypeDefinition @'
using System; using System.Reflection;
public static class TcOldRef { public static void On(){ AppDomain.CurrentDomain.AssemblyResolve += (s, e) => {
  var n = new AssemblyName(e.Name).Name;
  foreach(var a in AppDomain.CurrentDomain.GetAssemblies()) if(string.Equals(a.GetName().Name, n, StringComparison.OrdinalIgnoreCase)) return a;
  return null; }; } }
'@
    [TcOldRef]::On()
    Add-Type -IgnoreWarnings -ReferencedAssemblies $l -TypeDefinition @'
using System; using TcHmiAutomation;
public static class TcHmiX {
  static EnvDTE.Project P(object dte){ var s = ((EnvDTE80.DTE2)dte).Solution;
    for(int i = 1; i <= s.Projects.Count; i++){ var p = s.Projects.Item(i); if((p.UniqueName ?? "").EndsWith(".hmiproj", StringComparison.OrdinalIgnoreCase)) return p; }
    return null; }
  static ITcHmiProject H(object dte){ return ((ITcHmiAutomation)((EnvDTE80.DTE2)dte).GetObject("Beckhoff.TcHmi.1.12")).GetHmiProject(P(dte)); }
  public static string File(object dte){ var p = P(dte); return p == null ? "" : p.FullName; }
  public static bool Ready(object dte){ return H(dte).IsReady(); }
  public static bool Pack(object dte, string source, string id, string version){ return H(dte).AddNuGetPackage(source, id, version); }
  public static bool Build(object dte, string config){ return H(dte).Build(config, true); }
  static bool Has(EnvDTE.ProjectItems l, string name){ foreach(EnvDTE.ProjectItem i in l) if(string.Equals(i.Name, name, StringComparison.OrdinalIgnoreCase)) return true; return false; }
  public static bool AddFile(object dte, string file){ var p = P(dte); if(Has(p.ProjectItems, System.IO.Path.GetFileName(file))) return false; p.ProjectItems.AddFromFile(file); return true; }
  public static void Remove(object dte){ ((EnvDTE80.DTE2)dte).Solution.Remove(P(dte)); }
}
'@ }
  function TcHmiDir { TcHmiLib; $f = [TcHmiX]::File($dte); if(-not $f){ throw 'no HMI project in the solution' }; Split-Path $f }
  # TcHmiNew [folder]: the HMI project <solution>\HMI, or <folder>\<name of the solution>\HMI, if there is none yet. Its server settings hold a private key: never copy them out
  function TcHmiNew([string]$root){
    TcHmiLib; if([TcHmiX]::File($dte)){ return "HMI project: $(TcHmiDir)" }
    $d = Split-Path $dte.Solution.FullName; if($root){ $d = Join-Path $root ([IO.Path]::GetFileNameWithoutExtension($dte.Solution.FullName)); [void](New-Item -ItemType Directory -Force $d) }
    $d = Join-Path $d 'HMI'; if(Test-Path $d){ throw "$d exists, but is not in the solution" }
    [void]$dte.Solution.AddFromTemplate("$hmi\Templates\ProjectTemplates\TcXaeShell\StarterPrj_PackagesConfig\StarterPrj.vstemplate", $d, 'HMI', $false)
    $end = (Get-Date).AddSeconds(90); while(-not [TcHmiX]::Ready($dte)){ if((Get-Date) -gt $end){ throw 'the HMI project did not get ready' }; Start-Sleep 1 }
    $dte.ExecuteCommand('File.SaveAll'); "new HMI project: $(TcHmiDir)" }
  # TcHmiPack <id>: a package from the offline folder of the installation, e.g. the history that a trend needs
  function TcHmiPack([string]$id){
    if(Select-String -Path "$(TcHmiDir)\packages.config" -SimpleMatch "`"$id`"" -Quiet){ return "$id is there" }
    $src = "$env:ProgramData\Beckhoff\NuGetPackages"; $f = @(Get-ChildItem $src -Filter "$id.*.nupkg" | ? { $_.Name -match ('^' + [regex]::Escape($id) + '\.\d') } | sort LastWriteTime | select -Last 1)
    if(-not $f.Count){ throw "no package $id in $src" }
    $v = $f[0].BaseName.Substring($id.Length + 1); if(-not [TcHmiX]::Pack($dte, $src, $id, $v)){ throw "package $id $v was refused" }
    Start-Sleep 4; "added $id $v" }
  # TcHmiFiles <folder>: its pages and user controls into the HMI project; page values (symbols.json, locals) into its settings
  function TcHmiFiles([string]$from){
    $to = TcHmiDir; Get-ChildItem $from -File | ? { $_.Name -ne 'symbols.json' } | % { Copy-Item $_.FullName $to -Force }
    Get-ChildItem $from -File | ? { $_.Name -match '\.(usercontrol|view)$' } | % { if([TcHmiX]::AddFile($dte, "$to\$($_.Name)")){ "added $($_.Name)" } }
    $dte.ExecuteCommand('File.SaveAll')
    $want = (Get-Content "$from\symbols.json" -Raw | ConvertFrom-Json).locals; $f = "$to\Properties\tchmiconfig.json"
    $c = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json; $new = 0
    foreach($p in @($want.PSObject.Properties)){ if($p -and "$($c.symbols.internal.($p.Name) | ConvertTo-Json -Compress)" -ne "$($p.Value | ConvertTo-Json -Compress)"){
      $c.symbols.internal | Add-Member $p.Name $p.Value -Force; $new++ } }
    foreach($k in @(@('usercontrol', 'userControls'), @('view', 'views'))){ foreach($x in Get-ChildItem $from -Filter "*.$($k[0])"){ if(-not (@($c.($k[1])) | ? { $_.url -eq $x.Name })){
      $o = @{ url = $x.Name }; if($k[0] -eq 'view'){ $o += @{ preload = $false; keepAlive = $false; preloadBindings = $false } }
      $c.($k[1]) = @(@($c.($k[1])) + [pscustomobject]$o | ? { $_ }); $new++ } } }
    if($new){ $file = $dte.Solution.FullName; $dte.Solution.Close($true)     # the settings change only while the solution is closed
      [IO.File]::WriteAllText($f, ($c | ConvertTo-Json -Depth 60), (New-Object Text.UTF8Encoding $false)); [void](TcOpen $file)
      $end = (Get-Date).AddSeconds(90); while(-not [TcHmiX]::Ready($dte)){ if((Get-Date) -gt $end){ throw 'the HMI project did not get ready' }; Start-Sleep 1 }
      "$new settings written, solution opened again" } }
  function TcHmiBuild {
    try { $dte.ExecuteCommand('OtherContextMenus.ErrorList.Clear') } catch {}
    TcHmiLib; $ok = [TcHmiX]::Build($dte, 'Release'); Start-Sleep 1
    $e = @(TcErrors | ? { $_ -match '^vsBuildErrorLevel(High|Medium)' }); $e
    if(-not $ok -or @($e | ? { IsBuildErr $_ }).Count){ throw 'HMI BUILD FAILED' }
    'HMI BUILD OK' }
  # TcLoad <AMS NetId>: activate on that runtime, restart it, log in with download (4 + 256 silent), start
  function TcLoad([string]$netid){
    if($netid -notmatch '^(\d{1,3}\.){5}\d{1,3}$'){ throw 'the AMS NetId of the runtime is needed' }
    $sm.SetTargetNetId($netid); $plc.BootProjectAutostart = $true; $plc.GenerateBootProject($true)
    $sm.ActivateConfiguration(); $sm.StartRestartTwinCAT(); Start-Sleep 8
    $iec.Login(260); if(-not $iec.IsLoggedIn){ throw 'login failed' }
    $iec.Start(); Start-Sleep 1; $s = $iec.OnlineApplicationState; $iec.Logoff()
    if($s -ne 1){ throw "the PLC does not run, state $s" }
    'PLC in run' }
  # TcCycle <ms>: the cycle time of the PLC's task
  function TcCycle([double]$ms){
    $t = $sm.LookupTreeItem('TIRT^PlcTask'); $t.ConsumeXml("<TreeItem><TaskDef><CycleTime>$([int]($ms * 10000))</CycleTime></TaskDef></TreeItem>")
    "PlcTask: $(([int]([xml]$t.ProduceXml()).TreeItem.TaskDef.CycleTime) / 10000) ms" }
  # TcLibSave <title> <version> <company>: the open PLC project as a library file, installed in this machine's repository.
  # The template's program and task go first: a library has none. With a program in them nothing is touched.
  function TcLibSave([string]$title, [string]$version, [string]$company){
    $t = @(TcTree); $kinds = 602, 603, 604, 605, 606, 607
    foreach($m in @($t | ? { $_.Name -eq 'MAIN' -and $kinds -contains $_.Type })){
      $x = $sm.LookupTreeItem($m.Path); $used = 'it is not structured text'
      try { $used = "$($x.ImplementationText)".Trim(); $d = ("$($x.DeclarationText)" -replace '(?s)\(\*.*?\*\)|//[^\r\n]*', '' -replace '\s+', ' ').Trim()
        if($d -notmatch '^PROGRAM MAIN( VAR END_VAR)*$'){ $used = $d } } catch {}
      if($used){ throw 'MAIN has a program in it, and lib-save removes MAIN and PlcTask: nothing was changed. Make the library in a project of its own (tc.sh new)' } }
    foreach($k in @($t | ? { $_.Type -eq 621 -and $_.Name -eq 'PlcTask' })){ $x = $sm.LookupTreeItem($k.Path)
      for($i = 1; $i -le $x.ChildCount; $i++){ if($x.Child($i).Name -ne 'MAIN'){ throw "PlcTask calls $($x.Child($i).Name), and lib-save removes MAIN and PlcTask: nothing was changed. Make the library in a project of its own (tc.sh new)" } } }
    foreach($n in 'PlcTask', 'MAIN'){ $o = @(TcTree | ? { $_.Name -eq $n -and $_.Level -le 1 })
      if($o.Count){ $sm.LookupTreeItem($o[0].Path.Substring(0, $o[0].Path.LastIndexOf('^'))).DeleteChild($n) } }
    TcNoBad
    $iec.ConsumeXml("<TreeItem><IECProjectDef><ProjectInfo><Company>$company</Company><Title>$title</Title><Version>$version</Version><DefaultNamespace>$title</DefaultNamespace></ProjectInfo></IECProjectDef></TreeItem>")
    try { $dte.ExecuteCommand('OtherContextMenus.ErrorList.Clear') } catch { Log 'the error list was not cleared' }
    if(-not $iec.CheckAllObjects()){ Start-Sleep 1; TcErrors; throw 'the library has errors: not saved' }
    $f = Join-Path (Split-Path $sln.FullName) "$title-$version.library"; $dte.ExecuteCommand('File.SaveAll')
    if(Test-Path $f){ Move-Item $f "$f.old" -Force; "the file was there: kept as $f.old" }   # SaveAsLibrary refuses a file that exists
    $iec.SaveAsLibrary($f, $true); if(-not (Test-Path $f)){ throw "no library file $f" }; "saved and installed $f" }
  # TcLibUse <title> <version> <company>: reference that library; an older reference of the same title goes
  function TcLibUse([string]$title, [string]$version, [string]$company){
    $r = $sm.LookupTreeItem("$($iec.PathName)^References")
    for($i = $r.ChildCount; $i -ge 1; $i--){ if($r.Child($i).Name -match "^$title\b"){ $r.Child($i).Name + ' removed'; $iec.RemoveReference($r.Child($i).Name) } }
    $iec.AddLibrary($title, $version, $company); $iec.LookupChild('References').ChildCount.ToString() + ' references' }
  Log ('ready, ' + $dte.Name + ' ' + $dte.Version); Set-Content "$h\host.ready" 'ready'
} catch { Log ((err $_) -join ' | '); Set-Content "$h\host.failed" ((err $_) -join "`r`n"); exit 1 }
while($true){
  $f = Get-ChildItem $cmd -Filter '*.ps1' | sort Name | select -First 1
  if(-not $f){ Start-Sleep -Milliseconds 200; continue }
  $id = $f.BaseName
  if($id -eq 'stop'){
    Remove-Item $f.FullName, "$h\host.ready", "$h\host.pid" -ErrorAction SilentlyContinue; Log 'stopped'; break }
  $job = "$cmd\$id.run.ps1x"                                 # claimed by renaming: a repeated delivery runs once
  try { Rename-Item $f.FullName "$id.run.ps1x" } catch { continue }
  Log "run $id"
  [Threading.Thread]::CurrentThread.CurrentCulture = [Globalization.CultureInfo]::InvariantCulture
  Copy-Item $job "$h\last.ps1" -Force; $global:rc = 0
  $out = . { try { . "$h\last.ps1" } catch { $global:rc = 1; err $_ } } 2>&1 | Out-String -Width 250
  [IO.File]::WriteAllText("$cmd\$id.out", [string]$out, (New-Object Text.UTF8Encoding $false))
  Remove-Item $job; Set-Content "$cmd\$id.done" $rc
}
