# Z9 custom firmware build engine (PowerShell + inline C#)
$ErrorActionPreference = 'Stop'
if (-not ('Z9CustomEngine' -as [type])) {
  Add-Type -TypeDefinition @'

using System;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Collections.Generic;

public class Z9CustomBuildInfo {
    public string OutputSha256;
    public long OutputSize;
    public string EgSha256;
    public int VersionCount;
    public int FeatureEntries;
    public int ChangedBytes;
}

public static class Z9CustomEngine {
    const int OfficialSize = 101846611;
    const string OfficialSha256 = "2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81";
    const string K8 = "aebe03fc95065d70";
    const string T1Hex = "b1a71fba24f205e0fc0a9d9e6b94c5b4cd3e170211630bef6daed74bc9c1db65507231f17d8c49c4c380f026091284c73b45333d5b488313376ce4f9e88e87da04bc079582f541bb7c305ee560ce4db2eb2a6fd3c0e14777b6cae3b7ac9c222dd4b89a16181b35bffb5f36dc7376426151f61d596a3ac87bde29e91aec3fb9a669f4d698adb3a0af088f8d675d2b640d2199277fa30f01900c91ff4f7addee921c2581237e74935a664e520ee262a9104688dfd9cc79329fe6f3208b2c96f78906a838aaa297703c566875a42f55151439a1d134fdb5c2cb1ef8bd78a5d8fe9b57fa1954d200cf6ebeab2e447153d5034cc658ea8ae7ed43d0b04a5c86852840";
    const string T2Hex = "007935afadaaed3f3834c1e99a236f672e551fd4ce1e9e5de7856c429b7c70ffc40f5cbe98d5c3a68b618fb8024f31b3b72bf0091cdd9383bfe0076a7f53a5fa7a74c73e0a30487e0d77221dcf39bb8727262fd2d11a49c0ebca3ae86041d7b61894ac4b54bd912dee25e440e6da475257b01543c22a69013c927b65fbb1ef08f74a165e86c9f45a0e0c29e5f2069cecf8a45196b91b66ea2071648c50e1f6959717fc03df2ca868283b1078cc3d5636def9240ba990d919c88ae2d64c4533621476f1d8c5fda2bc899f72feba37a1a0cde3446e8e04134d5fdb326db4ae6bd3ab11a346d0995984f55b75cb6358a70521dc8df382127db2819d4eb5807388c6";
    const string T3Hex = "000a2994ccad5fe1a9d42f15d79059daecd9b2b13fc5d3b3f23d69bc60898247bb970dce4d74e04827c8672351529e861134ea253e85959dff568af4e9458cfbac7aa8b473088458196d4e029b6235b04ba0fa6c2a0b5d2d6e3a424168094a3c66bae45ec0400392d2831ef10571068d9307e879e7395acb36dd9118bfc714bd1a64fdf8f7217ea49fc363967601497b9afeca312075ebe2c461535ba1d5aecd50b587701da6b72816ef17302ecfa232dcb9788f24c22637a3db220ef60c578eeed1131f5c726fb69943543be5edc9a5c68155f9de128b1b04f54cab9c80a7986ab8f30f3810657d2c1cf0fc2b46bedfd6e37f6bd0af77d8e64f447c88aac133";
    static readonly byte[] T1 = HexToBytes(T1Hex);
    static readonly byte[] T2 = HexToBytes(T2Hex);
    static readonly byte[] T3 = HexToBytes(T3Hex);
    static readonly ushort[] CrcTable = BuildCrcTable();

    static ushort[] BuildCrcTable() {
        ushort[] table = new ushort[256];
        for (int i = 0; i < 256; i++) {
            ushort crc = (ushort)(i << 8);
            for (int b = 0; b < 8; b++) {
                if ((crc & 0x8000) != 0) crc = (ushort)((crc << 1) ^ 0x1021);
                else crc = (ushort)(crc << 1);
            }
            table[i] = crc;
        }
        return table;
    }

    static byte[] HexToBytes(string s) {
        byte[] r = new byte[s.Length / 2];
        for (int i = 0; i < r.Length; i++) r[i] = Convert.ToByte(s.Substring(i * 2, 2), 16);
        return r;
    }

    static string BytesToHex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.Length * 2);
        for (int i = 0; i < b.Length; i++) sb.Append(b[i].ToString("x2"));
        return sb.ToString();
    }

    static uint ReadBE32(byte[] b, int o) {
        return ((uint)b[o] << 24) | ((uint)b[o + 1] << 16) | ((uint)b[o + 2] << 8) | (uint)b[o + 3];
    }
    static void WriteBE32(byte[] b, int o, uint v) {
        b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16); b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v;
    }
    static void WriteBE16(byte[] b, int o, ushort v) {
        b[o] = (byte)(v >> 8); b[o + 1] = (byte)v;
    }
    static uint ReadLE32(byte[] b, int o) {
        return (uint)b[o] | ((uint)b[o + 1] << 8) | ((uint)b[o + 2] << 16) | ((uint)b[o + 3] << 24);
    }
    static ulong ReadLE64(byte[] b, int o) {
        return (ulong)ReadLE32(b, o) | ((ulong)ReadLE32(b, o + 4) << 32);
    }
    static ushort Crc16(byte[] data, int off, int len) {
        ushort crc = 0;
        for (int i = 0; i < len; i++) {
            crc = (ushort)((crc << 8) ^ CrcTable[((crc >> 8) ^ data[off + i]) & 0xFF]);
        }
        return crc;
    }
    static string Sha256Hex(byte[] data) {
        using (SHA256 sha = SHA256.Create()) return BytesToHex(sha.ComputeHash(data));
    }
    static byte[] Sha1(byte[] data) {
        using (SHA1 sha = SHA1.Create()) return sha.ComputeHash(data);
    }

    public class ModuleInfo {
        public string Name;
        public int Start;
        public int Length;
    }

    static byte[] DecryptOrEncrypt(byte[] input) {
        byte[] output = (byte[])input.Clone();
        for (int off = 0x40; off < input.Length; off++) {
            int i = off - 0x20;
            output[off] = (byte)(input[off] ^ T1[i & 0xFF] ^ T2[(i >> 8) & 0xFF] ^ T3[(i >> 16) & 0xFF]);
        }
        return output;
    }

    static byte[] ApplyBasePatch(byte[] raw, string patchPath) {
        byte[] patch;
        using (FileStream fs = File.OpenRead(patchPath))
        using (GZipStream gz = new GZipStream(fs, CompressionMode.Decompress))
        using (MemoryStream ms = new MemoryStream()) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = gz.Read(buf, 0, buf.Length)) > 0) ms.Write(buf, 0, n);
            patch = ms.ToArray();
        }
        if (patch.Length < 12 || Encoding.ASCII.GetString(patch, 0, 8) != "Z9PATCH1")
            throw new Exception("base_v3 补丁格式无效");
        uint count = ReadLE32(patch, 8);
        int pos = 12;
        for (uint idx = 0; idx < count; idx++) {
            if (pos + 12 > patch.Length) throw new Exception("base_v3 补丁数据截断");
            ulong offset = ReadLE64(patch, pos); pos += 8;
            uint len = ReadLE32(patch, pos); pos += 4;
            if (offset + len > (ulong)raw.Length || pos + (int)len > patch.Length)
                throw new Exception("base_v3 补丁范围越界");
            Buffer.BlockCopy(patch, pos, raw, (int)offset, (int)len);
            pos += (int)len;
        }
        return raw;
    }

    static List<ModuleInfo> ParseModules(byte[] plain, out int bodyLen) {
        bodyLen = plain.Length - 0x20;
        int dirBase = 0x20 + 0x20;
        uint count = ReadBE32(plain, dirBase);
        uint dirSize = ReadBE32(plain, dirBase + 4);
        if (count == 0 || count > 64) throw new Exception("模块表数量异常: " + count);
        if (dirSize != 48 + 32 * count) throw new Exception("模块表长度异常: " + dirSize);
        List<ModuleInfo> mods = new List<ModuleInfo>();
        for (int i = 0; i < (int)count; i++) {
            int e = 0x20 + 0x30 + i * 32;
            string name = Encoding.ASCII.GetString(plain, e, 16).TrimEnd('\0');
            uint start = ReadBE32(plain, e + 16);
            uint len = ReadBE32(plain, e + 20);
            if ((ulong)start + len > (ulong)bodyLen || len < 2)
                throw new Exception("模块范围越界: " + name);
            ModuleInfo m = new ModuleInfo();
            m.Name = name; m.Start = (int)start; m.Length = (int)len;
            mods.Add(m);
        }
        return mods;
    }

    static void ValidateContainer(byte[] plain, List<ModuleInfo> mods, int bodyLen) {
        for (int i = 0; i < mods.Count; i++) {
            ModuleInfo m = mods[i];
            int fileOff = 0x20 + m.Start;
            ushort want = Crc16(plain, fileOff, m.Length - 2);
            ushort got = (ushort)((plain[fileOff + m.Length - 2] << 8) | plain[fileOff + m.Length - 1]);
            if (want != got) throw new Exception("模块 CRC 校验失败: " + m.Name);
        }
        ushort pkgWant = Crc16(plain, 0x20, bodyLen - 16);
        int t = 0x20 + bodyLen - 16;
        ushort pkgGot = (ushort)((plain[t] << 8) | plain[t + 1]);
        if (pkgWant != pkgGot) throw new Exception("包 CRC 校验失败");
        byte[] body = new byte[bodyLen + 8];
        Buffer.BlockCopy(plain, 0x20, body, 0, bodyLen);
        Buffer.BlockCopy(HexToBytes(K8), 0, body, bodyLen, 8);
        byte[] sig = Sha1(body);
        for (int i = 0; i < 20; i++) if (plain[i] != sig[i]) throw new Exception("容器签名校验失败");
    }

    static void Reseal(byte[] plain, List<ModuleInfo> mods, int bodyLen) {
        for (int i = 0; i < mods.Count; i++) {
            ModuleInfo m = mods[i];
            int fileOff = 0x20 + m.Start;
            ushort crc = Crc16(plain, fileOff, m.Length - 2);
            WriteBE16(plain, fileOff + m.Length - 2, crc);
        }
        ushort pkgCrc = Crc16(plain, 0x20, bodyLen - 16);
        WriteBE16(plain, 0x20 + bodyLen - 16, pkgCrc);
        byte[] body = new byte[bodyLen + 8];
        Buffer.BlockCopy(plain, 0x20, body, 0, bodyLen);
        Buffer.BlockCopy(HexToBytes(K8), 0, body, bodyLen, 8);
        byte[] sig = Sha1(body);
        Buffer.BlockCopy(sig, 0, plain, 0, 20);
    }

    public static Z9CustomBuildInfo Build(string officialPath, string outPath, string basePatchPath, string[] featurePaths) {
        if (!File.Exists(officialPath)) throw new Exception("找不到官方固件文件");
        byte[] raw = File.ReadAllBytes(officialPath);
        if (raw.Length != OfficialSize) throw new Exception("官方固件大小不符: " + raw.Length + " B (应为 " + OfficialSize + ")");
        if (Sha256Hex(raw) != OfficialSha256) throw new Exception("官方固件 SHA-256 不符，请确认是官方 Z9 C5.32 Z_9_0532.bin");
        if (!string.IsNullOrEmpty(basePatchPath)) raw = ApplyBasePatch(raw, basePatchPath);
        byte[] plain = DecryptOrEncrypt(raw);
        int bodyLen;
        List<ModuleInfo> mods = ParseModules(plain, out bodyLen);
        ValidateContainer(plain, mods, bodyLen);
        ModuleInfo eg = null;
        for (int i = 0; i < mods.Count; i++) {
            if (mods[i].Name.StartsWith("eg")) { eg = mods[i]; break; }
        }
        if (eg == null) throw new Exception("找不到 eg 模块");
        int egStart = 0x20 + eg.Start;
        int egLen = eg.Length - 2;
        int totalEntries = 0;
        long changed = 0;
        for (int fi = 0; fi < featurePaths.Length; fi++) {
            string fp = featurePaths[fi];
            if (!File.Exists(fp)) throw new Exception("找不到功能文件: " + Path.GetFileName(fp));
            byte[] fb = File.ReadAllBytes(fp);
            if (fb.Length < 8 || Encoding.ASCII.GetString(fb, 0, 4) != "Z9F1")
                throw new Exception("功能文件格式无效: " + Path.GetFileName(fp));
            uint n = ReadLE32(fb, 4);
            int pos = 8;
            for (uint j = 0; j < n; j++) {
                if (pos + 8 > fb.Length) throw new Exception("功能文件截断: " + Path.GetFileName(fp));
                uint off = ReadLE32(fb, pos); pos += 4;
                uint len = ReadLE32(fb, pos); pos += 4;
                if (pos + (int)len > fb.Length) throw new Exception("功能条目截断: " + Path.GetFileName(fp));
                if ((ulong)off + len > (ulong)egLen) throw new Exception("功能写入越界: " + Path.GetFileName(fp));
                Buffer.BlockCopy(fb, pos, plain, egStart + (int)off, (int)len);
                pos += (int)len;
                changed += len;
                totalEntries++;
            }
        }
        Reseal(plain, mods, bodyLen);
        byte[] cipher = DecryptOrEncrypt(plain);
        string tmp = outPath + ".tmp-" + Guid.NewGuid().ToString("N");
        File.WriteAllBytes(tmp, cipher);
        if (File.Exists(outPath)) File.Delete(outPath);
        File.Move(tmp, outPath);
        Z9CustomBuildInfo info = new Z9CustomBuildInfo();
        info.OutputSha256 = Sha256Hex(cipher);
        info.OutputSize = cipher.Length;
        using (SHA256 sha = SHA256.Create()) info.EgSha256 = BytesToHex(sha.ComputeHash(plain, egStart, egLen));
        string egText = Encoding.ASCII.GetString(plain, egStart, egLen);
        int vc = 0; int cp = 0;
        while ((cp = egText.IndexOf("Ver.05.32.00", cp, StringComparison.Ordinal)) >= 0) { vc++; cp += 12; }
        info.VersionCount = vc;
        info.FeatureEntries = totalEntries;
        info.ChangedBytes = (int)Math.Min(changed, int.MaxValue);
        return info;
    }
}

'@ -ReferencedAssemblies System.IO.Compression
}
$script:Z9Order = @(
  '01_og_slots_labels','02_og_dyn_hdr','03_og_slots','04_og_slots_hdr7','05_og_slots_menu_fix',
  '06_h265_prores_vft34','07_log_tone','08_prores_core','09_prores_ui_row','10_flash_fix_b3',
  '11_nraw41k32_safe','12_k41_32_delta','13_af_models','14_qdata_models','15_og_scan',
  'hn35_buffer_full','hn48_det60_gated'
)
$script:Z9Groups = @{
  'og'    = @('01_og_slots_labels','02_og_dyn_hdr','03_og_slots','04_og_slots_hdr7','05_og_slots_menu_fix','11_nraw41k32_safe','12_k41_32_delta','15_og_scan');
  'video' = @('06_h265_prores_vft34','08_prores_core','09_prores_ui_row');
  'log'   = @('07_log_tone');
  'af'    = @('13_af_models','14_qdata_models');
  'precap'= @('10_flash_fix_b3');
  'hn35'  = @('hn35_buffer_full');
  'hn48'  = @('hn48_det60_gated')
}
function Expand-Z9CustomPlan {
  param([string[]]$Keys, [string]$DataDir)
  $sel = @(); foreach ($k in $Keys) { foreach ($t in ($k -split ',')) { $t = $t.Trim().ToLowerInvariant(); if ($t) { $sel += $t } } }
  $sel = @($sel | Select-Object -Unique)
  if ($sel.Count -eq 0) { throw '至少选择一项功能' }
  if ($sel -contains 'hn35' -and -not ($sel -contains 'precap')) { $sel += 'precap'; $sel = @($sel | Select-Object -Unique) }
  $names = @(); $basePatch = ''
  if ($sel -contains 'precap') { $basePatch = Join-Path $DataDir 'base_v3.patch.gz' }
  foreach ($key in $sel) { if (-not $script:Z9Groups.ContainsKey($key)) { throw ('未知功能选项: ' + $key) }; $names += $script:Z9Groups[$key] }
  $names += '01_og_slots_labels'
  $names = @($names | Select-Object -Unique)
  $files = @(); $ordered = @()
  foreach ($n in $script:Z9Order) { if ($names -contains $n) { $p = Join-Path (Join-Path $DataDir 'features') ($n + '.z9f'); if (-not (Test-Path -LiteralPath $p)) { throw ('缺少功能资产: ' + $p) }; $files += $p; $ordered += $n } }
  return [pscustomobject]@{ Selected = $sel; FeatureNames = $ordered; FeatureFiles = $files; BasePatch = $basePatch }
}
function Build-Z9Custom {
  param([string]$OfficialPath, [string]$OutPath, [string[]]$Features, [string]$DataDir = '')
  if (-not $DataDir) { $DataDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'data' }
  $plan = Expand-Z9CustomPlan -Keys $Features -DataDir $DataDir
  $outDir = Split-Path -Parent $OutPath; if ($outDir -and -not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
  $info = [Z9CustomEngine]::Build($OfficialPath, $OutPath, $plan.BasePatch, $plan.FeatureFiles)
  return [pscustomobject]@{ Info = $info; Plan = $plan }
}
