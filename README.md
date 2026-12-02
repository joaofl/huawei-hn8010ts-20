# Huawei OptiXstar HN8010Ts-20: root CLI, config crypto, and use on yallo / Sunrise XGS-PON

Field notes from rooting my own **Huawei HN8010Ts-20** XGS-PON ONT (firmware V5R022C00S200) and
using it in place of the ISP box on **yallo** (Sunrise network, Switzerland).

**Highlights**

- Admin web access with the label password; **telnet and SSH root CLI** enabled purely by editing
  the exported config file (no exploit, no flashing).
- `scripts/hwcfg_v2.py`: decrypts, edits and rebuilds this firmware's "encrypted with your own key"
  config exports. The key-derived secret ships inside the file, so the key gives no confidentiality.
- Works on yallo with stock firmware: clone the ISP box's PON SN + XGS Registration ID, then tagged
  **VLAN 131 + DHCP** with the box's WAN MAC. Measured 2.28 Gbit/s down / 1.8 Gbit/s up (limited by a 2.5G NIC).
- Security assessment, and a retracted wrong diagnosis kept on purpose (lesson: verify the physical path first).
- **Alternative approach:** an 8311-firmware XGS-PON SFP+ stick in an OpenWrt router, see
  [yallo-8311-sfp-stick.md](yallo-8311-sfp-stick.md) (my main setup).

**Context for the notes below:** "the stick" = my working 8311-firmware XGS-PON SFP+ ONU; "the Flint" =
my GL.iNet OpenWrt router; "the PC" = a laptop wired directly to the ONT. Identifiers (serials, MACs,
passwords, IPs) are replaced with placeholders. Raw evidence (config dumps, logs, the root-run fault
report) is **not published**; references to `evidence/…` point to my private copy.

**Disclaimer:** for your own hardware only. Cloning an ISP device identity may violate your contract;
editing configs can brick a unit or get it disabled by the OLT. No warranty (see LICENSE).

---

## Current state (2026-12-02, end of day)

| Item | State |
|---|---|
| Web admin | ✅ `telecomadmin` / label password |
| Telnet + SSH CLI | ✅ enabled by **config-file edit**; `root` → `WAP>` → `su` → `SU_WAP>` (no challenge) |
| Shell | ⚠ `shell` gives `WAP(Dopra Linux) #`, but it's the **gutted R022 shell** (no applets) |
| Config file | ✅ full export / decrypt / edit / rebuild / upload (`scripts/hwcfg_v2.py`) |
| PON identity | ✅ SN **`SMBSxxxxxxxx`** + XGS Registration ID **`<WAN-MAC-12hex>`** (yallo HFB2 clone), survive reboot |
| On the yallo PON | ✅ registers: **O5**, ONU-ID 15, no PLOAM errors |
| Internet through it | ✅ **works.** Tagged VLAN 131 + DHCP with the cloned HFB2 WAN MAC → public IPv4. Ping 6.7 ms, **2.28 Gbit/s down** (capped by the PC's 2.5G NIC), **1.8 Gbit/s up**. See **Round 5**. |

### Recipe: HN8010Ts on yallo (Sunrise XGS-PON), stock firmware

1. Admin web login (`telecomadmin` / label password).
2. Fiber **unplugged**: set the PON SN to the yallo box's (`SMBS…`) via admin `set.cgi … DeviceInfo x.X_HW_PonSN=…&x.X_HW_ForceSet=1`,
   and the XGS **Registration ID** = the box's WAN MAC as 12 hex chars (`X_HW_XgponDeviceInfo x.RegistrationID`). Reboot.
3. Plug the fiber → `display onu info` shows **O5** (no equipment-ID/version spoofing needed).
4. Behind the ONT: **tagged VLAN 131**, plain **DHCP**, source MAC = the box's WAN MAC. Done.

⚠ The ONT now carries the **same SN as the working 8311 stick**
.
**Never have both on the fiber at once** (duplicate-SN / rogue-ONU risk, OLT lockout).
Original SN for rollback: `48575443xxxxxxxx` (`HWTCxxxxxxxx`).

## Device facts

| Field | Value |
|---|---|
| Model | OptiXstar HN8010Ts-20 XGS-PON Terminal (XGSN2), board silkscreen **HN8010XB VER.B** |
| Original vendor ID / PON SN | `HWTC` / `48575443xxxxxxxx` → **HWTC-xxxxxxxx** |
| Hardware | 2D62.A (board ID `2D62`) |
| Software | **V5R022C00S200** (inner `V500R022C00SPC200B025`), build 2023-03-04; U-Boot 2020.01 |
| CfgMode / custom | `COMMON5` / `COMMON` (generic Huawei; S200 is the Movistar-ES approved build) |
| Product ID / BOM | 2102314NWX6RQxxxxxxx (.DC02) |
| LAN MAC | 90:F9:B7:xx:xx:xx |
| SoC / flash / PHY | HiSilicon **SD5182S** (≈ rebadged SD5117), SPI-NAND DS35Q1GA 128 MB, Broadcom BCM84891 10GBASE-T |
| Optics | Huawei BOSA SN xxxxxxxxxxxxx (2024-01-25); on yallo: Rx **−20.9 dBm**, Tx +6.0 dBm, 43 °C |
| LAN port | 10GBASE-T (tested at 2.5G with the PC's USB NIC; not yet on the Flint) |
| Mgmt IP | **192.168.100.1/24**, no DHCP server on LAN |

Rx −20.9 dBm is fine for XGS-PON but **~10 dB worse than the stick on the same fiber (−10.1)**,
which points to the LC/APC↔SC/APC adapter or a dirty connector. Clean it or swap it.

## Security assessment (final)


### Hardened

- Minimal LAN surface: **TCP 80 and UDP 67 only** (full 65535-port scan; IPv6 plane absent).
  Telnet, SSH and TR-069 are off by default (but see Weak #3: a config edit turns them on).
- Server-side authorization: hidden admin pages return 404, cross-user `set.cgi` writes (IDOR, the
  CVE-2025-49599 class) are refused, and the user level can't change the PON SN, telnet ACL or config.
- Per-service **privilege separation** (`srv_web`, `srv_clid`, `srv_ssmp`, `cfg_omci`…).
- CLI argument validator rejects `; | $( ) &&`, so no command injection via `ping`/`traceroute`.
- R022 `shell` is gutted (every applet → `Command is not existed`).
- No public CVE reaches it (see sweep). Third-party components aren't network-reachable.

### Weak

1. **Admin password = the label password.** Anyone with physical access to the sticker owns the box.
2. **"Encrypt export with your own key" provides no confidentiality.** The key-derived secret
   (`fixed_str = hex(PBKDF2-SHA256(key, salt, 10000, 16))`) is stored *inside the same file*, wrapped
   only with Huawei's **public** Mode-2 key. Anyone with the file decrypts it without the key.
   That's what made the config read/write → telnet route possible.
3. Edited configs are accepted on upload. The outer 0x40/0x144 fields aren't bound to the content,
   so a decrypted, modified, rebuilt file passes validation. That's how **telnet and SSH** were enabled
   (`TELNETLanEnable`, and an added `X_HW_CLISSHControl` node), although the web UI exposes neither.
4. **Factory-default telnet credential** `root/adminHW` was still active (the CLI forces a change on
   first login, but it's reachable as soon as anyone flips the ACL).
5. **`su` has no challenge on this unit** (`su_pub_key` exists in jffs2 but isn't enforced here).
6. Web login sends `base64(password)` over **plain HTTP**: sniffable on the LAN.
7. Admin username leaked to user-level pages (`ontmngt.asp` user table).
8. Firmware 2023-03-04; no user-facing upgrade path.

Net: **LAN access + the sticker = full ONT control** (admin, config, telnet/SSH root CLI, PON identity).

---

## Round 1 — user-level recon (2026-12-02)

1. ONT on 192.168.100.1 (no DHCP); full TCP scan → only 80/tcp; UDP → only 67.
2. Web login `root/<label-password>` → user level. Login = `POST /login.cgi`, `PassWord=base64(pw)`,
   token from `POST /asp/GetRandCount.asp` (strip the BOM; needs ~1 s pacing).
3. User menu: System Info, LAN Host, MAC Filtering, Account Mgmt, **ONT Authentication**,
   Config File Mgmt (save/reboot only), APM, User Log, LED.
4. Config backup as user → 403 / dropped. Admin pages → 404. `ontmngt.asp` leaks the user table.
5. **IDOR test** (CVE-2025-49599 class): as `root`, `set.cgi … X_HW_WebUserInfo.2` password →
   dropped, nothing changed → **not vulnerable**.
6. Cookie `id=` field tampering → ignored (session checked server-side).

## Round 2 — public-research sweep (CVE & less-common paths)

| Path | Result |
|---|---|
| CVE-2025-49599 (EG8145V5 BFLA firewall disable) | No (≤V5R021; bug class tested, blocked) |
| hack-gpon XML telnet enable | Needs admin config download → **became the winning route in Round 4** |
| V5R022 → R020 downgrade (HG8145V5 guides) | Needs signed images / risky. Not done |
| 0neday getshell.ko / CVE-2017-15328 / CVE-2017-17215 | Older models / fw |
| **NGINX2Shell** CVE-2026-123007 (+123633) | **N/A**: proprietary SSMP web server, no HTTP/2, no TLS |
| "Magic" telnet CGIs (ontkit), hidden pages | 403/404 |
| Port 27998 plugin daemon, IPv6 plane | Not present |
| Multicast "ONT enable tool" / R018-R019 shell bins | Huawei-signed HWNP, board-ID whitelist (`148C`, `15BD`, `15FE`, `E8C`…); **`2D62` not in any public package**; tools are untrusted .exe. Not run |
| `CheckPwdNotLogin.asp` (pre-login password oracle on PLDT builds) | Disabled on COMMON5 (empty reply) |

Web server fingerprint: no `Server:` header, `Header:value` without a space, bare `400` on `HTTP/9.9`,
h2/h2c rejected, 443/8443 closed. Open-source notice (18 components): Linux 5.10, BusyBox 1.32.1,
Dropbear 2020.81, U-Boot 2020.01, mbed TLS 3.1.0, dnsmasq 2.82-5.oe1, musl 1.2.0, sudo 1.9.5p2,
ppp 2.4.9, wpa_supplicant 2.9. None reachable on the LAN.

## Round 3 — admin access + root-run diagnostics

- **`telecomadmin` / `<label-password>` works** (admin). It adds Software Upgrade, full Config File Mgmt,
  Maintenance (equipment port test only), **Fault Info Collection**.
- `set.cgi` to `X_HW_Security.AclServices` / `X_HW_CLITelnetAccess` / `X_HW_CLISSHControl` →
  dropped even as admin (writes are only accepted for objects owned by the named page).
- **Fault Info Collection** (`scripts/fault_collect.sh`): `collect_exe … ssmp_collect web` runs **as root**
  a fixed list of 345 `SHELL:`/`WAP:` commands; 538 KB report saved
  (`evidence/2026-12-02-faultinfo-collect.txt`). `FaultCmdParams`/`FaultType` are **ignored** (no injection).
  14 commands it calls are missing from PATH (`df`, `ip`, `netstat`, `head`, …). That's a theoretical
  hijack hook if a writable PATH dir existed (none found).

Facts from the root report:

- `/proc/mtd`: bootcode 1 MiB + `ubilayer_v5` (UBI: flash_configA/B, slave_paramA/B, allsystemA/B,
  wifi_paramA/B, keyfile, file_system). `/` squashfs ro; `/mnt/jffs2` **noexec,nosuid**; `/var` tmpfs exec.
- Console: init runs `su -s /bin/sh srv_clid -c /bin/console.sh` on **/dev/ttyAMA1** (2nd UART);
  `uart_suspend` kmod; `HW_SSMP_FEATURE_DISABLE_UART=0`; output also in `/var/console.log`.
- jffs2: `su_pub_key` (not enforced in practice, see Round 4), `dropbear_rsa_host_key` (dropbear present,
  not running), `hw_ctree.xml` + integrity hashes, `kmc_store_A/B`, certs, `weakpwdlist.cfg`.
- PON SN / board identity live in **`/mnt/jffs2/hw_boardinfo`**, *not* in `hw_ctree.xml`.

## Round 4 — telnet root via config-file edit ⭐

1. **Export** (admin, Config File Mgmt): `cfgfiledown.cgi` needs `encryKey=<≥8 chars, 3 classes>&saveKey=off`.
   Without it you get 403 / ErrCode `0x1` ("check input parameters"). This was the earlier "admin 403".
   The page sets `showCfgKeyOption='on'` at runtime (the static `'off'` is overwritten).
2. **Decrypt** with `scripts/hwcfg_v2.py decrypt`:
   - Outer wrapper, 0x148 bytes: magic `0x20211207`, v2, 24-char salt @0x0C, payload length @0x38,
     32-byte field @0x40 (not content-bound), `10005` @0x60, **CRC32(inner)** @0x140, unknown u32 @0x144.
   - Inner = the public Huawei "version-2" container (github.com/back1ply/huawei-dn8245v-decrypt,
     coolrecep research): `02 00 00 00` | **custom chunked CRC-32** (augmented, poly 0x04C11DB7, 4 zero
     bytes flushed per 1 KiB) over `salt‖ct‖hmac` | len | `$2…$` base-93 Mode-2 block holding `fixed_str` |
     salt/IV(16) | AES-256-CBC(gzip xml) | HMAC-SHA256. Key = SHA-256^8192(salt‖0¹⁶‖fixed_str).
     Low nibble of IV[15] = gzip length & 0xF.
   - **`fixed_str = hex(PBKDF2-HMAC-SHA256(userkey, outer salt, 10000, 16))`**, embedded in the file → weakness #2.
3. **Edit**: `AclServices TELNETLanEnable 0→1` (+ `SSHLanEnable`). `X_HW_CLITelnetAccess Access` was
   already `1`. The LAN ACL flag was the only gate.
4. **Rebuild** (`hwcfg_v2.py build`): reuse the outer header + `$2` block; new IV, ciphertext, HMAC,
   inner CRC; update outer length and CRC32. **Round-trip verified byte-identical** before editing.
5. **Upload**: `decryptKey.cgi` (`decryptKey=<key>&useLastKey=off&x.X_HW_Token=…`) then multipart
   `cfgfileupload.cgi?RequestFile=html/ssmp/reset/reset.asp&FileType=config`, fields `onttoken` + `browse`.
   → `<title>Success`, reboot (~86 s), **tcp/23 open**. (tcp/22 stays closed: no SSH service node.)
   - **SSH (enabled later the same day, ✅ works):** telnet came up first because its own switch
     (`X_HW_CLITelnetAccess Access="1"`) already existed. SSH needs **`X_HW_CLISSHControl`**, which was
     **missing** from this unit's config (and `set.cgi` to it is dropped). Adding
     `<X_HW_CLISSHControl Enable="1" port="22" Mode="0" AluSSHAbility="0"/>` right after
     `X_HW_CLITelnetAccess` (same export → edit → `hwcfg_v2.py build` → upload procedure) was accepted:
     after the reboot **tcp/22 = `SSH-2.0-dropbear`**, kex curve25519-sha256, host key rsa-sha2-256
     (`SHA256:<host-key>`), auth `publickey,password`. Plain
     `ssh -o PubkeyAuthentication=no root@192.168.100.1` with the CLI password you set.
     ⚠ dropbear **closes the connection as soon as the client offers a public key** (seen with an ed25519
     agent key), before the password prompt, so key auth must be off. Files: `evidence/…-PRE-SSH.bin` (rollback),
     `…-ssh-MOD.{bin,xml}`.
   - SSH is expected to land in the **same CLI** (`WAP>` → `su` → restricted shell): same privilege,
     only an encrypted transport (+ dropbear TCP forwarding, if not disabled). It doesn't unlock root.
6. `telnet` → `root/adminHW` (default) → forced password change (done by me interactively) → `WAP>`.
7. `su` → **`SU_WAP>` instantly, no challenge**.
8. `shell` → `WAP(Dopra Linux) #`, **restricted**: `ls`, `cat`, `echo`, `cd`, `sh`, `id`, `/bin/busybox`
   all → `Command is not existed`. This is the known R022 "no shell completion" state.

Evidence: `evidence/2026-12-02-hw_ctree-ORIGINAL.{bin,xml}` (rollback copy, export key above),
`…-telnet-MOD.{bin,xml}` (uploaded), `…-PRE-SN.bin`, `…-telnet.log`.

### CLI (root)

`SU_WAP> ?` adds over WAP: `display current-configuration`, `display ploam-password`, `display sn`,
`set flashlock`, `display {app,child,root}cert info`, `show/start/stop diagnose`. Useful:
`display optic`, `display onu info`, `display pon statistics`, `display sfwd drop statistics`,
`ampcmd show flow all`, `omcicmd mib show meid <ME> instid <inst>`. Notes: `ping` is continuous
(Ctrl-C), `traceroute` / `display wan layer all` call missing `.sh` scripts, ME 171 rule tables are
**masked** (`2a2a…`) in `omcicmd` output.

### Unrestricted root shell: not reachable non-destructively

- Shell-completion package: Huawei-signed, board-ID-locked; none for `2D62`.
- UART ttyAMA1: runs the same restricted CLI (`console.sh` as `srv_clid`); J2801 was silent (see UART).
- Downgrade to R020 + public completion: risky (brick / provisioning). Not worth it.

⇒ **Functional root = admin web + root CLI + full config control.** That covers every setting.

## Round 5 — on the yallo fiber: registers ✅, internet ✅

**Identity write** (fiber unplugged, admin session):

- `set.cgi?x=InternetGatewayDevice.X_HW_XgponDeviceInfo` `x.RegistrationID=<WAN-MAC-12hex>` → OK
  (even the user level can, while offline).
- `set.cgi?x=InternetGatewayDevice.DeviceInfo` `x.X_HW_PonSN=SMBSxxxxxxxx&x.X_HW_ForceSet=1` → **OK as admin**
  (refused for the user level). Reads back `534D4253xxxxxxxx`, also in CLI `display sn`; persists.

**On the fiber:** `display onu info` → **O5**, ONU-ID 15; Rx PLOAM wrong 0. ⇒ the Sunrise OLT accepts
**SN + Registration ID** alone (no Equipment-ID/version spoofing needed to register).

**Internet: ✅ works** (verified 2026-12-02 ~23:50). From the PC wired directly to the ONT
(`eth0`, 2.5 Gb/s), a temporary NetworkManager VLAN connection:

```
nmcli con add type vlan con-name tmp-v131 ifname eth0.131 dev eth0 id 131 \
  ethernet.cloned-mac-address <box-WAN-MAC> ipv4.method auto ipv4.never-default yes \
  ipv6.method disabled connection.autoconnect no
nmcli con up tmp-v131
```

→ DHCP lease **<public-IP>/24**, router <gateway>, DNS 194.230.55.96 / 212.98.37.130,
DHCP server <ISP-DHCP-server>, lease 86400 s. Ping gateway 5.6 ms, 1.1.1.1 8.6 ms, ifconfig.me = <public-IP>.

**Speed test** (same temp connection, route-metric 2000 so the tether stayed default; curl only):

| Test | Result |
|---|---|
| Ping 1.1.1.1 | **6.7 ms** avg (10 pings, mdev 0.17) |
| Download, 6 streams (OVH, thinkbroadband, Hetzner NBG1), 12 s | **2283 Mbit/s** app-level, 2402 Mbit/s on the NIC |
| Upload, 8 streams to Cloudflare ZRH | **1797 Mbit/s** (NIC tx counter; an earlier run measured 1360) |

Download saturates the PC's **2.5 Gb/s USB NIC**, so the line/ONT ceiling wasn't reached (the ONT port is
10GE). Cloudflare `__down` returned 403 after a few runs (rate limit), hence the file mirrors.

(Connection deleted after the test.) **So the HN8010Ts is a working replacement for the 8311 stick**:
the router just needs to send tagged VLAN 131 + DHCP with the cloned MAC out of a copper port.

### ❌ Retracted: the earlier "VEIP / no traffic" diagnosis

The first Round 5 tests were sent from the Flint's `eth1.131`, but the Flint's switch port 4 is the
**SFP cage holding the 8311 stick** (no fiber); the Huawei was cabled **to the PC**, not the router.
So none of those frames ever reached the Huawei (`eth1.131` tx 193 / rx 0), and the conclusions drawn
from them were wrong: "tagged 131 dropped at the UNI", "`vbr_drop` +1 per discover" (coincidental
counter noise), "untagged lands on the 121 service", the PCP 0–7 sweep, and "can't carry yallo
internet without a VEIP". Lesson: **verify the physical path (link partner, rx counters) before
interpreting device counters.**

What still stands, read from the ONT itself (`omcicmd mib show`, `ampcmd show flow all`):

| ME | Instance | Content |
|---|---|---|
| 11 PPTP Eth UNI | 0x101 | the 10GE port |
| 45 MAC bridge | 0x1 | one bridge |
| 47 bridge port | 0x1 / 0x2 / 0x3 | UNI 0x101 / 802.1p mapper 0x1 / 802.1p mapper 0x2 |
| 130 mapper | 0x1 | **P-bit 3** → GEM IWTP 0x1 (GEM 2063) |
| 130 mapper | 0x2 | **P-bit 0** → GEM IWTP 0x2 (GEM 2319) |
| 84 VLAN filter | port 0x2 / 0x3 | VIDs **121, 1** / VID **131** |
| 171 ext VLAN | 0x1 on **UNI 0x101** | 6 rules, TPID 0x8100, contents masked in CLI |
| 171 ext VLAN | 0x2 on IP host | management path (88a8) |
| 329 VEIP | — | does not exist (bridge ONT), **not needed**: the OLT puts the services on the UNI |
| 262 T-CONT | 0x8001 | alloc-ID 0x060F |

Flows: VLAN 121 p3 → GEM 2063 · VLAN 1 p3 → GEM 2063 · **VLAN 131 p0 → GEM 2319 (internet)**.
`ctp_drop` climbing steadily = downstream multicast/broadcast for services with no listener; harmless.

## Serial console (UART): hunt paused

Board **HN8010XB VER.B**; see `evidence/pcb/top_annotated.jpg`.

- **J2801** (top-left, next to PON/BOSA): unpopulated 5-hole 2.54 mm header, pin 1 = square/left.
  Sister boards: pins 1–5 = **RX, NC, 3V3, GND, TX** (HG8245H J8 / EG8145V5). Unverified here.
- Two unpopulated 0402 pairs right of the label = likely 0 Ω jumpers in TX/RX (EG8145V5 needed bridging).
- **J2** = unpopulated RJ45 footprint, not UART. Orange 2×2 squares near U9010 = thermal/GND pads.

Session log (Raspberry Pi Debug Probe as UART bridge):

- Probe first ran rp2040swim (not a UART bridge) → flashed **debugprobe v2.3.1**, U port, loopback OK.
- Remote reboots via `scripts/ont_reboot.sh`; ground on the **barrel-jack sleeve** (shield-can ground gave stray 0x00).
- J2801 pins 1, 2, 4, 5 and pads A–D: **silent** across confirmed reboots. Pin 3 untested (possible VCC).
- Interpretation: the console is ttyAMA1 running the restricted CLI and may only speak after a keystroke,
  and/or the TX path is cut at the unpopulated jumpers. **Low value now:** CLI root already exists via telnet.
- If resumed: power off, continuity pin 4 ↔ barrel sleeve and pins 1/5 ↔ pads A–D; then try orange via
  4.7–10 kΩ to the RX candidate and send Enter. Restore rp2040swim on the probe afterwards.

## Tools

- `scripts/ont_login.sh <user> <pass>` → session sid (1 s pacing; fast logins fail).
- `scripts/ont_reboot.sh <user> <pass>`: web Save & Reboot (picks the user or admin page; `000` = rebooting).
- `scripts/hwcfg_v2.py {decrypt|build|verify}`: config export ⇄ XML; rebuild edited XML; CRC check.
- `scripts/ont_telnet.py --user root [--pass …] cmd …`: scripted telnet CLI (password via
  `ONT_TELNET_PASS`), logs to `evidence/*-telnet.log`; `^C` sends Ctrl-C; auto Ctrl-C after each command;
  refuses to automate forced password changes.
- `scripts/fault_collect.sh <out> [FaultCmdParams] [FaultType]`: root-run diagnostics report (admin).
- `scripts/uart_console.py [--listen] [--dev …]`: stdlib serial console, logs to `evidence/*-uart.log`.
- `scripts/tcp_fullscan.py <host>`: async full TCP scan.
- ARTEX (github.com/BaaRai/ARTEX) evaluated: general LLM pentest platform, overkill here; its
  evidence-bound methodology was applied manually.
