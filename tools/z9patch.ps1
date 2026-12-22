# Z9 firmware patch library for Windows PowerShell 5.1+
# Pure .NET, no external dependencies, no firmware included.

$script:Z9OfficialSize = 101846611
$script:Z9OfficialSha  = '2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81'
$script:Z9Modes = @{
    final34 = @{
        Label = '真机验证版 FINAL34（VFT 不卡）'
        Patch = 'final34.patch.gz'
        OutputSize = 101846611
        OutputSha = '59463712dcce5193681f4a6867113cb34b3c7597a170455bc682bc58bb320e38'
        Description = '最后真机上机版本：进入 Video file type 页不卡；LT/Proxy 高亮仍回 HQ，ProRes 录制未修'
    }
    final27_af = @{
        Label = '真机验证版 FINAL27_AF（AF/Log/预拍）'
        Patch = 'final27_af.patch.gz'
        OutputSize = 101846611
        OutputSha = '03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1'
        Description = '真机验证最充分：五类 AF 5/5、Log 三档、C15/C30 RAW 预拍；新视频格式会回滚'
    }
    stable = @{
        Label = '离线候选 FINAL35（未真机反馈）'
        Patch = 'final35_stable.patch.gz'
        OutputSize = 101846611
        OutputSha = 'd4db760c7bb625fadbe06952b614380f720d4049b3b57b96ce0309d9f1a275d3'
        Description = 'FINAL34 + LT/Proxy 当前行高亮修复 + H.265 五档；仅 qemu 回归，未真机'
    }
    experimental = @{
        Label = '实验版 FINAL38（未真机验证）'
        Patch = 'final38_experimental.patch.gz'
        OutputSize = 101846611
        OutputSha = '0b90858664207ca70aa23c05fccf75d30dbc7855bf2018044cac7c6d760d753c'
        Description = 'FINAL35 + HN35 缓冲满续拍 + HN48 Detection 60/s（门控）；实验性，有风险'
    }
}

function Get-Z9FileSha256 {
    param([Parameter(Mandatory=$true)][string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-Z9OfficialFirmware {
    param([Parameter(Mandatory=$true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw '找不到官方固件文件' }
    $f = Get-Item -LiteralPath $Path
    if ($f.Length -ne $script:Z9OfficialSize) {
        throw ("文件大小不符：需要官方 Z_9_0532.bin（C5.32，{0} 字节），当前 {1} 字节" -f $script:Z9OfficialSize, $f.Length)
    }
    $sha = Get-Z9FileSha256 -Path $Path
    if ($sha -ne $script:Z9OfficialSha) {
        throw 'SHA-256 不匹配：这不是官方 Z9 C5.32 固件（Z_9_0532.bin），或文件已损坏/被修改。'
    }
    return $sha
}

function Invoke-Z9Build {
    param(
        [Parameter(Mandatory=$true)][string]$OfficialPath,
        [Parameter(Mandatory=$true)][string]$Mode,
        [Parameter(Mandatory=$true)][string]$OutPath,
        [Parameter(Mandatory=$true)][string]$PatchDir
    )
    if (-not $script:Z9Modes.ContainsKey($Mode)) { throw "未知版本: $Mode" }
    $info = $script:Z9Modes[$Mode]
    $patchPath = Join-Path $PatchDir $info.Patch
    if (-not (Test-Path -LiteralPath $patchPath -PathType Leaf)) { throw "缺少补丁文件: $patchPath" }

    $baseSha = Test-Z9OfficialFirmware -Path $OfficialPath

    # Decompress patch into memory
    $gzBytes = [System.IO.File]::ReadAllBytes($patchPath)
    $ms = New-Object System.IO.MemoryStream(,$gzBytes)
    $gzs = New-Object System.IO.Compression.GZipStream($ms, [System.IO.Compression.CompressionMode]::Decompress)
    $outMs = New-Object System.IO.MemoryStream
    try {
        $gzs.CopyTo($outMs)
    } finally {
        $gzs.Dispose(); $ms.Dispose()
    }
    $data = $outMs.ToArray(); $outMs.Dispose()

    if ($data.Length -lt 12) { throw '补丁文件被截断' }
    $magic = [System.Text.Encoding]::ASCII.GetString($data, 0, 8)
    if ($magic -ne 'Z9PATCH1') { throw '补丁文件格式不正确（magic 不匹配）' }
    $count = [BitConverter]::ToUInt32($data, 8)
    $pos = 12

    $outDir = Split-Path -Parent $OutPath
    if ($outDir -and -not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
    if (Test-Path -LiteralPath $OutPath) { Remove-Item -LiteralPath $OutPath -Force }
    Copy-Item -LiteralPath $OfficialPath -Destination $OutPath -Force

    $fs = [System.IO.File]::Open($OutPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite)
    try {
        $lastEnd = [long]-1
        for ($i = 0; $i -lt $count; $i++) {
            if (($pos + 12) -gt $data.Length) { throw '补丁文件被截断（run 头）' }
            $offset = [BitConverter]::ToUInt64($data, $pos)
            $length = [BitConverter]::ToUInt32($data, $pos + 8)
            $pos += 12
            if (($pos + $length) -gt $data.Length) { throw '补丁文件被截断（run 数据）' }
            if (($offset + $length) -gt $script:Z9OfficialSize) { throw '补丁偏移超出固件长度' }
            if (($i -gt 0) -and ($offset -lt $lastEnd)) { throw '补丁区间重叠' }
            $fs.Seek([long]$offset, [System.IO.SeekOrigin]::Begin) | Out-Null
            $fs.Write($data, $pos, [int]$length)
            $lastEnd = [long]$offset + [long]$length
            $pos += [int]$length
        }
    } catch {
        $fs.Dispose()
        if (Test-Path -LiteralPath $OutPath) { Remove-Item -LiteralPath $OutPath -Force -ErrorAction SilentlyContinue }
        throw
    }
    $fs.Dispose()

    $outItem = Get-Item -LiteralPath $OutPath
    if ($outItem.Length -ne $info.OutputSize) {
        Remove-Item -LiteralPath $OutPath -Force -ErrorAction SilentlyContinue
        throw '输出大小校验失败'
    }
    $outSha = Get-Z9FileSha256 -Path $OutPath
    if ($outSha -ne $info.OutputSha) {
        Remove-Item -LiteralPath $OutPath -Force -ErrorAction SilentlyContinue
        throw '输出 SHA-256 校验失败（补丁或环境异常）'
    }

    return [pscustomobject]@{
        Mode = $Mode
        Output = (Resolve-Path -LiteralPath $OutPath).Path
        OutputSize = $outItem.Length
        OutputSha256 = $outSha
        BaseSha256 = $baseSha
    }
}
