#!/usr/bin/env bash
# Log into the Huawei HN8010Ts-20 web UI (CfgMode COMMON5 → base64 password path).
# Usage: ont_login.sh <user> <password>   → prints the session sid on stdout.
# Use it as cookie:  -b "Cookie=sid=<sid>:Language:english:id=1"
# WARNING: 3 failed logins lock the UI (errloginlockNum=3).
set -euo pipefail
ONT=${ONT:-192.168.100.1}; U=$1; P=$2
TOKEN=$(curl -s -m5 -X POST "http://$ONT/asp/GetRandCount.asp" | tr -d '\r\n\357\273\277')
sleep 1   # firmware rejects logins fired too fast after the token request
curl -s -m10 -o /dev/null -b "Cookie=body:Language:english:id=-1" \
  --data-urlencode "UserName=$U" \
  --data-urlencode "PassWord=$(printf %s "$P" | base64 -w0)" \
  --data-urlencode "Language=english" \
  --data-urlencode "x.X_HW_Token=$TOKEN" \
  -D - "http://$ONT/login.cgi" | grep -oP 'sid=\K[0-9a-f]+' || { echo "login failed" >&2; exit 1; }
