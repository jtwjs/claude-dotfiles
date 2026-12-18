#!/usr/bin/env bash
# Claude Code 사용자 환경 양방향 동기화.
#   ./sync.sh          이 맥 → 레포(export) → 변경 없으면 pull → 레포 → 이 맥(import)
#   ./sync.sh --first  새 맥 첫 설치. export 를 건너뛰고 받기만 한다
#   ./sync.sh --yes    실행되는 설정 변경 확인(y/N)을 묻지 않고 적용한다. 자동 실행(launchd/sync-auto.sh)용
# 레포에 넣는 범위·이유는 README.md 참고.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
FIRST=0
YES=0
for arg in "$@"; do
  case "$arg" in
    --first) FIRST=1 ;;
    --yes) YES=1 ;;
    *) echo "✋ 모르는 인자: $arg (쓸 수 있는 것: --first · --yes)" >&2; exit 2 ;;
  esac
done

# 같은 레포에서 둘이 겹쳐 돌면 export · .pending 을 서로 덮는다. 먼저 잡은 쪽만 돈다.
# 잠금은 폴더(mkdir은 원자적) + 잡은 pid. 바쁘면 종료 75(성공 0과 구별해 자동 받기가 「받기 끝」으로 적지 않게).
# 남은 잠금(SIGKILL · 전원 차단)은 넘겨받는다: pid가 sync.sh가 아니거나(죽음 · 재부팅 뒤 재사용) pid 없이 1분이 지났을 때.
# 남은 잠금을 둘이 같은 순간 넘겨받으면 둘 다 돌 수 있다(드묾, 받아들임).
LOCK="$REPO/.sync.lock"
take_lock() { mkdir "$LOCK" 2>/dev/null && echo $$ > "$LOCK/pid"; }
busy() { echo "ℹ️  다른 sync.sh가 돌고 있어 끝냅니다${1-}"; exit 75; }
if ! take_lock; then
  holder="$(cat "$LOCK/pid" 2>/dev/null || true)"
  if [ -z "$holder" ]; then
    [ -n "$(find "$LOCK" -maxdepth 0 -mmin +1 2>/dev/null)" ] || busy   # 막 잡혀 pid를 쓰기 전일 수 있다
  elif ps -p "$holder" -o command= 2>/dev/null | grep -q 'sync\.sh'; then
    busy "(pid $holder)"
  fi
  rm -rf "$LOCK"
  take_lock || busy
fi
trap '[ "$(cat "$LOCK/pid" 2>/dev/null)" = "$$" ] && rm -rf "$LOCK"' EXIT   # 내 잠금만 푼다
C="$HOME/.claude"
A="$HOME/.agents"
CCS="$HOME/.config/ccstatusline"
STATUS_SCRIPTS="statusline-5hr-segment.sh statusline-skill-hints.sh statusline-sdd.py statusline-session-name.sh"   # ccstatusline custom-command 가 부르는 스크립트
EXTRA_FILES="bin/daily-hub daily-hub.json"   # 하루 마감 페이지 래퍼·설정(claude-harness scripts/daily-hub). 2026-10-18
MY_SKILL_SKIP="synced aside-browser herdr"   # 계정 동기화 · Aside 앱 관리 · 설치된 herdr가 정본(받기 단계가 만든다) → 옮기지 않음
# herdr · Ghostty 설정 · 지휘 자리 스크립트 · 셸 alias. 레포 → ~/.config 받기만 한다(레포가 정본, export하지 않는다).
# ~/.config/herdr 에는 소켓 · 로그 · 세션 파일이 있어 폴더를 통째로 지우거나 덮지 않고 이 파일들만 쓴다.
CONFIG_FILES="herdr/config.toml herdr/seat/seat.py ghostty/config.ghostty zsh/aliases.zsh"

die() { echo "✋ $*" >&2; exit 1; }

# herdr 스킬은 설치된 herdr의 `herdr --skill` 출력으로 만든다(herdr를 올려도 스킬이 낡지 않게).
# 출력이 이상하면 기존 파일을 지킨다. $C만 쓴다(테스트가 이 함수만 떼어 C=<임시>로 돈다).
# >>> herdr-skill
herdr_skill() {
  if ! command -v herdr >/dev/null 2>&1; then
    echo "ℹ️ herdr가 없어 herdr 스킬을 건너뛴다"
    return 0
  fi
  local out
  if out="$(herdr --skill 2>/dev/null)" && [ "${out:0:3}" = "---" ]; then
    mkdir -p "$C/skills/herdr"
    printf '%s\n' "$out" > "$C/skills/herdr/SKILL.md"
  else
    echo "⚠️ herdr --skill 출력이 이상해 herdr 스킬을 그대로 둔다"
  fi
}
# <<< herdr-skill

# ~/.zshrc 에 alias 파일을 부르는 줄이 없으면 받기 때 이 줄을 한 번만 끝에 더한다(있으면 건드리지 않는다).
# 테스트(herdr/seat/test_sync_zshrc.py)가 이 블록만 떼어 HOME=<임시>로 돈다.
# >>> zshrc-alias
ZSHRC="$HOME/.zshrc"
ALIAS_SRC='[ -f "$HOME/.config/zsh/aliases.zsh" ] && source "$HOME/.config/zsh/aliases.zsh"'
zshrc_has_alias() { grep -qsF ".config/zsh/aliases.zsh" "$ZSHRC"; }
zshrc_add_alias() { zshrc_has_alias || printf '\n%s\n' "$ALIAS_SRC" >> "$ZSHRC"; }
# <<< zshrc-alias

# ── 1. 도구 확인 ─────────────────────────────────────────────
missing=()
for t in git python3 jq bun ccstatusline claude; do
  command -v "$t" >/dev/null 2>&1 || missing+=("$t")
done
if [ ${#missing[@]} -gt 0 ]; then
  echo "  brew install jq oven-sh/bun/bun"
  echo "  bun add -g ccstatusline@2.2.19"
  echo "  Claude Code: https://code.claude.com/docs/en/setup"
  die "필요한 도구가 없습니다: ${missing[*]}"
fi

# settings.json 처리는 python 한 곳에서 한다. 모드: export | import
settings_py() {
  python3 -I - "$@" <<'PY'
import json, os, sys, re

mode, repo = sys.argv[1], sys.argv[2]
home = os.environ["HOME"]
C = os.path.join(home, ".claude")
CCS = os.path.join(home, ".config", "ccstatusline", "settings.json")
CJ = os.path.join(home, ".claude.json")

# 레포에 넣는 settings.json 키 (허용 목록). 이 밖의 키는 각 맥에 그대로 남는다
KEEP = ["model", "effortLevel", "modelSettings", "tui", "statusLine", "hooks",
        "enabledPlugins", "extraKnownMarketplaces", "permissions",
        "includeCoAuthoredBy", "inputNeededNotifEnabled", "agentPushNotifEnabled", "outputStyle"]
SENSITIVE = ["hooks", "permissions", "enabledPlugins", "extraKnownMarketplaces"]

def load(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except FileNotFoundError:
        return default

def dump(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n")

def walk(obj, fn):
    if isinstance(obj, dict):
        return {k: walk(v, fn) for k, v in obj.items()}
    if isinstance(obj, list):
        return [walk(v, fn) for v in obj]
    return fn(obj) if isinstance(obj, str) else obj

home_re = re.compile(re.escape(home) + r"(?=/|$)")
to_ph = lambda o: walk(o, lambda s: home_re.sub("__HOME__", s))
from_ph = lambda o: walk(o, lambda s: s.replace("__HOME__", home))

def prune_hooks(hooks):
    """빈 묶음·이벤트를 지운 hooks 를 돌려준다"""
    out = {}
    for ev, groups in (hooks or {}).items():
        for g in groups:
            if g.get("hooks"):
                out.setdefault(ev, []).append(g)
    return out

if mode == "export":
    s = load(os.path.join(C, "settings.json"), {})
    out = {k: s[k] for k in KEEP if k in s}
    if "hooks" in out:
        out["hooks"] = prune_hooks(out["hooks"])
    dump(os.path.join(repo, "claude/settings.json"), to_ph(out))
    if os.path.exists(CCS):
        dump(os.path.join(repo, "ccstatusline/settings.json"), to_ph(load(CCS)))
    MCP_LOCAL_ONLY = {"idea"}   # 이 맥의 IDE 전용 로컬 주소라 옮기지 않는다
    mcp = {k: v for k, v in ((load(CJ, {}) or {}).get("mcpServers", {})).items() if k not in MCP_LOCAL_ONLY}
    dump(os.path.join(repo, "claude/mcp-servers.json"), to_ph(mcp))

elif mode == "import":
    # 결과를 .pending/ 에 쓰고, 민감 키가 바뀌었으면 그 목록을 남긴다. 적용은 bash 가 확인 뒤 한다
    pend = os.path.join(repo, ".pending")
    os.makedirs(pend, exist_ok=True)
    r = from_ph(load(os.path.join(repo, "claude/settings.json"), {}))
    local = load(os.path.join(C, "settings.json"), {}) or {}
    l_mine = prune_hooks(local.get("hooks"))
    changed = []
    for k in SENSITIVE:
        before = l_mine if k == "hooks" else local.get(k)
        if (before or None) != (r.get(k) or None):
            changed.append(k)
            print(f"── {k} 변경 ──")
            print("  지금:", json.dumps(before, ensure_ascii=False, sort_keys=True)[:1500])
            print("  레포:", json.dumps(r.get(k), ensure_ascii=False, sort_keys=True)[:1500])
    new = dict(local)
    for k in KEEP:
        if k in r:
            new[k] = r[k]
    with open(os.path.join(pend, "settings.json"), "w") as f:
        f.write(json.dumps(new, indent=2, ensure_ascii=False) + "\n")

    rc = os.path.join(repo, "ccstatusline/settings.json")
    if os.path.exists(rc):
        rcs = from_ph(load(rc))
        if load(CCS) != rcs:
            changed.append("ccstatusline")
            print("── ccstatusline 위젯 변경 ──")
        dump(os.path.join(pend, "ccstatusline.json"), rcs)

    # MCP: 이 맥에 없는 서버만 등록 대상. 이미 있는데 다르면 알리기만 한다
    rm = from_ph(load(os.path.join(repo, "claude/mcp-servers.json"), {}))
    lm = (load(CJ, {}) or {}).get("mcpServers", {})
    with open(os.path.join(pend, "mcp-add.tsv"), "w") as f:
        for name, cfg in rm.items():
            if name not in lm:
                changed.append("mcp:" + name)
                print(f"── MCP 서버 추가: {name} ──\n  ", json.dumps(cfg, ensure_ascii=False))
                f.write(name + "\t" + json.dumps(cfg, ensure_ascii=False) + "\n")
            elif lm[name] != cfg:
                print(f"⚠️  MCP {name} 설정이 레포와 다릅니다. 손으로 확인하세요(자동 변경 안 함)")
    with open(os.path.join(pend, "changed"), "w") as f:
        f.write("".join(c + "\n" for c in changed))
PY
}

# ── 2. export ───────────────────────────────────────────────
if [ $FIRST -eq 0 ]; then
  settings_py export "$REPO"
  cp "$C/CLAUDE.md" "$REPO/claude/CLAUDE.md"
  for s in $STATUS_SCRIPTS; do cp "$C/$s" "$REPO/claude/$s"; done
  rm -rf "$REPO/claude/output-styles"
  [ -d "$C/output-styles" ] && cp -R "$C/output-styles" "$REPO/claude/output-styles"
  for x in $EXTRA_FILES; do [ -f "$C/$x" ] && mkdir -p "$(dirname "$REPO/claude/$x")" && cp "$C/$x" "$REPO/claude/$x"; done
  rm -rf "$REPO/claude/skills" && mkdir -p "$REPO/claude/skills"
  for d in "$C"/skills/*/; do
    n="$(basename "$d")"
    [ -L "${d%/}" ] && continue                         # npx skills 링크는 agents/ 쪽으로
    case " $MY_SKILL_SKIP " in *" $n "*) continue ;; esac
    cp -R "${d%/}" "$REPO/claude/skills/$n"
  done
  rm -rf "$REPO/agents" && mkdir -p "$REPO/agents"
  cp -R "$A/skills" "$REPO/agents/skills"
  [ -f "$A/.skill-lock.json" ] && cp "$A/.skill-lock.json" "$REPO/agents/skill-lock.json"
  find "$REPO" -name .DS_Store -not -path "*/.git/*" -delete
  # >>> secret-scan: 비밀값·회사 식별자 검사(실제 키 모양만). 회사 식별자는 공개 레포라 여기 적지 않고 레포 밖 목록(한 줄에 정규식 하나)에서 읽는다. herdr/seat/test_sync_scan.py가 이 줄부터 <<< 표시까지 떼어 돈다
  pat='sk-ant-|ghp_|github_pat_|gho_|AKIA[0-9A-Z]{16}|xox[abp]-|PRIVATE KEY'
  co="$HOME/.config/claude-dotfiles/company-patterns"; [ -f "$co" ] || { echo "ℹ️  $co 가 없어 회사 식별자 검사만 건너뜁니다"; co=/dev/null; }
  [ "$co" = /dev/null ] || { [ -s "$co" ] && ! grep -qE $'^$|^[[:space:]]|[[:space:]]$|\r|\xef\xbb\xbf' "$co"; } || die "$co 가 비었거나 빈 줄 · 줄 앞뒤 공백 · CR · BOM이 있습니다(보이지 않는 글자는 그 패턴을 조용히 끕니다). 한 줄에 정규식 하나로 고치세요"
  rc=0; hits="$(grep -rEn -e "$pat" -f "$co" "$REPO" --exclude-dir=.git --exclude-dir=.pending --exclude=sync.sh --exclude=README.md)" || rc=$?
  [ "$rc" -le 1 ] || die "검사 grep이 실패했습니다(rc=$rc). 위 grep 오류 줄의 파일을 확인하세요(목록 파일이면 정규식 · 읽기 권한)"   # 오류(2)를 「걸린 것 없음」(1)으로 읽으면 비밀값 검사까지 꺼진다
  [ "$rc" -eq 1 ] || { echo "$hits" | cut -c1-200; die "비밀값 또는 회사 식별자로 보이는 문자열이 있습니다. 위 파일을 확인한 뒤 다시 실행하세요"; }   # <<< secret-scan
fi

# ── 3. 변경 검사 ─────────────────────────────────────────────
cd "$REPO"
if [ -n "$(git status --porcelain -- . ':!.pending')" ]; then
  git status --short -- . ':!.pending'
  die "이 맥의 변경이 레포에 반영됐습니다. git diff 로 확인 → commit·push 후 다시 ./sync.sh"
fi

# ── 4. pull ─────────────────────────────────────────────────
if git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1; then
  git pull --rebase --ff-only --quiet || die "pull 실패. 충돌을 해결한 뒤 다시 실행하세요"
else
  echo "ℹ️  upstream 이 없어 pull 을 건너뜁니다"
fi

# ── 5. import ───────────────────────────────────────────────
for f in "$C/settings.json" "$CCS/settings.json" "$C/CLAUDE.md" "$ZSHRC" $(for x in $CONFIG_FILES; do printf '%s ' "$HOME/.config/$x"; done); do
  [ -L "$f" ] && die "$f 가 심볼릭 링크입니다. 이 스크립트는 복사 방식만 지원합니다"
done

settings_py import "$REPO"
P="$REPO/.pending"
for s in $STATUS_SCRIPTS; do
  cmp -s "$REPO/claude/$s" "$C/$s" 2>/dev/null \
    || { echo "── $s 변경 ──"; echo "$s" >> "$P/changed"; }
done
for f in $CONFIG_FILES; do
  if ! cmp -s "$REPO/$f" "$HOME/.config/$f" 2>/dev/null; then
    echo "── $f 변경 ──"
    [ -f "$HOME/.config/$f" ] && { diff -u "$HOME/.config/$f" "$REPO/$f" | head -40 || true; }
    echo "$f" >> "$P/changed"
  fi
done
if ! zshrc_has_alias; then
  echo "── ~/.zshrc 끝에 alias source 줄 추가 ──"
  echo "  $ALIAS_SRC"
  echo "zshrc" >> "$P/changed"
fi

if [ -s "$P/changed" ]; then
  echo
  echo "위 항목(실행되는 설정)이 바뀝니다: $(tr '\n' ' ' < "$P/changed")"
  if [ $YES -eq 1 ]; then
    echo "--yes: 확인 없이 적용합니다"
  else
    read -r -p "적용할까요? [y/N] " ans < /dev/tty
    [ "$ans" = "y" ] || { rm -rf "$P"; die "취소했습니다. 이 맥은 그대로입니다"; }
  fi
fi

BK="$C/backups/dotfiles-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BK" && chmod 700 "$BK"
for f in "$C/settings.json" "$CCS/settings.json" "$C/CLAUDE.md" $(for s in $STATUS_SCRIPTS; do printf '%s ' "$C/$s"; done) \
         "$ZSHRC" $(for x in $CONFIG_FILES; do printf '%s ' "$HOME/.config/$x"; done); do
  [ -f "$f" ] && cp "$f" "$BK/" || true
done

mkdir -p "$C/skills" "$CCS" "$A/skills"
cp "$P/settings.json" "$C/settings.json"
[ -f "$P/ccstatusline.json" ] && cp "$P/ccstatusline.json" "$CCS/settings.json"
cp "$REPO/claude/CLAUDE.md" "$C/CLAUDE.md"
[ -d "$REPO/claude/output-styles" ] && mkdir -p "$C/output-styles" && cp "$REPO"/claude/output-styles/*.md "$C/output-styles/"
for x in $EXTRA_FILES; do [ -f "$REPO/claude/$x" ] && mkdir -p "$(dirname "$C/$x")" && cp "$REPO/claude/$x" "$C/$x"; done
[ -f "$C/bin/daily-hub" ] && chmod +x "$C/bin/daily-hub"
for s in $STATUS_SCRIPTS; do
  cp "$REPO/claude/$s" "$C/$s" && chmod +x "$C/$s"
done
for f in $CONFIG_FILES; do
  mkdir -p "$(dirname "$HOME/.config/$f")" && cp "$REPO/$f" "$HOME/.config/$f"
done
chmod +x "$HOME/.config/herdr/seat/seat.py"
zshrc_add_alias

for d in "$REPO"/claude/skills/*/; do
  n="$(basename "$d")"
  rm -rf "$C/skills/$n" && cp -R "${d%/}" "$C/skills/$n"
done
for d in "$REPO"/agents/skills/*/; do
  n="$(basename "$d")"
  rm -rf "$A/skills/$n" && cp -R "${d%/}" "$A/skills/$n"
  [ -e "$C/skills/$n" ] || ln -s "../../.agents/skills/$n" "$C/skills/$n"   # 이미 실폴더면 그쪽이 정본
done
herdr_skill
[ -f "$REPO/agents/skill-lock.json" ] && cp "$REPO/agents/skill-lock.json" "$A/.skill-lock.json"

while IFS=$'\t' read -r name cfg; do
  [ -n "$name" ] && claude mcp add-json --scope user "$name" "$cfg"
done < "$P/mcp-add.tsv"

if grep -rqs "__HOME__" "$C/settings.json" "$CCS/settings.json"; then
  die "__HOME__ 자리표시가 남았습니다. 백업: $BK"
fi
rm -rf "$P"

# ── 6. 안내 ─────────────────────────────────────────────────
echo "✅ 완료 (백업: $BK)"
echo "   1) Claude Code 를 재시작하세요. 플러그인은 첫 세션에서 자동으로 받습니다(안 보이면 /reload-plugins)"
echo "   2) /status 로 설정 출처를 확인하세요. 회사 managed 정책이 있으면 일부 키는 그쪽이 이깁니다"
