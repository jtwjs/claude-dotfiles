# 자주 치는 명령 alias. sync.sh가 ~/.config/zsh/aliases.zsh에 두고 ~/.zshrc가 source 한다.
# git alias는 두지 않는다(oh-my-zsh git 플러그인이 준다). 표는 README.md 「셸 alias」.

# Claude Code 새 세션을 연다
alias c='claude'
# 지난 세션 목록에서 골라 이어서 연다
alias cr='claude --resume'
# 이 폴더의 가장 최근 세션을 바로 이어서 연다 (시스템 C 컴파일러 cc를 대화형 셸에서 가린다. 원래 cc는 `command cc`)
alias cc='claude -c'
# herdr 지휘 자리 진행판을 한 번 본다
alias sv='python3 ~/.config/herdr/seat/seat.py view'
# 지휘 세션용 진행판을 띄운다. 2초마다 갱신하고 15분 조용하면 알린다
alias sb='python3 ~/.config/herdr/seat/seat.py board --conductor conductor --timeout-min 15 --interval 2'
# 폴더의 .nvmrc에 적힌 Node 버전으로 바꾼다
alias nu='nvm use'
# 모노레포에서 패키지 하나만 골라 pnpm 명령을 돌린다
alias pf='pnpm --filter'
