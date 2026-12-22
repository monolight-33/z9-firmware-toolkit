# Z9 Firmware Toolkit - Windows Forms GUI (Windows PowerShell 5.1+)
# No Python required. Only applies a patch to a user-supplied official firmware.

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $root 'tools\z9patch.ps1')

$script:basePath = $null
$script:baseOk = $false
$script:outPath = $null
$script:building = $false

$fontTitle = New-Object System.Drawing.Font('Microsoft YaHei UI', 21, [System.Drawing.FontStyle]::Bold)
$fontSub   = New-Object System.Drawing.Font('Microsoft YaHei UI', 9.5)
$fontStep  = New-Object System.Drawing.Font('Microsoft YaHei UI', 11, [System.Drawing.FontStyle]::Bold)
$fontBody  = New-Object System.Drawing.Font('Microsoft YaHei UI', 10)
$fontSmall = New-Object System.Drawing.Font('Microsoft YaHei UI', 8.5)
$fontBtn   = New-Object System.Drawing.Font('Microsoft YaHei UI', 10.5, [System.Drawing.FontStyle]::Bold)
$cBg       = [System.Drawing.Color]::FromArgb(244, 246, 248)
$cText     = [System.Drawing.Color]::FromArgb(23, 32, 42)
$cMuted    = [System.Drawing.Color]::FromArgb(86, 101, 115)
$cGreen    = [System.Drawing.Color]::FromArgb(30, 132, 73)
$cRed      = [System.Drawing.Color]::FromArgb(192, 57, 43)
$cGray     = [System.Drawing.Color]::FromArgb(149, 165, 166)

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Z9 Firmware Toolkit'
$form.ClientSize = New-Object System.Drawing.Size(900, 700)
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false
$form.BackColor = $cBg
$form.Font = $fontBody

function New-Label {
    param([string]$Text, [int]$X, [int]$Y, [int]$W, [int]$H, $Font, $Color, [string]$Align = 'MiddleLeft', [bool]$Wrap = $false)
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $Text
    $l.Location = New-Object System.Drawing.Point($X, $Y)
    $l.Size = New-Object System.Drawing.Size($W, $H)
    $l.Font = $Font
    $l.ForeColor = $Color
    $l.BackColor = [System.Drawing.Color]::Transparent
    $l.TextAlign = [System.Drawing.ContentAlignment]::$Align
    if ($Wrap) { $l.AutoSize = $false }
    return $l
}

$lblTitle = New-Label -Text 'Z9 Firmware Toolkit' -X 30 -Y 18 -W 600 -H 42 -Font $fontTitle -Color $cText
$form.Controls.Add($lblTitle)
$lblSub1 = New-Label -Text 'Nikon Z9 C5.32 功能打包工具 · 应用差异补丁（完整便携包内含官方固件）' -X 32 -Y 64 -W 830 -H 24 -Font $fontSub -Color $cMuted
$form.Controls.Add($lblSub1)
$lblSub2 = New-Label -Text '官方固件版权归尼康所有；纯补丁包/源码不含固件，请自备 Z_9_0532.bin（5.32）。' -X 32 -Y 88 -W 830 -H 22 -Font $fontSub -Color $cMuted
$form.Controls.Add($lblSub2)

# Card 1
$panel1 = New-Object System.Windows.Forms.Panel
$panel1.Location = New-Object System.Drawing.Point(30, 124)
$panel1.Size = New-Object System.Drawing.Size(840, 160)
$panel1.BackColor = [System.Drawing.Color]::White
$form.Controls.Add($panel1)
$panel1.Controls.Add((New-Label -Text '1   选择官方固件' -X 18 -Y 10 -W 400 -H 28 -Font $fontStep -Color $cText))
$txtPath = New-Object System.Windows.Forms.TextBox
$txtPath.Location = New-Object System.Drawing.Point(18, 46)
$txtPath.Size = New-Object System.Drawing.Size(690, 30)
$txtPath.Font = $fontBody
$panel1.Controls.Add($txtPath)
$btnPick = New-Object System.Windows.Forms.Button
$btnPick.Text = '选择原厂固件…'
$btnPick.Location = New-Object System.Drawing.Point(720, 42)
$btnPick.Size = New-Object System.Drawing.Size(104, 36)
$btnPick.Font = $fontBody
$btnPick.FlatStyle = [System.Windows.Forms.FlatStyle]::System
$panel1.Controls.Add($btnPick)
$lblBaseStatus = New-Label -Text '等待选择官方 Z_9_0532.bin' -X 18 -Y 88 -W 800 -H 24 -Font $fontSmall -Color $cMuted
$panel1.Controls.Add($lblBaseStatus)
$lblHint = New-Label -Text '文件大小 101,846,611 字节；自动校验 SHA-256。也可以把固件文件拖入窗口。' -X 18 -Y 122 -W 800 -H 22 -Font $fontSmall -Color $cMuted
$panel1.Controls.Add($lblHint)

# Card 2
$panel2 = New-Object System.Windows.Forms.Panel
$panel2.Location = New-Object System.Drawing.Point(30, 296)
$panel2.Size = New-Object System.Drawing.Size(840, 250)
$panel2.BackColor = [System.Drawing.Color]::White
$form.Controls.Add($panel2)
$panel2.Controls.Add((New-Label -Text '2   选择要生成的版本' -X 18 -Y 10 -W 400 -H 28 -Font $fontStep -Color $cText))

$rbFinal34 = New-Object System.Windows.Forms.RadioButton
$rbFinal34.Text = '真机验证版 FINAL34（最后上机的版本）'
$rbFinal34.Location = New-Object System.Drawing.Point(18, 36)
$rbFinal34.Size = New-Object System.Drawing.Size(640, 24)
$rbFinal34.Font = $fontBody
$rbFinal34.Checked = $true
$panel2.Controls.Add($rbFinal34)
$lblFinal341 = New-Label -Text '最后真机上机版本；VFT 页确认不卡；选 ProRes LT/Proxy 后高亮仍回 HQ' -X 40 -Y 58 -W 780 -H 18 -Font $fontSmall -Color $cMuted
$panel2.Controls.Add($lblFinal341)

$rbFinal27AF = New-Object System.Windows.Forms.RadioButton
$rbFinal27AF.Text = '真机验证版 FINAL27_AF（AF/Log/预拍）'
$rbFinal27AF.Location = New-Object System.Drawing.Point(18, 84)
$rbFinal27AF.Size = New-Object System.Drawing.Size(640, 24)
$rbFinal27AF.Font = $fontBody
$panel2.Controls.Add($rbFinal27AF)
$lblFinal27AF1 = New-Label -Text '真机验证 AF 5/5、Log 三档、C15/C30 RAW 预拍；新视频格式会回滚' -X 40 -Y 106 -W 780 -H 18 -Font $fontSmall -Color $cGray
$panel2.Controls.Add($lblFinal27AF1)

$rbStable = New-Object System.Windows.Forms.RadioButton
$rbStable.Text = '离线候选 FINAL35（未真机反馈）'
$rbStable.Location = New-Object System.Drawing.Point(18, 132)
$rbStable.Size = New-Object System.Drawing.Size(640, 24)
$rbStable.Font = $fontBody
$panel2.Controls.Add($rbStable)
$lblStable1 = New-Label -Text 'FINAL34 + ProRes LT/Proxy 当前行高亮修复 + H.265 五档；未真机' -X 40 -Y 154 -W 780 -H 18 -Font $fontSmall -Color $cGray
$panel2.Controls.Add($lblStable1)

$rbExp = New-Object System.Windows.Forms.RadioButton
$rbExp.Text = '实验版 FINAL38（未真机验证）'
$rbExp.Location = New-Object System.Drawing.Point(18, 180)
$rbExp.Size = New-Object System.Drawing.Size(640, 24)
$rbExp.Font = $fontBody
$panel2.Controls.Add($rbExp)
$lblExp1 = New-Label -Text 'FINAL35 + HN35 缓冲满续拍 + HN48 Detection 60/s（门控）；实验性' -X 40 -Y 202 -W 780 -H 18 -Font $fontSmall -Color $cGray
$panel2.Controls.Add($lblExp1)

# Bottom area
$lblStatus = New-Label -Text '请先选择官方固件。' -X 34 -Y 558 -W 660 -H 24 -Font $fontSub -Color $cMuted
$form.Controls.Add($lblStatus)
$progress = New-Object System.Windows.Forms.ProgressBar
$progress.Location = New-Object System.Drawing.Point(34, 586)
$progress.Size = New-Object System.Drawing.Size(660, 14)
$progress.Style = [System.Windows.Forms.ProgressBarStyle]::Blocks
$form.Controls.Add($progress)
$btnBuild = New-Object System.Windows.Forms.Button
$btnBuild.Text = '生成并校验'
$btnBuild.Location = New-Object System.Drawing.Point(710, 552)
$btnBuild.Size = New-Object System.Drawing.Size(160, 48)
$btnBuild.Font = $fontBtn
$btnBuild.Enabled = $false
$btnBuild.BackColor = [System.Drawing.Color]::FromArgb(46, 125, 50)
$btnBuild.ForeColor = [System.Drawing.Color]::White
$btnBuild.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
$btnBuild.FlatAppearance.BorderSize = 0
$form.Controls.Add($btnBuild)
$lblResult = New-Label -Text '' -X 34 -Y 608 -W 836 -H 50 -Font $fontSmall -Color $cGreen -Wrap $true
$form.Controls.Add($lblResult)
$btnOpen = New-Object System.Windows.Forms.Button
$btnOpen.Text = '打开输出文件夹'
$btnOpen.Location = New-Object System.Drawing.Point(34, 658)
$btnOpen.Size = New-Object System.Drawing.Size(150, 32)
$btnOpen.Font = $fontBody
$btnOpen.Enabled = $false
$form.Controls.Add($btnOpen)
$lblFooter = New-Label -Text '官方固件版权归尼康 · 刷机有风险，请保留官方固件用于回退' -X 210 -Y 660 -W 660 -H 28 -Font $fontSmall -Color $cMuted
$form.Controls.Add($lblFooter)

function Set-Status {
    param([string]$Text, $Color)
    $lblStatus.Text = $Text
    $lblStatus.ForeColor = $Color
}

function Check-Base {
    $p = $txtPath.Text.Trim().Trim('"')
    if (-not $p) {
        $script:baseOk = $false
        $script:basePath = $null
        $lblBaseStatus.Text = '等待选择官方 Z_9_0532.bin'
        $lblBaseStatus.ForeColor = $cMuted
        $btnBuild.Enabled = $false
        return $false
    }
    try {
        $sha = Test-Z9OfficialFirmware -Path $p
        $script:baseOk = $true
        $script:basePath = $p
        $lblBaseStatus.Text = ('✓ 官方固件校验通过  SHA-256 ' + $sha.Substring(0, 16) + '…  (' + (Get-Item -LiteralPath $p).Length.ToString('N0') + ' B)')
        $lblBaseStatus.ForeColor = $cGreen
        $btnBuild.Enabled = -not $script:building
        Set-Status '官方固件已就绪，点击「生成并校验」。' $cGreen
        return $true
    } catch {
        $script:baseOk = $false
        $script:basePath = $null
        $lblBaseStatus.Text = ('✗ ' + $_.Exception.Message)
        $lblBaseStatus.ForeColor = $cRed
        $btnBuild.Enabled = $false
        Set-Status '请先选择官方固件。' $cMuted
        return $false
    }
}

function Set-SelectedFile {
    param([string]$Path)
    $txtPath.Text = $Path
    [void](Check-Base)
}

function Enable-Drop {
    param($Control)
    $Control.AllowDrop = $true
    $Control.Add_DragEnter({
        param($s, $e)
        if ($e.Data.GetDataPresent([System.Windows.Forms.DataFormats]::FileDrop)) {
            $e.Effect = [System.Windows.Forms.DragDropEffects]::Copy
        }
    })
    $Control.Add_DragDrop({
        param($s, $e)
        $files = $e.Data.GetData([System.Windows.Forms.DataFormats]::FileDrop)
        if ($files -and $files.Count -gt 0) { Set-SelectedFile -Path ([string]$files[0]) }
    })
}

$btnPick.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择官方 Z9 5.32 固件 Z_9_0532.bin'
    $dlg.Filter = 'Nikon firmware (*.bin)|*.bin|All files (*.*)|*.*'
    if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        Set-SelectedFile -Path $dlg.FileName
    }
})

$txtPath.Add_Leave({ [void](Check-Base) })
$txtPath.Add_KeyDown({
    param($s, $e)
    if ($e.KeyCode -eq [System.Windows.Forms.Keys]::Enter) { [void](Check-Base); $e.SuppressKeyPress = $true }
})

function Update-ModeLabels {
    $rows = @(
        @{ Rb = $rbFinal34; L1 = $lblFinal341 },
        @{ Rb = $rbFinal27AF; L1 = $lblFinal27AF1 },
        @{ Rb = $rbStable; L1 = $lblStable1 },
        @{ Rb = $rbExp; L1 = $lblExp1 }
    )
    foreach ($row in $rows) {
        if ($row.Rb.Checked) { $row.L1.ForeColor = $cMuted } else { $row.L1.ForeColor = $cGray }
    }
}
$rbFinal34.Add_CheckedChanged({ Update-ModeLabels })
$rbFinal27AF.Add_CheckedChanged({ Update-ModeLabels })
$rbStable.Add_CheckedChanged({ Update-ModeLabels })
$rbExp.Add_CheckedChanged({ Update-ModeLabels })

$btnBuild.Add_Click({
    if ($script:building) { return }
    if (-not (Check-Base)) {
        [void][System.Windows.Forms.MessageBox]::Show('请先选择通过校验的官方 Z_9_0532.bin（C5.32）。', 'Z9 Firmware Toolkit', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    $script:building = $true
    $btnBuild.Enabled = $false
    $btnOpen.Enabled = $false
    $lblResult.Text = ''
    Set-Status '正在生成并校验……' $cMuted
    $progress.Style = [System.Windows.Forms.ProgressBarStyle]::Marquee
    $progress.MarqueeAnimationSpeed = 30
    $form.Refresh()
    $out = Join-Path $root 'out\Z_9_0532.bin'
    try {
        $mode = if ($rbFinal27AF.Checked) { 'final27_af' } elseif ($rbStable.Checked) { 'stable' } elseif ($rbExp.Checked) { 'experimental' } else { 'final34' }
        $res = Invoke-Z9Build -OfficialPath $script:basePath -Mode $mode -OutPath $out -PatchDir (Join-Path $root 'patches')
    } catch {
        $progress.Style = [System.Windows.Forms.ProgressBarStyle]::Blocks
        $progress.Value = 0
        $script:building = $false
        $btnBuild.Enabled = $true
        Set-Status '生成失败' $cRed
        $lblResult.ForeColor = $cRed
        $lblResult.Text = ('✗ ' + $_.Exception.Message)
        [void][System.Windows.Forms.MessageBox]::Show(('生成失败：' + $_.Exception.Message), 'Z9 Firmware Toolkit', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error)
        return
    }
    $progress.Style = [System.Windows.Forms.ProgressBarStyle]::Blocks
    $progress.Value = 100
    $script:building = $false
    $script:outPath = $res.Output
    $btnBuild.Enabled = $true
    $btnOpen.Enabled = $true
    Set-Status '生成并校验成功 ✓' $cGreen
    $lblResult.ForeColor = $cGreen
    $lblResult.Text = ('已输出: ' + $res.Output + [Environment]::NewLine + 'SHA-256: ' + $res.OutputSha256 + [Environment]::NewLine + '请把 out\Z_9_0532.bin 复制到存储卡根目录后刷机；保留官方固件以便回退。')
    [void][System.Windows.Forms.MessageBox]::Show(('生成并校验成功！' + [Environment]::NewLine + [Environment]::NewLine + $res.Output + [Environment]::NewLine + 'SHA-256: ' + $res.OutputSha256 + [Environment]::NewLine + [Environment]::NewLine + '刷机文件名必须是 Z_9_0532.bin。'), '完成', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information)
})

$btnOpen.Add_Click({
    if ($script:outPath -and (Test-Path -LiteralPath $script:outPath)) {
        Start-Process -FilePath 'explorer.exe' -ArgumentList ('/select,"' + $script:outPath + '"')
    }
})

# Drag & drop on form + visible containers
Enable-Drop -Control $form
Enable-Drop -Control $panel1
Enable-Drop -Control $panel2
Enable-Drop -Control $txtPath
Enable-Drop -Control $lblSub1
Enable-Drop -Control $lblSub2

$bundledOfficial = Join-Path $root 'official\Z_9_0532.bin'
if (Test-Path -LiteralPath $bundledOfficial -PathType Leaf) {
    $txtPath.Text = $bundledOfficial
    [void](Check-Base)
}

[void]$form.ShowDialog()
