#!/usr/bin/env bash
# dotfiles main이 원격에서 앞서 있으면 이 맥이 스스로 받는다(launchd local.claude-dotfiles.sync가 부른다).
#   원격 = 이 맥  → 아무것도 하지 않는다(기록도 남기지 않는다)
#   원격이 앞섬  → ./sync.sh --yes (export → 변경 검사 → pull → import. 확인 y/N만 건너뛴다)
#   실패         → 맥 알림 + 기록. 같은 실패가 이어지면 알림은 한 번만
# 이 스크립트는 커밋 · push를 하지 않는다. 내보내기 멈춤(이 맥 변경이 레포에 없음)은 사람이 푼다.
# 기록: ~/Library/Logs/claude-dotfiles-sync.log   설치: README.md 「자동 받기」
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOGDIR="$HOME/Library/Logs"
LOG="$LOGDIR/claude-dotfiles-sync.log"
LAST="$LOGDIR/claude-dotfiles-sync.last-fail"   # 마지막으로 알린 실패 글(같은 글이면 다시 알리지 않는다)
# launchd의 PATH는 /usr/bin:/bin:/usr/sbin:/sbin 뿐이다. sync.sh가 찾는 도구(jq · bun · ccstatusline · claude)의 자리를
# 앞에 더한다. 손으로 돌릴 때와 같은 git · python3(Homebrew)가 잡히게 한다
export PATH="$HOME/.local/bin:$HOME/.bun/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

log() { mkdir -p "$LOGDIR" && printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"; }

fail() {   # fail <알림 글>  — 기록하고, 지난번과 다른 글이면 알린다. 종료 1
  local msg="$1"
  log "실패: $msg"
  if [ "$(cat "$LAST" 2>/dev/null || true)" != "$msg" ]; then
    # 글은 osascript 인자로 넘긴다(스크립트 글에 끼워 넣으면 따옴표가 든 글이 AppleScript로 읽힌다)
    osascript -e 'on run argv' -e 'display notification (item 1 of argv) with title "dotfiles 자동 받기"' -e 'end run' \
      "$msg" >/dev/null 2>&1 || log "알림을 띄우지 못했습니다"
    printf '%s' "$msg" > "$LAST"
  fi
  exit 1
}

cd "$REPO" || fail "레포 폴더로 들어가지 못했습니다: $REPO"

# 원격에 닿지 못하면(오프라인 등) 알리지 않는다. 노트북은 자주 오프라인이라 알림이 쌓이기만 한다
if ! out="$(git fetch --quiet origin main 2>&1)"; then
  log "fetch 실패(알리지 않음): $(printf '%s' "$out" | head -1)"
  exit 0
fi
git merge-base --is-ancestor origin/main HEAD 2>/dev/null && exit 0   # 원격이 같거나 이 맥이 앞섬

branch="$(git symbolic-ref --short -q HEAD || echo '(분리된 HEAD)')"
[ "$branch" = "main" ] || fail "레포가 main이 아니라($branch) 받지 않았습니다: $REPO"
# sync.sh export는 레포의 claude/ · agents/를 이 맥 것으로 덮는다. 커밋 안 된 수정이 있으면 말없이 사라지므로 받지 않는다
dirty="$(git status --porcelain 2>&1)" || fail "git status 실패: $(printf '%s' "$dirty" | head -1)"
[ -z "$dirty" ] || fail "레포 작업 트리에 커밋 안 된 변경이 있어 받지 않았습니다: $(printf '%s' "$dirty" | head -1)"

log "원격 main이 앞서 받습니다: $(git rev-parse --short HEAD) → $(git rev-parse --short origin/main)"
out="$("$REPO/sync.sh" --yes 2>&1)"; rc=$?
printf '%s\n' "$out" >> "$LOG"
if [ "$rc" -eq 0 ]; then
  log "받기 끝"
  rm -f "$LAST"
  exit 0
fi
if [ "$rc" -eq 75 ] && printf '%s' "$out" | grep -q '다른 sync.sh가 돌고'; then   # 다음 주기에 다시 본다. 다른 명령의 우연한 75는 실패로 둔다
  log "건너뜀: 다른 sync.sh가 돌고 있습니다"
  exit 0
fi

why="$(printf '%s\n' "$out" | grep '✋' | tail -1 | cut -c1-160)"
[ -n "$why" ] || why="$(printf '%s\n' "$out" | tail -1 | cut -c1-160)"
case "$why" in
  *"이 맥의 변경이 레포에 반영됐습니다"*) label="내보내기 멈춤(이 맥 변경을 commit·push해야 받습니다)" ;;
  *"pull 실패"*) label="pull 실패" ;;
  *"비밀값"*|*"회사 식별자"*|*"검사 grep"*) label="비밀값 검사" ;;
  *) label="sync.sh 실패(종료 $rc)" ;;
esac
fail "$label: $why"
