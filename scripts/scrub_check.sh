#!/usr/bin/env bash
# Pre-publish check for this PUBLIC repository. Exits non-zero on any finding.
# Checks: Japanese/CJK characters anywhere, ROM data (binary files, NDS header/logo bytes, game-file
# extensions, files > 1 MB, raw original-byte fields), private paths / usernames / e-mail addresses
# (plus private patterns from the git-ignored scripts/scrub_private.txt), git author identities.
set -u
export LC_ALL=C.UTF-8 LANG=C.UTF-8   # grep -P needs a UTF-8 locale to see CJK code points
cd "$(dirname "$0")/.."
fail=0
say() { printf '%s\n' "$*"; }
hit() { say "FAIL: $1"; fail=1; }

# files that would be published: tracked + untracked-but-not-ignored
mapfile -t FILES < <(git ls-files --cached --others --exclude-standard | grep -v '^scripts/scrub_check.sh$')
[ ${#FILES[@]} -gt 0 ] || { say "no files?"; exit 2; }
g() { printf '%s\0' "${FILES[@]}" | xargs -0 grep "$@" 2>/dev/null; }

# 1. CJK: hiragana/katakana, CJK punctuation, ideographs (incl. ext A), compatibility ideographs,
#    half/full-width forms. No allowlist: code uses \uXXXX escapes, data uses src_sha1 hashes.
out=$(g -nIP '[\x{3000}-\x{30FF}\x{3400}-\x{4DBF}\x{4E00}-\x{9FFF}\x{F900}-\x{FAFF}\x{FF00}-\x{FFEF}]')
[ -z "$out" ] && say "ok   no CJK characters" || { hit "CJK characters:"; say "$out" | head -20; }

# 2. ROM data. a) no binary files at all (everything here is source, CSV, JSON or Markdown)
bin=$(for f in "${FILES[@]}"; do [ -f "$f" ] && [ -s "$f" ] && ! grep -qI . "$f" && echo "$f"; done)
[ -z "$bin" ] && say "ok   no binary files" || { hit "binary files:"; say "$bin"; }
#    b) NDS header / logo bytes and the cartridge title, in any file
out=$(g -lP '\x24\xFF\xAE\x51\x69\x9A\xA2\x21' ; g -lE 'DAIKOUKAIJI|DK4ROTANOVA')
[ -z "$out" ] && say "ok   no NDS header/logo bytes" || { hit "ROM header data in:"; say "$out"; }
#    c) raw original-byte fields (the patch tables store SHA-1 hashes of original bytes instead)
out=$(g -nIE 'orig_hex|"japanese"|^japanese,|,japanese,')
[ -z "$out" ] && say "ok   no original-byte / Japanese-text fields" || { hit "original data fields:"; say "$out" | head; }
#    d) game-file extensions and large files
ext=$(printf '%s\n' "${FILES[@]}" | grep -iE '\.(nds|srl|bin|dk4|fls|pxl|fnt|narc|nftr|dst|sav|zip|7z|png|bmp|ips|bps|xdelta)$')
[ -z "$ext" ] && say "ok   no game-file extensions" || { hit "game-file extensions:"; say "$ext"; }
big=$(for f in "${FILES[@]}"; do [ -f "$f" ] && [ "$(stat -c %s "$f" 2>/dev/null || stat -f %z "$f")" -gt 1048576 ] && echo "$f"; done)
[ -z "$big" ] && say "ok   no files > 1 MB" || { hit "files > 1 MB:"; say "$big"; }

# 3. private paths and identities: drive-letter paths, home / container / session paths, plus optional
#    private patterns (usernames, folder names) from the git-ignored file scripts/scrub_private.txt
#    (one extended regex per line), so they are never published themselves.
pat='[A-Za-z]:[\\/](Users|Projects|Downloads|[^W ]*ROMS?)|/home/[a-z]|/Users/[A-Za-z]|/mnt/|/sessions/|/root/|/tmp/'
out=$(g -nIiE "$pat")
if [ -f scripts/scrub_private.txt ]; then
  priv=$(grep -v '^\s*$' scripts/scrub_private.txt | grep -v '^#' | paste -sd'|' -)
  [ -n "$priv" ] && out="$out${out:+
}$(g -nIiE "$priv")"
fi
[ -z "$out" ] && say "ok   no private paths/usernames" || { hit "private paths/patterns:"; say "$out" | head -20; }

# 4. e-mail addresses other than the GitHub no-reply / tool addresses
out=$(g -nIoE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' | grep -vE '@users\.noreply\.github\.com$|noreply@anthropic\.com$')
[ -z "$out" ] && say "ok   no e-mail addresses" || { hit "e-mail addresses:"; say "$out" | head -20; }

# 5. git identities: every author/committer e-mail must be the GitHub no-reply address
if git rev-parse --verify -q HEAD >/dev/null; then
  ids=$(git log --format='%ae%n%ce' | sort -u | grep -vxF '9953619+andrewjose@users.noreply.github.com')
  [ -z "$ids" ] && say "ok   git author/committer identities" || { hit "unexpected git identities:"; say "$ids"; }
fi

[ $fail -eq 0 ] && say "scrub check PASSED" || say "scrub check FAILED"
exit $fail
