#!/usr/bin/env bash
# Run the web UI "Fault Info Collection" as admin and download the bundle.
# Usage: fault_collect.sh <outfile> [FaultCmdParams] [FaultType]
# The collector (collect_exe) runs as root and executes SHELL:/WAP: commands from /etc/wap/collect/ssmp_collect.
set -uo pipefail
ONT=${ONT:-192.168.100.1}; OUT=$1; FCP=${2:--1}; FT=${3:--1}
HERE=$(dirname "$0"); USER_=${ADMIN_USER:-telecomadmin}; PASS_=${ADMIN_PASS:?set ADMIN_PASS}
SID=$("$HERE/ont_login.sh" "$USER_" "$PASS_") || exit 1
C="Cookie=sid=$SID:Language:english:id=1"; R="http://$ONT/html/ssmp/collect/collectInfo.asp"
tok(){ curl -s -m10 -b "$C" -e "http://$ONT/index.asp" "$R" | grep -oE 'hwonttoken"[^>]*value="[0-9a-f]+"|value="[0-9a-f]{40,}"[^>]*hwonttoken' | grep -oE '[0-9a-f]{40,}' | head -1; }
sleep 1; T=$(tok); sleep 1
curl -s -m20 -b "$C" -e "$R" -o /dev/null -w "collect start: %{http_code}\n" \
  --data-urlencode "FaultCmdParams=$FCP" --data-urlencode "FaultType=$FT" --data-urlencode "x.X_HW_Token=$T" \
  "http://$ONT/html/ssmp/collect/collectFaultInfo.cgi?RequestFile=html/ssmp/collect/collectInfo.asp"
for i in $(seq 1 60); do sleep 3
  st=$(curl -s -m5 -b "$C" -e "$R" -X POST "http://$ONT/html/ssmp/common/getCollectStatus.asp" | tr -dc '0-9')
  pr=$(curl -s -m5 -b "$C" -e "$R" -X POST "http://$ONT/html/ssmp/common/getCollectProgress.asp" | tr -dc '0-9')
  [ "$pr" = "100" ] || [ "$st" = "2" ] && break
  [ "$st" = "0" ] && [ $i -gt 3 ] && { echo "collector idle (status 0) at t=$((i*3))s"; break; }
done; echo "status=$st progress=$pr after ~$((i*3))s"
sleep 1; T=$(tok); sleep 1; curl -s -m10 -b "$C" -e "$R" -o /dev/null "http://$ONT/html/ssmp/common/StartFileLoad.asp"; sleep 1
curl -s -m120 -b "$C" -e "$R" --data "x.X_HW_Token=$T" -o "$OUT" -w "download: %{http_code} %{size_download}B\n" \
  "http://$ONT/html/ssmp/collect/colleInfodown.cgi?FileType=fault&RequestFile=html/ssmp/collect/collectInfo.asp"
