#!/usr/bin/env bash
# Reboot the HN8010Ts-20 via the web UI "Save and Reboot" (available to the root/user account).
# Usage: ont_reboot.sh [user] [pass]
set -euo pipefail
ONT=${ONT:-192.168.100.1}; U=${1:-root}; P=${2:?usage: ont_reboot.sh <user> <pass>}
HERE=$(dirname "$0")
SID=$("$HERE/ont_login.sh" "$U" "$P"); sleep 1
C="Cookie=sid=$SID:Language:english:id=1"
# user level (root) uses cfgfileroot.asp; admin (telecomadmin) uses cfgfile.asp
PAGE=cfgfileroot.asp; [ "$U" = telecomadmin ] && PAGE=cfgfile.asp
R="http://$ONT/html/ssmp/cfgfile/$PAGE"
TOK=$(curl -s -m10 -b "$C" -e "http://$ONT/index.asp" "$R" | grep -oE 'hwonttoken"[^>]*value="[0-9a-f]+"|value="[0-9a-f]{40,}"[^>]*hwonttoken' | grep -oE '[0-9a-f]{40,}' | head -1)
sleep 1
curl -s -m10 -o /dev/null -w 'reboot request -> HTTP %{http_code} (000 = connection dropped by reboot = OK)\n' -b "$C" -e "$R" \
  --data "x.X_HW_Token=$TOK" \
  "http://$ONT/html/ssmp/cfgfile/set.cgi?x=InternetGatewayDevice.X_HW_DEBUG.SSP.DBSave&y=InternetGatewayDevice.X_HW_DEBUG.SMP.DM.ResetBoard&RequestFile=html/ssmp/cfgfile/$PAGE" || true
