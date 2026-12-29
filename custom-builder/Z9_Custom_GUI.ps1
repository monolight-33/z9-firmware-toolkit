# Z9 功能自选打包工具 (C5.32) - WinForms GUI
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$ErrorActionPreference = 'Stop'
$script:Root = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $script:Root 'tools\z9custom.ps1')

$script:OfficialPath = ''
$script:OfficialOk = $false
$script:Syncing = $false
$script:FeatureRows = @()

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Z9 功能自选打包工具 · C5.32'
$form.ClientSize = New-Object System.Drawing.Size(960, 880)
$form.StartPosition = 'CenterScreen'
$form.BackColor = [System.Drawing.Color]::FromArgb(243,244,246)
$form.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
$form.MinimumSize = New-Object System.Drawing.Size(976, 956)
$form.AllowDrop = $true

$titleFont = New-Object System.Drawing.Font('Microsoft YaHei UI', 18, [System.Drawing.FontStyle]::Bold)
$h2Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10, [System.Drawing.FontStyle]::Bold)
$boldFont = New-Object System.Drawing.Font('Microsoft YaHei UI', 10, [System.Drawing.FontStyle]::Bold)
$smallFont = New-Object System.Drawing.Font('Microsoft YaHei UI', 8.5)
$descFont = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
$warnFont = New-Object System.Drawing.Font('Microsoft YaHei UI', 9, [System.Drawing.FontStyle]::Bold)

$dark = [System.Drawing.Color]::FromArgb(31,41,55)
$gray = [System.Drawing.Color]::FromArgb(75,85,99)
$lightGray = [System.Drawing.Color]::FromArgb(120,128,140)
$green = [System.Drawing.Color]::FromArgb(22,130,70)
$orange = [System.Drawing.Color]::FromArgb(180,83,9)
$red = [System.Drawing.Color]::FromArgb(190,30,45)
$borderColor = [System.Drawing.Color]::FromArgb(215,220,228)

function New-Panel($x,$y,$w,$h) {
  $p = New-Object System.Windows.Forms.Panel
  $p.Location = New-Object System.Drawing.Point($x,$y)
  $p.Size = New-Object System.Drawing.Size($w,$h)
  $p.BackColor = [System.Drawing.Color]::White
  $p.BorderStyle = 'FixedSingle'
  return $p
}
function New-Label($text,$font,$color,$x,$y,$w,$h=20,$multiline=$false) {
  $l = New-Object System.Windows.Forms.Label
  $l.Text = $text; $l.Font = $font; $l.ForeColor = $color
  $l.Location = New-Object System.Drawing.Point($x,$y)
  $l.Size = New-Object System.Drawing.Size($w,$h)
  $l.AutoSize = $false
  if ($multiline) { $l.UseCompatibleTextRendering = $true }
  return $l
}

# Header
$accent = New-Object System.Windows.Forms.Panel
$accent.Location = New-Object System.Drawing.Point(18,18); $accent.Size = New-Object System.Drawing.Size(6,62); $accent.BackColor = [System.Drawing.Color]::FromArgb(255,200,0)
$form.Controls.Add($accent)
$lblTitle = New-Label 'Z9 功能自选打包工具' $titleFont $dark 32 10 600 38
$form.Controls.Add($lblTitle)
$lblSub = New-Label '官方 Nikon Z9 C5.32（Z_9_0532.bin）差异补丁工具 · 输出仍为 5.32 · 完整便携包内置 official 固件，补丁版需自备' $smallFont $gray 34 50 900 20
$form.Controls.Add($lblSub)

# Section 1
$p1 = New-Panel 18 86 924 96
$form.Controls.Add($p1)
$p1.Controls.Add((New-Label '1  官方固件 C5.32（可选 official\\Z_9_0532.bin 或自行选择）' $h2Font $dark 14 8 360 22))
$tbOfficial = New-Object System.Windows.Forms.TextBox
$tbOfficial.Location = New-Object System.Drawing.Point(14,34); $tbOfficial.Size = New-Object System.Drawing.Size(720,26)
$tbOfficial.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
$p1.Controls.Add($tbOfficial)
$btnPick = New-Object System.Windows.Forms.Button
$btnPick.Text = '选择原厂固件...'; $btnPick.Location = New-Object System.Drawing.Point(744,32); $btnPick.Size = New-Object System.Drawing.Size(164,30)
$p1.Controls.Add($btnPick)
$lblOfficialStatus = New-Label '等待官方 Z_9_0532.bin（101,846,611 字节，自动校验 SHA-256；支持拖入窗口）' $smallFont $lightGray 14 64 890 22
$p1.Controls.Add($lblOfficialStatus)

# Section 2
$p2 = New-Panel 18 190 924 524
$form.Controls.Add($p2)
$p2.Controls.Add((New-Label '2  选择要打包的功能（勾选才写入，未勾选不写入）' $h2Font $dark 14 8 520 22))
$btnDefault = New-Object System.Windows.Forms.Button
$btnDefault.Text = '恢复默认（常规全选）'; $btnDefault.Location = New-Object System.Drawing.Point(730,4); $btnDefault.Size = New-Object System.Drawing.Size(176,26)
$btnDefault.Font = $smallFont
$p2.Controls.Add($btnDefault)
$lblHint = New-Label '默认 = FINAL40_OGTEST 等价（Open Gate 修复 + H.265/ProRes + Log + AF + 预拍）；HN35/HN48 为实验项，默认不选。' $smallFont $gray 14 32 890 20
$p2.Controls.Add($lblHint)
$featPanel = New-Object System.Windows.Forms.Panel
$featPanel.Location = New-Object System.Drawing.Point(14,56); $featPanel.Size = New-Object System.Drawing.Size(896,458)
$featPanel.BackColor = [System.Drawing.Color]::White; $featPanel.BorderStyle = 'FixedSingle'; $featPanel.AutoScroll = $true
$p2.Controls.Add($featPanel)

function Add-FeatureRow($key,$title,$descList,$defaultChecked,$cbStore) {
  $y = $script:RowY
  $cb = New-Object System.Windows.Forms.CheckBox
  $cb.Text = $title; $cb.Font = $boldFont; $cb.ForeColor = $dark; $cb.AutoSize = $true
  $cb.Location = New-Object System.Drawing.Point(8, $y)
  $cb.Checked = $defaultChecked
  $featPanel.Controls.Add($cb)
  $script:RowY += 26
  foreach ($item in $descList) {
    $text = $item.t; $color = $item.c; $font = $descFont
    if ($item.b) { $font = $warnFont }
    $lbl = New-Object System.Windows.Forms.Label
    $lbl.Text = $text; $lbl.Font = $font; $lbl.ForeColor = $color
    $lbl.AutoSize = $false
    $lbl.Location = New-Object System.Drawing.Point(28, $script:RowY)
    $w = 848
    $h = [System.Windows.Forms.TextRenderer]::MeasureText($text, $font, (New-Object System.Drawing.Size($w, 0)), [System.Windows.Forms.TextFormatFlags]::WordBreak).Height + 2
    $lbl.Size = New-Object System.Drawing.Size($w, $h)
    $featPanel.Controls.Add($lbl)
    $script:RowY += $h + 2
  }
  $script:RowY += 5
  $cb.Tag = $key
  $script:FeatureRows += [pscustomobject]@{ Key=$key; CheckBox=$cb }
  return $cb
}

$script:RowY = 8
$cbOG = Add-FeatureRow 'og' 'Open Gate N-RAW 3:2（8.3K 8256×5504 30/25/24p · 4.1K 3:2）' @(
  @{t='包含 8.3K 3:2 菜单行与摘要、选择保持修复，以及 4.1K 3:2 N-RAW / ProRes RAW 行。'; c=$gray},
  @{t='qemu 已验证：选 [FX] 8256×5504 30p 退出重进仍高亮；真机实际录制文件尚未验证。'; c=$orange; b=$true}
) $true
$cbVideo = Add-FeatureRow 'video' 'H.265 五档压缩比 + ProRes 422 LT / Proxy 菜单行' @(
  @{t='H.265 压缩比：100% / 60% / 45% / 30% / 20%；真机 8K30 10-bit 实测 60% ≈ 225.41 Mbps、20% ≈ 77.70 Mbps。'; c=$gray},
  @{t='ProRes 422 LT / Proxy 只新增菜单行、封装标签与当前行高亮；真机码率仍约 910 Mbps（Z9 原厂没有 Z8 式编码器档位入口）。'; c=$orange}
) $true
$cbLog = Add-FeatureRow 'log' 'Log 三档（N-Log / S-Log3 / Log3G10）' @(
  @{t='N-Log 透传 / S-Log3 + S-Gamut3.Cine / Log3G10 + REDWideGamutRGB；仅当次开机有效，重启需重选。'; c=$gray},
  @{t='警告：Log 写回（持久化）会导致无法回放视频！本工具不启用 Log 写回，请勿改回持久化。'; c=$red; b=$true}
) $true
$cbAF = Add-FeatureRow 'af' '五类 AF 优化模型（人 / 动物 / 鸟 / 车 / 飞机）' @(
  @{t='替换五类 PCNNP 检测模型与 Animal / Vehicle QDATA V2；真机五类主体均能识别出框（5/5），未做原厂 vs 优化逐类量化 A/B。'; c=$gray}
) $true
$cbPrecap = Add-FeatureRow 'precap' 'C15 / C30 RAW 预拍摄（HE / HE★）' @(
  @{t='在 v3 底座上加预拍与 B3 修复；Z9 没有“不压缩 RAW”，选“无损压缩”也会按 HE★ 编码。'; c=$gray},
  @{t='底座 v3 真机验证过；勾选 HN35 时会自动启用本项。'; c=$gray}
) $true
$cbHn35 = Add-FeatureRow 'hn35' 'HN35 缓冲满继续拍（实验 · 需预拍）' @(
  @{t='缓存满后按卡速继续拍到松手；未在真机验证，风险高，可能影响连拍/写卡稳定性；勾选时自动启用预拍。'; c=$orange; b=$true}
) $false
$cbHn48 = Add-FeatureRow 'hn48' 'HN48 Detection 60/s 门控（实验）' @(
  @{t='检测从每 4 帧取 1 帧改为每 2 帧取 1 帧（30/s→60/s），2 秒超时/计数回退回原厂；仅离线/静态验证，未上机，AF/发热/稳定性未知。'; c=$orange; b=$true}
) $false

# Section 3
$p3 = New-Panel 18 722 924 100
$form.Controls.Add($p3)
$p3.Controls.Add((New-Label '3  输出并生成（文件名固定 Z_9_0532.bin，版本 5.32）' $h2Font $dark 14 8 560 22))
$tbOut = New-Object System.Windows.Forms.TextBox
$tbOut.Location = New-Object System.Drawing.Point(14,36); $tbOut.Size = New-Object System.Drawing.Size(690,26)
$tbOut.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 9)
$tbOut.Text = (Join-Path $script:Root 'out')
$p3.Controls.Add($tbOut)
$btnOut = New-Object System.Windows.Forms.Button
$btnOut.Text = '选择输出文件夹...'; $btnOut.Location = New-Object System.Drawing.Point(712,34); $btnOut.Size = New-Object System.Drawing.Size(152,30)
$p3.Controls.Add($btnOut)
$btnOpen = New-Object System.Windows.Forms.Button
$btnOpen.Text = '打开输出文件夹'; $btnOpen.Location = New-Object System.Drawing.Point(14,64); $btnOpen.Size = New-Object System.Drawing.Size(150,28)
$btnOpen.Enabled = $false; $btnOpen.Font = $smallFont
$p3.Controls.Add($btnOpen)
$btnBuild = New-Object System.Windows.Forms.Button
$btnBuild.Text = '生成并校验'; $btnBuild.Location = New-Object System.Drawing.Point(760,62); $btnBuild.Size = New-Object System.Drawing.Size(150,34)
$btnBuild.BackColor = $green; $btnBuild.ForeColor = [System.Drawing.Color]::White; $btnBuild.FlatStyle = 'Flat'
$btnBuild.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 11, [System.Drawing.FontStyle]::Bold)
$btnBuild.Enabled = $false
$p3.Controls.Add($btnBuild)
$lblResult = New-Label '请选择官方 C5.32 固件并勾选功能。' $smallFont $gray 172 68 580 26
$lblResult.AutoEllipsis = $true
$p3.Controls.Add($lblResult)

# Footer note
$lblFoot = New-Label '声明：官方固件版权归尼康所有，仅供本机刷写/回退，请勿再分发；FINAL40/HN35/HN48 尚未真机验证，请保留官方 C5.32 与 FINAL35 回退。' $smallFont $lightGray 24 832 920 22
$form.Controls.Add($lblFoot)
$lblFoot2 = New-Label '说明：Log 写回（持久化）会导致无法回放视频；H.265 新压缩比与 ProRes 限制见上方勾选项。' $smallFont $lightGray 24 852 920 20
$form.Controls.Add($lblFoot2)

function Update-BuildState {
  $any = $false
  foreach ($row in $script:FeatureRows) { if ($row.CheckBox.Checked) { $any = $true; break } }
  if ($script:OfficialOk -and $any) {
    $btnBuild.Enabled = $true; $btnBuild.BackColor = $green
  } else {
    $btnBuild.Enabled = $false; $btnBuild.BackColor = [System.Drawing.Color]::FromArgb(160,165,175)
  }
  if (-not $script:OfficialOk) { $lblResult.Text = '请选择官方 C5.32 固件并校验通过。'; $lblResult.ForeColor = $gray }
  elseif (-not $any) { $lblResult.Text = '至少选择一项功能。'; $lblResult.ForeColor = $red }
  elseif ($lblResult.Text.StartsWith('请') -or $lblResult.Text.StartsWith('至少')) { $lblResult.Text = '已就绪，点击「生成并校验」。'; $lblResult.ForeColor = $green }
}
function Test-OfficialPath($path) {
  if (-not $path -or -not (Test-Path -LiteralPath $path)) {
    $script:OfficialOk = $false; $lblOfficialStatus.Text = '等待官方 Z_9_0532.bin'; $lblOfficialStatus.ForeColor = $lightGray; Update-BuildState; return
  }
  $f = Get-Item -LiteralPath $path
  if ($f.Length -ne 101846611) {
    $script:OfficialOk = $false; $lblOfficialStatus.Text = ('文件大小不符：' + $f.Length + ' B（应为 101,846,611 B），不是官方 C5.32 Z_9_0532.bin'); $lblOfficialStatus.ForeColor = $red; Update-BuildState; return
  }
  $h = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
  if ($h -ne '2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81') {
    $script:OfficialOk = $false; $lblOfficialStatus.Text = ('SHA-256 不符：' + $h.Substring(0,16) + '...，不是官方 C5.32 Z_9_0532.bin'); $lblOfficialStatus.ForeColor = $red; Update-BuildState; return
  }
  $script:OfficialOk = $true; $script:OfficialPath = $path
  $lblOfficialStatus.Text = ('官方固件校验通过 SHA-256 ' + $h.Substring(0,16) + '...  (101,846,611 B)'); $lblOfficialStatus.ForeColor = $green
  Update-BuildState
}

$btnPick.Add_Click({
  $dlg = New-Object System.Windows.Forms.OpenFileDialog
  $dlg.Filter = 'Nikon Z9 firmware (*.bin)|*.bin|All files (*.*)|*.*'
  $dlg.Title = '选择官方 Z_9_0532.bin (C5.32)'
  if ($dlg.ShowDialog() -eq 'OK') { $tbOfficial.Text = $dlg.FileName; Test-OfficialPath $dlg.FileName }
})
$tbOfficial.Add_TextChanged({ $script:OfficialOk = $false; Update-BuildState })
$tbOfficial.Add_Leave({ Test-OfficialPath $tbOfficial.Text })
$form.Add_DragEnter({ param($s,$e) if ($e.Data.GetDataPresent([System.Windows.Forms.DataFormats]::FileDrop)) { $e.Effect = 'Copy' } })
$form.Add_DragDrop({ param($s,$e) $files = $e.Data.GetData([System.Windows.Forms.DataFormats]::FileDrop); if ($files -and $files.Count -gt 0) { $tbOfficial.Text = $files[0]; Test-OfficialPath $files[0] } })

$cbHn35.Add_CheckedChanged({
  if ($script:Syncing) { return }
  if ($cbHn35.Checked) { $script:Syncing = $true; $cbPrecap.Checked = $true; $script:Syncing = $false }
  Update-BuildState
})
$cbPrecap.Add_CheckedChanged({
  if ($script:Syncing) { return }
  if (-not $cbPrecap.Checked -and $cbHn35.Checked) { $script:Syncing = $true; $cbHn35.Checked = $false; $script:Syncing = $false }
  Update-BuildState
})

$btnDefault.Add_Click({
  foreach ($row in $script:FeatureRows) {
    $row.CheckBox.Checked = @('og','video','log','af','precap') -contains $row.Key
  }
  $lblResult.Text = '已恢复默认选择（FINAL40_OGTEST 等价）。'; $lblResult.ForeColor = $gray
  Update-BuildState
})
$btnOut.Add_Click({
  $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
  $dlg.Description = '选择输出文件夹'
  if ($dlg.ShowDialog() -eq 'OK') { $tbOut.Text = $dlg.SelectedPath }
})
$btnOpen.Add_Click({ if (Test-Path -LiteralPath $tbOut.Text) { Start-Process explorer.exe $tbOut.Text } })

$btnBuild.Add_Click({
  if (-not $script:OfficialOk) { $lblResult.Text = '请先选择并通过校验的官方 C5.32 固件。'; $lblResult.ForeColor = $red; return }
  $keys = @(); foreach ($row in $script:FeatureRows) { if ($row.CheckBox.Checked) { $keys += $row.Key } }
  if ($keys.Count -eq 0) { $lblResult.Text = '至少选择一项功能。'; $lblResult.ForeColor = $red; return }
  $outDir = $tbOut.Text.Trim()
  if (-not $outDir) { $outDir = Join-Path $script:Root 'out' }
  $outPath = Join-Path $outDir 'Z_9_0532.bin'
  $btnBuild.Enabled = $false; $btnBuild.Text = '生成中...'
  $lblResult.Text = '正在生成，请稍候（约 2-5 秒）...'; $lblResult.ForeColor = $gray
  [System.Windows.Forms.Application]::DoEvents()
  try {
    $r = Build-Z9Custom -OfficialPath $script:OfficialPath -OutPath $outPath -Features $keys
    $info = $r.Info
    if ($info.VersionCount -ne 3) { throw ('版本串校验失败：Ver.05.32.00 出现 ' + $info.VersionCount + ' 次') }
    $lblResult.Text = ('完成：SHA-256 ' + $info.OutputSha256); $lblResult.ForeColor = $green
    $btnOpen.Enabled = $true
    $lines = @()
    $lines += 'Z9 固件自选打包结果'
    $lines += '声明：官方 Z_9_0532.bin 版权归尼康所有，仅供个人刷写/回退，请勿再分发；输出为修改版 5.32，刷机风险自担。'
    $lines += ('生成时间: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    $lines += ('官方固件: ' + $script:OfficialPath)
    $lines += '官方固件 SHA-256: 2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81'
    $lines += ('输出文件: ' + $outPath)
    $lines += ('输出大小: ' + $info.OutputSize + ' B')
    $lines += ('输出 SHA-256: ' + $info.OutputSha256)
    $lines += ('eg payload SHA-256: ' + $info.EgSha256)
    $lines += ('Ver.05.32.00 出现次数: ' + $info.VersionCount)
    $lines += ('功能资产: ' + ($r.Plan.FeatureNames -join ', '))
    $lines += ''
    $lines += '【功能与警告】'
    foreach ($row in $script:FeatureRows) { if ($row.CheckBox.Checked) { $lines += ('[x] ' + $row.CheckBox.Text) } }
    $lines += ''
    $lines += 'Log 写回（持久化）会导致无法回放视频；本工具不启用 Log 写回，Log 三档仅在当次开机有效。'
    $lines += 'H.265 压缩比：100% / 60% / 45% / 30% / 20%；真机 8K30 10-bit 实测 60%≈225.41 Mbps、20%≈77.70 Mbps。'
    $lines += 'ProRes 422 LT / Proxy 只有菜单行与封装标签，真机码率仍约 910 Mbps（HQ 编码核心）。'
    $lines += 'Open Gate 3:2 修复、HN35、HN48 尚未真机验证；请保留官方 C5.32 与 FINAL35 作为回退。'
    $lines += '刷机文件名必须为 Z_9_0532.bin；刷机有风险，风险自担。'
    Set-Content -LiteralPath (Join-Path $outDir 'README_本次构建.txt') -Value $lines -Encoding UTF8
  } catch {
    $lblResult.Text = ('失败：' + $_.Exception.Message); $lblResult.ForeColor = $red
  } finally {
    $btnBuild.Text = '生成并校验'; Update-BuildState
  }
})

$form.Add_Shown({
  $candidates = @((Join-Path $script:Root 'official\Z_9_0532.bin'), (Join-Path $script:Root 'Z_9_0532.bin'))
  foreach ($c in $candidates) { if (Test-Path -LiteralPath $c) { $tbOfficial.Text = $c; Test-OfficialPath $c; break } }
  Update-BuildState
})

[void]$form.ShowDialog()
