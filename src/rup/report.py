"""Turn results into text, in English or Japanese."""

TEXT = {
    "en": {
        # reasons for a failure
        "timeout": "no line within {ms} ms; expected {wanted}",
        "mismatch": "got {got}; expected {wanted}",
        "not_an_error": "got {got}; expected an error line such as {wanted}",
        "not_silent": "got {got}; expected no line here",
        "bad_eol": "a line does not end with CR+LF: {got}",
        "bad_byte": "a line contains the byte 0x{byte:02X}, which is not allowed: {got}",
        "unterminated": "a line was not finished with CR+LF: {got}",
        "ca_missing": "+CA is missing or lacks: {missing}",
        "no_move": "no move within {seconds} s",
        "not_a_move": "got {got}; expected MO, PA or EN",
        "illegal_move": "{got} is illegal; legal moves: {legal}",
        "dead_after_game": "no +PI after the end of the game (got {got})",
        # reasons for skipping
        "ca_lacks": "+CA does not list {commands}",
        "ca_has": "+CA lists {commands}",
        "uart_only": "only meaningful on a direct UART link",
        # notes
        "error_code": "error code {got}; {wanted} is more specific",
        "resigned": "the CPU resigned (EN), so the rest of the game was not checked",
        "needless_pass": "the CPU passed although it had legal moves: {legal}",
        # layout
        "pass": "pass",
        "skip": "skip",
        "required": "VIOLATION",
        "recommended": "not implemented (recommended)",
        "note": "note",
        "exchange": "exchange (< to the CPU, > from the CPU)",
        "header": "RUP v{version} conformance test: {port}",
        "summary": "{passed} passed, {violations} violations, "
        "{recommendations} recommendation(s) not met, {skipped} skipped",
        "conforms": "Result: no violation found",
        "violates": "Result: does not conform to the specification",
        "partial": "(only the selected tests were run)",
        # errors
        "cannot_open": "cannot open {port}: {error}",
        "lost": "the connection was lost: {error}",
        "no_answer": "no answer to PI. Check the port, the baud rate, the wiring "
        "(TX and RX crossed), and that the CPU is running.",
        "no_match": "no test matches {patterns}",
        "interrupted": "interrupted",
        # rup sim
        "sim_ready": "{mode} CPU ready, Ctrl-C to stop. Port: {port}",
        "connected": "connected: {peer}",
        "disconnected": "disconnected",
    },
    "ja": {
        "timeout": "{ms} ms 以内に行が届かない。期待: {wanted}",
        "mismatch": "{got} が届いた。期待: {wanted}",
        "not_an_error": "{got} が届いた。期待: {wanted} のようなエラー応答",
        "not_silent": "{got} が届いた。ここでは何も送ってはいけない",
        "bad_eol": "行末が CR+LF でない: {got}",
        "bad_byte": "使えないバイト 0x{byte:02X} が行に入っている: {got}",
        "unterminated": "行が CR+LF で終わらないまま止まった: {got}",
        "ca_missing": "+CA が返らないか、次のコマンドが載っていない: {missing}",
        "no_move": "{seconds} 秒以内に着手が届かない",
        "not_a_move": "{got} が届いた。期待: MO・PA・EN のどれか",
        "illegal_move": "{got} は合法手でない。合法手: {legal}",
        "dead_after_game": "終局のあと +PI が返らない（届いた行: {got}）",
        "ca_lacks": "+CA に {commands} がない",
        "ca_has": "+CA に {commands} がある",
        "uart_only": "UART に直接つないだときだけ意味がある",
        "error_code": "エラーコードが {got}。{wanted} のほうが具体的",
        "resigned": "CPU が投了（EN）したので、その先は調べていない",
        "needless_pass": "合法手があるのにパスした。合法手: {legal}",
        "pass": "合格",
        "skip": "省略",
        "required": "違反",
        "recommended": "推奨の未実装",
        "note": "参考",
        "exchange": "やりとり（< は CPU へ、> は CPU から）",
        "header": "RUP v{version} 適合試験: {port}",
        "summary": "合格 {passed} 件、仕様違反 {violations} 件、"
        "推奨の未実装 {recommendations} 件、省略 {skipped} 件",
        "conforms": "判定: 仕様違反は見つからなかった",
        "violates": "判定: 仕様に適合していない",
        "partial": "（選んだ試験だけを実行した）",
        "cannot_open": "{port} を開けない: {error}",
        "lost": "接続が切れた: {error}",
        "no_answer": "PI に応答がない。ポート、ボーレート、配線（TX と RX の交差）、"
        "CPU が動いているかを確かめてください。",
        "no_match": "{patterns} に合う試験がない",
        "interrupted": "中断した",
        "sim_ready": "模擬 CPU（{mode}）を開始。Ctrl-C で終了。ポート: {port}",
        "connected": "接続: {peer}",
        "disconnected": "切断",
    },
}


def printable(data):
    """Show bytes with CR, LF and anything unprintable as escapes."""
    return repr(data)[2:-1]


def text(lang, key, **params):
    shown = {k: printable(v) if isinstance(v, bytes) else v for k, v in params.items()}
    return TEXT[lang][key].format(**shown)


def format_result(result, lang):
    label = text(lang, result.level if result.status == "fail" else result.status)
    lines = [f"[{label}] {result.id} (§{result.ref}) {result.title[lang]}"]
    if result.reason:
        lines.append("    " + text(lang, result.reason.key, **result.reason.params))
    for note in result.notes:
        lines.append(f"    {text(lang, 'note')}: {text(lang, note.key, **note.params)}")
    if result.trace:
        lines.append(f"    {text(lang, 'exchange')}:")
        for direction, data in result.trace:
            lines += [
                f"      {direction} {printable(part)}"
                for part in data.splitlines(keepends=True)
            ]
    return "\n".join(lines)


def violations(results):
    return [r for r in results if r.status == "fail" and r.level == "required"]


def format_summary(results, lang, is_partial):
    violated = len(violations(results))
    failed = sum(r.status == "fail" for r in results)
    lines = [
        text(
            lang,
            "summary",
            passed=sum(r.status == "pass" for r in results),
            violations=violated,
            recommendations=failed - violated,
            skipped=sum(r.status == "skip" for r in results),
        ),
        text(lang, "violates" if violated else "conforms"),
    ]
    if is_partial:
        lines.append(text(lang, "partial"))
    return "\n".join(lines)
