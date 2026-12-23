"""任意人数・任意ハンドのテキサスホールデム勝率（エクイティ）計算。

モンテカルロ法で、各プレイヤーの勝率を求める。引き分けの場合は
勝ち分を人数で山分けした「エクイティ」を主結果として出力する。

ハンド表記:
    AcAd, 5h6h   具体的な2枚（ランク + スート s/h/d/c）
    AKo, AKs     オフスート / スーテッド（該当コンボから一様に抽選）
    AA, AK       ポケットペア / スート不問
    random       不明なランダムハンド

使い方（コマンドライン）:
    python multiway_equity.py AcAd AKo 5h6h
    python multiway_equity.py AcAd AKo 5h6h --board 5dKhTh
    python multiway_equity.py AcAd AKo 5h6h --board 5dKhTh --exact

使い方（Pythonから）:
    from multiway_equity import equity
    result = equity(["AcAd", "AKo", "5h6h"], board="5dKhTh",
                    simulations=200_000, seed=42)
    for r in result:
        print(r["hand"], r["equity"], r["win"], r["tie"])

--exact を付けると、残りボードとハンドのコンボを全列挙して厳密値を
求める（組み合わせ数が多い場合はエラーになるので、その場合は
モンテカルロ法を使う）。
"""

from __future__ import annotations

import argparse
import itertools
import random
import re
import sys

RANKS = "23456789TJQKA"
SUITS = "shdc"
RANK_OF = {r: i for i, r in enumerate(RANKS)}
SUIT_OF = {s: i for i, s in enumerate(SUITS)}


def parse_card(text: str) -> int:
    """'Ac' -> カードID（rank * 4 + suit）。"""
    return RANK_OF[text[0].upper()] * 4 + SUIT_OF[text[1].lower()]


def card_name(card: int) -> str:
    return RANKS[card >> 2] + SUITS[card & 3]


def parse_board(board: str | list[str] | None) -> list[int]:
    """ボード表記をカードIDのリストにする。'5dKhTh' / '5d Kh Th' / ['5d','Kh','Th'] 可。"""
    if not board:
        return []
    if isinstance(board, str):
        tokens = re.findall(r"[2-9TJQKA][shdc]", board, flags=re.IGNORECASE)
        if "".join(tokens).lower() != board.replace(" ", "").replace(",", "").lower():
            raise ValueError(f"ボード表記が不正です: {board!r}")
    else:
        tokens = list(board)
    cards = [parse_card(t) for t in tokens]
    if len(cards) not in (0, 3, 4, 5):
        raise ValueError("ボードは0枚（プリフロップ）・3枚（フロップ）・4枚（ターン）・5枚（リバー）のいずれかです")
    if len(set(cards)) != len(cards):
        raise ValueError("ボードに重複したカードがあります")
    return cards


def hand_combos(spec: str) -> list[tuple[int, int]] | None:
    """ハンド表記から、あり得る2枚の組み合わせ一覧を返す。

    'random' の場合は None を返す（残りデッキから直接配る）。
    """
    s = spec.strip()
    if s.lower() in ("random", "?", "xx"):
        return None
    # 具体的な2枚: AcAd
    if re.fullmatch(r"[2-9TJQKA][shdc][2-9TJQKA][shdc]", s, flags=re.IGNORECASE):
        c1, c2 = parse_card(s[:2]), parse_card(s[2:])
        if c1 == c2:
            raise ValueError(f"同じカードが重複しています: {spec!r}")
        return [(c1, c2)]
    # レンジ表記: AKo / AKs / AA / AK
    m = re.fullmatch(r"([2-9TJQKA])([2-9TJQKA])([so])?", s, flags=re.IGNORECASE)
    if not m:
        raise ValueError(f"ハンド表記が不正です: {spec!r}（例: AcAd, AKo, AKs, AA, random）")
    r1, r2 = RANK_OF[m.group(1).upper()], RANK_OF[m.group(2).upper()]
    suited = m.group(3).lower() if m.group(3) else None
    if r1 == r2 and suited:
        raise ValueError(f"ポケットペアに s/o は付けられません: {spec!r}")
    combos = []
    for s1 in range(4):
        for s2 in range(4):
            if r1 == r2 and s2 <= s1:
                continue
            if suited == "s" and s1 != s2:
                continue
            if suited == "o" and s1 == s2:
                continue
            combos.append((r1 * 4 + s1, r2 * 4 + s2))
    return combos


# ---------------------------------------------------------------------------
# 7枚役判定（比較可能な整数スコアを返す。大きいほど強い）
# ---------------------------------------------------------------------------

def _straight_high(mask: int) -> int:
    for high in range(12, 3, -1):
        need = 0b11111 << (high - 4)
        if mask & need == need:
            return high
    if mask & 0x100F == 0x100F:  # A-2-3-4-5
        return 3
    return -1


def _pack(category: int, *tiebreak: int) -> int:
    score = category << 20
    for i, v in enumerate(tiebreak):
        score |= v << (16 - 4 * i)
    return score


def evaluate7(cards: list[int]) -> int:
    counts = [0] * 13
    suit_counts = [0] * 4
    suit_masks = [0] * 4
    rank_mask = 0
    for c in cards:
        r, s = c >> 2, c & 3
        counts[r] += 1
        suit_counts[s] += 1
        suit_masks[s] |= 1 << r
        rank_mask |= 1 << r

    flush_suit = next((s for s in range(4) if suit_counts[s] >= 5), -1)
    if flush_suit >= 0:
        sh = _straight_high(suit_masks[flush_suit])
        if sh >= 0:
            return _pack(8, sh)  # ストレートフラッシュ（ロイヤルは sh=12 で最上位）

    quad = -1
    trips: list[int] = []
    pairs: list[int] = []
    for r in range(12, -1, -1):
        if counts[r] == 4:
            quad = r
        elif counts[r] == 3:
            trips.append(r)
        elif counts[r] == 2:
            pairs.append(r)

    if quad >= 0:
        kicker = max(r for r in range(13) if r != quad and counts[r])
        return _pack(7, quad, kicker)
    if trips and (len(trips) >= 2 or pairs):
        return _pack(6, trips[0], trips[1] if len(trips) >= 2 else pairs[0])
    if flush_suit >= 0:
        top = [r for r in range(12, -1, -1) if suit_masks[flush_suit] >> r & 1][:5]
        return _pack(5, *top)
    sh = _straight_high(rank_mask)
    if sh >= 0:
        return _pack(4, sh)
    if trips:
        kickers = sorted((r for r in range(13) if r != trips[0] and counts[r]), reverse=True)[:2]
        return _pack(3, trips[0], *kickers)
    if len(pairs) >= 2:
        kicker = max(r for r in range(13) if counts[r] and r not in pairs[:2])
        return _pack(2, pairs[0], pairs[1], kicker)
    if pairs:
        kickers = sorted((r for r in range(13) if r != pairs[0] and counts[r]), reverse=True)[:3]
        return _pack(1, pairs[0], *kickers)
    top = [r for r in range(12, -1, -1) if rank_mask >> r & 1][:5]
    return _pack(0, *top)


# ---------------------------------------------------------------------------
# 勝率計算
# ---------------------------------------------------------------------------

def _prepare(players: list[str], board_cards: list[int]):
    if not 2 <= len(players) <= 10:
        raise ValueError("プレイヤーは2〜10人です")
    board_set = set(board_cards)
    combo_lists: list[list[tuple[int, int]] | None] = []
    fixed: list[int] = []
    for spec in players:
        combos = hand_combos(spec)
        if combos is not None:
            combos = [c for c in combos if c[0] not in board_set and c[1] not in board_set]
            if not combos:
                raise ValueError(f"{spec!r} はボードと矛盾しています（使えるコンボがありません）")
            if len(combos) == 1:
                fixed.extend(combos[0])
        combo_lists.append(combos)
    if len(set(fixed)) != len(fixed):
        raise ValueError("具体的に指定されたハンド同士でカードが重複しています")
    if board_set & set(fixed):
        raise ValueError("指定ハンドとボードでカードが重複しています")
    return combo_lists


def _showdown(hands: list[tuple[int, int]], full_board: list[int],
              equity_sum: list[float], win_sum: list[float], tie_sum: list[float],
              weight: float = 1.0) -> None:
    scores = [evaluate7([h[0], h[1], *full_board]) for h in hands]
    best = max(scores)
    winners = [i for i, s in enumerate(scores) if s == best]
    share = weight / len(winners)
    for i in winners:
        equity_sum[i] += share
        if len(winners) == 1:
            win_sum[i] += weight
        else:
            tie_sum[i] += weight


def equity(players: list[str], board: str | list[str] | None = None,
           simulations: int = 100_000, seed: int | None = None,
           exact: bool = False) -> list[dict]:
    """各プレイヤーのエクイティ・勝率・引き分け率を返す（0〜1）。

    players: ハンド表記のリスト（例: ["AcAd", "AKo", "5h6h"]）
    board:   コミュニティカード（例: "5dKhTh"）。省略時はプリフロップ。
    exact:   True なら全列挙で厳密値を求める（組み合わせ数が多いとエラー）。
    """
    board_cards = parse_board(board)
    combo_lists = _prepare(players, board_cards)
    n = len(players)
    needed = 5 - len(board_cards)
    equity_sum = [0.0] * n
    win_sum = [0.0] * n
    tie_sum = [0.0] * n

    if exact:
        total = _exact(combo_lists, board_cards, needed,
                       equity_sum, win_sum, tie_sum)
    else:
        total = _monte_carlo(combo_lists, board_cards, needed, simulations,
                             seed, equity_sum, win_sum, tie_sum)

    return [
        {
            "hand": players[i],
            "equity": equity_sum[i] / total,
            "win": win_sum[i] / total,
            "tie": tie_sum[i] / total,
        }
        for i in range(n)
    ]


def _monte_carlo(combo_lists, board_cards, needed, simulations, seed,
                 equity_sum, win_sum, tie_sum) -> int:
    rng = random.Random(seed)
    n = len(combo_lists)
    board_set = set(board_cards)
    specified = [i for i, c in enumerate(combo_lists) if c is not None]
    random_players = [i for i, c in enumerate(combo_lists) if c is None]

    for _ in range(simulations):
        # 指定ハンド（レンジ表記含む）を、重複しない組み合わせで抽選する。
        # 各プレイヤー独立に一様抽選して重複を棄却すると、
        # 条件付き分布は全ての有効な組み合わせに対して一様になる。
        for _attempt in range(10_000):
            hands: list[tuple[int, int] | None] = [None] * n
            used = set(board_set)
            ok = True
            for i in specified:
                combo = rng.choice(combo_lists[i])
                if combo[0] in used or combo[1] in used:
                    ok = False
                    break
                hands[i] = combo
                used.update(combo)
            if ok:
                break
        else:
            raise ValueError("ハンド同士が矛盾しています（重複しない組み合わせが見つかりません）")

        remaining = [c for c in range(52) if c not in used]
        drawn = rng.sample(remaining, 2 * len(random_players) + needed)
        for k, i in enumerate(random_players):
            hands[i] = (drawn[2 * k], drawn[2 * k + 1])
        full_board = board_cards + drawn[2 * len(random_players):]
        _showdown(hands, full_board, equity_sum, win_sum, tie_sum)
    return simulations


def _exact(combo_lists, board_cards, needed,
           equity_sum, win_sum, tie_sum, limit: int = 3_000_000) -> int:
    board_set = set(board_cards)
    # random プレイヤーは全コンボを列挙対象にする
    all_combos = [
        combos if combos is not None else
        [c for c in itertools.combinations(range(52), 2)
         if c[0] not in board_set and c[1] not in board_set]
        for combos in combo_lists
    ]
    # 組み合わせ数の概算で上限チェック
    estimate = 1
    for combos in all_combos:
        estimate *= len(combos)
    remaining_count = 52 - len(board_cards) - 2 * len(combo_lists)
    from math import comb
    estimate *= comb(remaining_count, needed) if needed else 1
    if estimate > limit:
        raise ValueError(
            f"全列挙の組み合わせ数が多すぎます（概算{estimate:,}通り）。"
            "モンテカルロ法（--exact なし）を使ってください")

    total = 0
    for hands in itertools.product(*all_combos):
        used = set(board_set)
        ok = True
        for combo in hands:
            if combo[0] in used or combo[1] in used:
                ok = False
                break
            used.update(combo)
        if not ok:
            continue
        remaining = [c for c in range(52) if c not in used]
        for extra in itertools.combinations(remaining, needed):
            _showdown(list(hands), board_cards + list(extra),
                      equity_sum, win_sum, tie_sum)
            total += 1
    if total == 0:
        raise ValueError("ハンド同士が矛盾しています（有効な組み合わせがありません）")
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="任意人数・任意ハンドのポーカー勝率をモンテカルロ法で計算する")
    parser.add_argument("hands", nargs="+",
                        help="各プレイヤーのハンド（例: AcAd AKo 5h6h random）")
    parser.add_argument("--board", default=None,
                        help="コミュニティカード（例: 5dKhTh）。省略時はプリフロップ")
    parser.add_argument("--simulations", type=int, default=100_000,
                        help="シミュレーション回数（デフォルト100,000）")
    parser.add_argument("--seed", type=int, default=None, help="乱数シード（再現用）")
    parser.add_argument("--exact", action="store_true",
                        help="全列挙で厳密値を求める（組み合わせ数が少ない場合のみ）")
    args = parser.parse_args(argv)

    try:
        result = equity(args.hands, board=args.board,
                        simulations=args.simulations, seed=args.seed,
                        exact=args.exact)
    except ValueError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    board_label = args.board if args.board else "（プリフロップ）"
    method = "全列挙（厳密値）" if args.exact else f"モンテカルロ法 {args.simulations:,}回"
    print(f"ボード: {board_label} / {method}")
    print(f"{'プレイヤー':<10}{'ハンド':<10}{'エクイティ':>10}{'勝ち':>10}{'引き分け':>10}")
    for i, r in enumerate(result, start=1):
        print(f"{i:<10}{r['hand']:<10}{r['equity'] * 100:>9.2f}%"
              f"{r['win'] * 100:>9.2f}%{r['tie'] * 100:>9.2f}%")
    if not args.exact:
        # エクイティの標準誤差の上限（p=0.5の場合）から95%区間を概算
        margin = 1.96 * (0.25 / args.simulations) ** 0.5 * 100
        print(f"（統計誤差は最大で約±{margin:.2f}ポイント、95%信頼区間）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
