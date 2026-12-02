# yallo / Sunrise XGS-PON with an 8311 SFP+ stick in an OpenWrt router

My setup for running yallo internet (Sunrise network, Switzerland) **without the ISP box**: an XGS-PON
SFP+ ONU stick running the 8311 community firmware, plugged into the 10G SFP+ cage of an OpenWrt router.
In service for 80+ days at the time of writing, PON state **O5.1**, full speed. (The alternative, a Huawei HN8010Ts-20 ONT with
stock firmware, is in [README.md](README.md).)

Identifiers below are placeholders. Take yours from **your own** yallo box.

## Hardware

| Part | What I use |
|---|---|
| ONU stick | Potron **PRX126** (`PRX126-SFP-PON`, MaxLinear PRX126), SFP EEPROM vendor `H-COM`, PN `SPP425H-GAB4`. Other PRX126-based sticks (e.g. the WAS-110) are what pon.wiki's guide uses. |
| Stick firmware | **8311 community firmware v2.8.3** ("basic" variant), see pon.wiki |
| Router | GL.iNet **GL-BE14000**, GL firmware on OpenWrt 21.02, MediaTek MT7988, 10G SFP+ cage |
| Replaced ISP box | yallo **Home Fiber Box 2** = Sagemcom **F5685LGB** |
| Fiber | Wall outlet (OTO) is **SC/APC**, the stick is LC/APC: use an **APC↔APC** (green) adapter. Never mix APC and UPC. |

Stick optics on my line: Rx **−10.1 dBm**, Tx +3.0 dBm, ~55 °C.

## Line facts (Sunrise XGS-PON as sold by yallo)

- The OLT authenticates the ONU by **PON serial number + Registration ID**. A Huawei ONT with only those
  two values cloned (no equipment ID / version spoofing) registered fine, so the other identity fields
  look unenforced. I still set them, see below.
- Internet = **VLAN 131**, plain **DHCP** (no PPPoE), public IPv4. The router does the VLAN tagging.
- Clone the box's **WAN MAC** on the router's WAN interface (removes DHCP MAC pinning as a variable).

## Values to read from your yallo box (while it's still online)

| Value | Where | Note |
|---|---|---|
| Serial `SMBSxxxxxxxx` | sticker on the box | ⚠ the box's web UI shows a `YCEC…` serial. **Use the `SMBS…` one from the sticker.** |
| WAN MAC (HSI) | box web UI → Information | not the LAN/ONT MAC; only shown while the box is online |

**Registration ID** = the WAN MAC as 12 uppercase hex chars, e.g. MAC `A1:B2:C3:D4:E5:F6` → `A1B2C3D4E5F6`.
The 8311 web UI wants it **hex-encoded as ASCII**: `printf %s A1B2C3D4E5F6 | xxd -p` →
`413142324333443445354636`.

## Stick configuration (8311 web UI, https://192.168.11.1)

These are the values on my working stick (shown as the underlying `fw_printenv` names):

| 8311 setting | Value | Note |
|---|---|---|
| `8311_gpon_sn` | `SMBSxxxxxxxx` | sticker serial (vendor ID `SMBS`) |
| `8311_reg_id_hex` | hex-ASCII of the WAN MAC | see above |
| `8311_equipment_id` | `MERCV3X` | from pon.wiki. Older guides say `F5685LGB`; probably not enforced |
| `8311_hw_ver` | `1.0` | |
| `8311_sw_verA` / `B` | `7.8.0-2410.5` | pon.wiki lists 7.8.3; probably not enforced |
| `8311_cp_hw_ver_sync` | `1` | |
| `8311_mib_file` | `/etc/mibs/prx300_1V_bell.ini` | MIB with a **VEIP**, like the ISP box |
| `8311_fix_vlans` | `0` (disabled) | the router does the tagging |
| `8311_iphost_mac` | `68:67:C7:00:00:01` | |

SFP EEPROM: left original (not spoofed to Sagemcom); not needed.

## Router configuration (OpenWrt, GL-BE14000)

On this router the SFP cage is **not** a standalone interface: it's **port 4 of the built-in switch**
(`switch0`, swconfig), with CPU port 5 → `eth1`. So the VLANs are switch VLANs:

| switch VLAN | ports | interface | use |
|---|---|---|---|
| 2 | `4 5t` (untagged towards the stick) | `eth1.2` → `secondwan`, static 192.168.11.3/24 | stick management (192.168.11.1) |
| 131 | `4t 5t` (tagged) | `eth1.131` → `wan`, DHCP, cloned MAC | internet |
| 1 | `0 1 2 3 5t` | `eth1.1` → br-lan | LAN |

```sh
# VLAN 131 through the switch to the stick, tagged
uci set network.vlan_ponwan=switch_vlan
uci set network.vlan_ponwan.device='switch0'
uci set network.vlan_ponwan.vlan='131'
uci set network.vlan_ponwan.ports='4t 5t'

# eth1.131 with the yallo box's WAN MAC
uci set network.ponwan_dev=device
uci set network.ponwan_dev.name='eth1.131'
uci set network.ponwan_dev.macaddr='<box-WAN-MAC>'

# WAN = DHCP on VLAN 131
uci set network.wan.device='eth1.131'
uci set network.wan.proto='dhcp'

# stick management on the untagged VLAN 2 (GL firmware already has vlan_wan = VLAN 2, ports '4 5t')
uci set network.secondwan=interface
uci set network.secondwan.device='eth1.2'
uci set network.secondwan.proto='static'
uci set network.secondwan.ipaddr='192.168.11.3'
uci set network.secondwan.netmask='255.255.255.0'

uci commit network
/etc/init.d/network restart
```

Then add `secondwan` to the **wan** firewall zone (masquerade on) so the LAN can reach the stick's
web UI at 192.168.11.1. IPv6 on the WAN is off in my setup (`wan.ipv6=0`, `wan6` disabled);
DHCPv6 on VLAN 131 is untested.

On routers where the SFP cage is its own interface (no switch), skip the switch VLAN and use
`<sfp-ifname>.131` directly.

## Troubleshooting

- PLOAM state in the stick UI: **O2/O3 (serial-number state)** → identity rejected (check the SMBS
  serial and the Registration ID encoding). **O5 but no IP** → VLAN/MAC problem on the router side.
- **No light / high loss** → check APC connectors end to end; clean them.
- **Don't hammer retries**: too many failed registrations can get the ONU locked out for hours.
- Keep the yallo box as a fallback, and to re-read values.
- **Never** have two ONUs with the same serial on the fiber at the same time.

## Credits

- pon.wiki: "Masquerade as the Sunrise/yallo Home Fiber Box 2 with the WAS-110",
  https://pon.wiki/guides/masquerade-as-the-sunrise-yallo-home-fiber-box-2-with-the-was-110/
- 8311 community firmware, and the hack-gpon / pon.wiki communities.
