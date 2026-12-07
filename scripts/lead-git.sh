#!/usr/bin/env bash
# OpenCode lead için dar Git arayüzü. Yalnız aşağıdaki işlemleri ve argümanları kabul eder;
# başka her şey reddedilir. Merge, dal silme, force push ve geçmiş yeniden yazma yoktur.
#
#   bash scripts/lead-git.sh branch <yeni-dal> <taban>          yerel dal oluştur (geçme)
#   bash scripts/lead-git.sh branch --switch <yeni-dal> <taban> yerel dal oluştur ve geç
#   bash scripts/lead-git.sh push                               mevcut dal -> origin/<aynı ad>
#   bash scripts/lead-git.sh pr <hedef-dal> <başlık> <gövde>    pushlanmış mevcut daldan PR aç
#   bash scripts/lead-git.sh issue create <etiket> <başlık> <gövde> issue aç (should-fix|follow-up)
#   bash scripts/lead-git.sh issue list [<etiket>]              açık issue'ları listele
#   bash scripts/lead-git.sh issue comment <no> <gövde>         issue'ya yorum yaz
#   bash scripts/lead-git.sh issue close <no> [<yorum>]         issue kapat
#   bash scripts/lead-git.sh label ensure                       sabit etiketler yoksa oluştur
#
# Kurallar docs/WORKFLOW.md “Lead Git yazma arayüzü (KARAR)” bölümündedir.
set -euo pipefail

die() { echo "lead-git: HATA: $*" >&2; exit 1; }
usage() {
  echo "Kullanım: bash scripts/lead-git.sh branch [--switch] <yeni-dal> <taban> | push |" \
       "pr <hedef-dal> <başlık> <gövde> | issue create <etiket> <başlık> <gövde> |" \
       "issue list [<etiket>] | issue comment <no> <gövde> | issue close <no> [<yorum>] |" \
       "label ensure" >&2
  exit 2
}

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
export GIT_TERMINAL_PROMPT=0 GH_PROMPT_DISABLED=1

# Ad yalnız ASCII harf/rakam . _ - / ; ilk karakter tire değil; git ref kurallarına da uymalı.
valid_name() {
  [[ $1 =~ ^[A-Za-z0-9._/][A-Za-z0-9._/-]*$ ]] || return 1
  git check-ref-format --branch "$1" >/dev/null 2>&1
}

current_branch() {
  local b
  b="$(git symbolic-ref --quiet --short HEAD)" || die "detached HEAD; dal belirsiz"
  valid_name "$b" || die "mevcut dal adı izinli biçimde değil: $b"
  printf '%s' "$b"
}

require_clean() {
  local out
  out="$(git status --porcelain --untracked-files=normal)" || die "git status başarısız"
  [[ -z $out ]] || die "çalışma ağacı temiz değil"
}

require_origin() {
  git config --get remote.origin.url >/dev/null || die "origin remote'u yok"
}

# Etkin gönderim hedefi (pushurl/pushInsteadOf dahil) tek olmalı ve origin'in okuma
# adresiyle aynı olmalı; aksi halde push başka bir depoya gidebilir.
require_single_push_target() {
  local fetch push
  fetch="$(git remote get-url --all origin)" || die "origin adresi okunamadı"
  push="$(git remote get-url --push --all origin)" || die "origin gönderim adresi okunamadı"
  [[ -n $fetch && $fetch != *$'\n'* ]] || die "origin okuma adresi tek değil"
  [[ $push == "$fetch" ]] \
    || die "origin gönderim hedefi tek ve okuma adresiyle aynı değil; hedef belirsiz"
}

remote_sha() {  # origin üzerindeki refs/heads/<dal> SHA'sı; yoksa boş
  local out
  out="$(git ls-remote --heads origin "refs/heads/$1")" || die "origin okunamadı"
  printf '%s' "${out%%[[:space:]]*}"
}

github_repo() {  # origin URL'sinden OWNER/REPO
  local url path
  url="$(git config --get remote.origin.url)"
  case "$url" in
    git@github.com:*) path="${url#git@github.com:}" ;;
    ssh://git@github.com/*) path="${url#ssh://git@github.com/}" ;;
    https://github.com/*) path="${url#https://github.com/}" ;;
    *) die "origin bir GitHub deposu değil" ;;
  esac
  path="${path%.git}"
  [[ $path =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || die "origin deposu çözülemedi"
  printf '%s' "$path"
}

cmd_branch() {
  local switch=0
  if [[ ${1-} == --switch ]]; then switch=1; shift; fi
  [[ $# -eq 2 ]] || usage
  local name=$1 base=$2 sha
  valid_name "$name" || die "dal adı izinli biçimde değil: $name"
  valid_name "$base" || die "taban izinli biçimde değil: $base"
  require_clean
  git show-ref --verify --quiet "refs/heads/$name" && die "yerel dal zaten var: $name"
  sha="$(git rev-parse --verify --quiet --end-of-options "$base^{commit}")" \
    || die "taban bulunamadı: $base"
  if (( switch )); then
    git switch --no-guess --no-track --no-overwrite-ignore -c "$name" "$sha"
  else
    git branch --no-track "$name" "$sha"
    echo "Dal oluşturuldu: $name ($base, ${sha:0:12}); geçilmedi."
  fi
}

cmd_push() {
  [[ $# -eq 0 ]] || usage
  require_origin
  require_single_push_target
  local b remote merge
  b="$(current_branch)"
  remote="$(git config --get "branch.$b.remote" || true)"
  merge="$(git config --get "branch.$b.merge" || true)"
  if [[ -n $remote && $remote != origin ]] || [[ -n $merge && $merge != "refs/heads/$b" ]]; then
    die "dalın upstream'i başka hedefi gösteriyor ($remote $merge); hedef belirsiz"
  fi
  # Açık, + içermeyen refspec: force yok, etiket yok, yalnız bu dal.
  git push --no-follow-tags --recurse-submodules=no origin "refs/heads/$b:refs/heads/$b"
}

cmd_pr() {
  [[ $# -eq 3 ]] || usage
  local base=$1 title=$2 body=$3 b repo local_sha rsha
  valid_name "$base" || die "hedef dal izinli biçimde değil: $base"
  [[ -n ${title//[[:space:]]/} ]] || die "başlık boş"
  [[ -n ${body//[[:space:]]/} ]] || die "gövde boş"
  require_origin
  repo="$(github_repo)"
  b="$(current_branch)"
  [[ $b != "$base" ]] || die "mevcut dal ile hedef dal aynı: $b"
  local_sha="$(git rev-parse --verify HEAD)"
  rsha="$(remote_sha "$b")"
  [[ -n $rsha ]] || die "$b origin'e gönderilmemiş; PR için önce kullanıcı push istemeli"
  [[ $rsha == "$local_sha" ]] \
    || die "origin/$b yerel HEAD ile aynı değil; push kendiliğinden yapılmaz"
  [[ -n "$(remote_sha "$base")" ]] || die "hedef dal origin'de yok: $base"
  gh pr create --repo "$repo" --base "$base" --head "$b" --title "$title" --body "$body"
}

# Issue/etiket: yalnız bu sabit etiketler; silme, düzenleme, taşıma ve başka etiket yok.
LABELS=(should-fix follow-up)
label_color() { case $1 in should-fix) echo d93f0b ;; follow-up) echo 0e8a16 ;; esac; }
label_desc() {
  case $1 in
    should-fix) echo "Non-blocking real issue (review should-fix)" ;;
    follow-up) echo "Verification gap or follow-up" ;;
  esac
}
valid_label() { local l; for l in "${LABELS[@]}"; do [[ $1 == "$l" ]] && return 0; done; return 1; }
valid_number() { [[ $1 =~ ^[1-9][0-9]{0,6}$ ]]; }
nonblank() { [[ -n ${1//[[:space:]]/} ]]; }

# Issue/etiket hedefi: host açıkça github.com; ortamdaki GH_HOST başka hosta yönlendiremez.
GH_HOST_FIXED=github.com
gh_target() {
  local r
  r="$(github_repo)" || exit 1
  printf '%s/%s' "$GH_HOST_FIXED" "$r"
}

# comment/close FindIssueOrPR kullanır; yazmadan önce numaranın aynı sabit hedefte gerçek
# issue olduğunu salt-okunur doğrula. PR, hata, boş veya farklı URL'de dur.
require_real_issue() {  # <no> <OWNER/REPO>
  local n=$1 repo=$2 url expected
  url="$(gh issue view "$n" --repo "$GH_HOST_FIXED/$repo" --json url --jq .url)" \
    || die "issue #$n okunamadı; yazılmadı"
  expected="https://$GH_HOST_FIXED/$repo/issues/$n"
  # Bash 3.2 uyumlu harf duyarsız tam eşitlik; nocasematch alt kabukta kalır, sağ taraf
  # tırnaklı olduğundan desen değil literal metindir.
  ( shopt -s nocasematch; [[ $url == "$expected" ]] ) \
    || die "#$n $GH_HOST_FIXED/$repo üzerinde issue olarak doğrulanamadı (${url:-boş}); yazılmadı"
}

cmd_issue() {
  [[ $# -ge 1 ]] || usage
  local sub=$1 repo target; shift
  case "$sub" in
    create)
      [[ $# -eq 3 ]] || usage
      valid_label "$1" || die "etiket izinli değil: $1 (${LABELS[*]})"
      nonblank "$2" || die "başlık boş"
      nonblank "$3" || die "gövde boş"
      require_origin; target="$(gh_target)"
      gh issue create --repo "$target" --label "$1" --title "$2" --body "$3" ;;
    list)
      [[ $# -le 1 ]] || usage
      if [[ $# -eq 1 ]]; then valid_label "$1" || die "etiket izinli değil: $1"; fi
      require_origin; target="$(gh_target)"
      if [[ $# -eq 1 ]]; then
        gh issue list --repo "$target" --state open --limit 200 --label "$1"
      else
        gh issue list --repo "$target" --state open --limit 200
      fi ;;
    comment)
      [[ $# -eq 2 ]] || usage
      valid_number "$1" || die "issue numarası geçersiz: $1"
      nonblank "$2" || die "gövde boş"
      require_origin; repo="$(github_repo)"; target="$GH_HOST_FIXED/$repo"
      require_real_issue "$1" "$repo"
      gh issue comment "$1" --repo "$target" --body "$2" ;;
    close)
      [[ $# -eq 1 || $# -eq 2 ]] || usage
      valid_number "$1" || die "issue numarası geçersiz: $1"
      if [[ $# -eq 2 ]]; then nonblank "$2" || die "yorum boş"; fi
      require_origin; repo="$(github_repo)"; target="$GH_HOST_FIXED/$repo"
      require_real_issue "$1" "$repo"
      if [[ $# -eq 2 ]]; then
        gh issue close "$1" --repo "$target" --comment "$2"
      else
        gh issue close "$1" --repo "$target"
      fi ;;
    *) usage ;;
  esac
}

cmd_label() {
  [[ $# -eq 1 && $1 == ensure ]] || usage
  require_origin
  local target existing l
  target="$(gh_target)"
  existing="$(gh label list --repo "$target" --limit 500 --json name --jq '.[].name')" \
    || die "etiketler okunamadı"
  for l in "${LABELS[@]}"; do
    if grep -qxF -- "$l" <<<"$existing"; then
      echo "Etiket zaten var: $l"
    else
      gh label create "$l" --repo "$target" --color "$(label_color "$l")" \
        --description "$(label_desc "$l")"
    fi
  done
}

[[ $# -ge 1 ]] || usage
op=$1; shift
case "$op" in
  branch) cmd_branch "$@" ;;
  push) cmd_push "$@" ;;
  pr) cmd_pr "$@" ;;
  issue) cmd_issue "$@" ;;
  label) cmd_label "$@" ;;
  *) usage ;;
esac
