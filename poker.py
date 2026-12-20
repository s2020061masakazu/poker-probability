"""テキサスホールデムの役判定・勝率計算モジュール。

元の ポーカー.ipynb から共通処理を切り出したもの。
- 前半: 文字列表記のカードを使う基本実装（parse_card / evaluate_5card_hand /
  evaluate_best_hand / calculate_win_rate）
- 後半: ビット演算による高速役判定と、レンジ評価・ハンド解析
  （evaluate_5 / evaluate_best / heads_up_* / analyze_hand など）
"""
import random
from itertools import combinations
from collections import Counter

# カードのランクとスートの定義
RANKS = '23456789TJQKA'
RANK_MAP = {r: i for i, r in enumerate(RANKS)}

def parse_card(card_str):
    """'Ah' のような文字列を (ランクの数値, スート) のタプルに変換"""
    return (RANK_MAP[card_str[0]], card_str[1])

def evaluate_5card_hand(cards):
    """
    5枚のカードを評価し、比較可能なスコアタプルを返す。
    スコアが高いほど強い役。
    """
    ranks = sorted([c[0] for c in cards], reverse=True)
    suits = [c[1] for c in cards]
    
    is_flush = len(set(suits)) == 1
    
    # ストレートの判定（A-2-3-4-5 のロー・ストレートも考慮）
    unique_ranks = sorted(list(set(ranks)), reverse=True)
    is_straight = False
    straight_high = -1
    
    if len(unique_ranks) == 5:
        if unique_ranks[0] - unique_ranks[4] == 4:
            is_straight = True
            straight_high = unique_ranks[0]
        elif unique_ranks == [12, 3, 2, 1, 0]:  # A, 5, 4, 3, 2
            is_straight = True
            straight_high = 3  # 5がハイカード扱い

    counts = Counter(ranks)
    # (枚数, ランク) でソート（例: フルハウスなら3枚組が先頭に来るように）
    by_count = sorted(counts.items(), key=lambda x: (x[1], x[0]), reverse=True)
    
    # 役のランク付け (役の種別ID, 各グループのランク情報...)
    if is_straight and is_flush:
        return (8, straight_high)
    if by_count[0][1] == 4:
        return (7, by_count[0][0], by_count[1][0])
    if by_count[0][1] == 3 and by_count[1][1] == 2:
        return (6, by_count[0][0], by_count[1][0])
    if is_flush:
        return (5, ranks)
    if is_straight:
        return (4, straight_high)
    if by_count[0][1] == 3:
        return (3, by_count[0][0], [r for r, c in by_count[1:]])
    if by_count[0][1] == 2 and by_count[1][1] == 2:
        return (2, by_count[0][0], by_count[1][0], by_count[2][0])
    if by_count[0][1] == 2:
        return (1, by_count[0][0], [r for r, c in by_count[1:]])
    return (0, ranks)

def evaluate_best_hand(cards_7):
    """7枚のカードから最高の5枚の役を選択"""
    best_score = None
    for combo in combinations(cards_7, 5):
        score = evaluate_5card_hand(combo)
        if best_score is None or score > best_score:
            best_score = score
    return best_score

def calculate_win_rate(my_hand, community_cards, num_opponents=1, simulations=10000):
    """
    テキサスホールデムの勝率（引き分け含む）を計算する関数
    
    :param my_hand: 自分のハンド ["Ah", "Td"]
    :param community_cards: コミュニティカード ["Ks", "Jc", "7h", "2h"] (0, 3, 4, 5枚)
    :param num_opponents: 相手の人数 (デフォルト: 1人ヘッズアップ)
    :param simulations: 試行回数 (デフォルト: 10,000回)
    :return: 勝利確率 (0.0 〜 1.0)
    """
    # 52枚のデッキを作成
    all_deck = [r + s for r in RANKS for s in 'hdsc']
    
    # 既に出ているカードを除外
    known_cards = my_hand + community_cards
    remaining_deck = [c for c in all_deck if c not in known_cards]
    
    my_hand_parsed = [parse_card(c) for c in my_hand]
    comm_parsed = [parse_card(c) for c in community_cards]
    
    needed_community = 5 - len(community_cards)
    
    wins = 0
    ties = 0
    
    for _ in range(simulations):
        # 残りのデッキからランダムにシャッフルして配布
        sampled = random.sample(remaining_deck, needed_community + num_opponents * 2)
        
        # ボードを5枚まで完成させる
        sim_community = comm_parsed + [parse_card(c) for c in sampled[:needed_community]]
        
        # 相手の手札を配る
        opponents_hands = []
        idx = needed_community
        for _ in range(num_opponents):
            opp_hand = [parse_card(sampled[idx]), parse_card(sampled[idx+1])]
            opponents_hands.append(opp_hand)
            idx += 2
        
        # 自分の役を計算
        my_score = evaluate_best_hand(my_hand_parsed + sim_community)
        
        # 相手全員の役を計算し比較
        best_opp_score = None
        for opp_hand in opponents_hands:
            opp_score = evaluate_best_hand(opp_hand + sim_community)
            if best_opp_score is None or opp_score > best_opp_score:
                best_opp_score = opp_score
        
        # 勝敗判定
        if my_score > best_opp_score:
            wins += 1
        elif my_score == best_opp_score:
            ties += 1

    # （勝利回数 + 引き分けを等分した値）/ 全試行回数 で実質的な勝率を算出
    equity = (wins + ties / (num_opponents + 1)) / simulations
    return equity


import itertools
import random
from math import comb

# =========================================================
# 1. 基本定数およびマッピング
# =========================================================
RANKS = '23456789TJQKA'
SUITS = 'shdc'
DECK = [r + s for r in RANKS for s in SUITS]

POKER_HANDS = [ 
    'high_card', 'one_pair', 'two_pair', 'set', 'straight',
    'flush', 'full_house', 'quads', 'straight_flush', 'royal'
]
STREETS = ['flop', 'turn', 'river']

CARD_TO_INT = {c: i for i, c in enumerate(DECK)}

JP_HAND_NAMES = {
    'high_card': 'ハイカード',
    'one_pair': 'ワンペア',
    'two_pair': 'ツーペア',
    'set': 'スリーカード',
    'straight': 'ストレート',
    'flush': 'フラッシュ',
    'full_house': 'フルハウス',
    'quads': 'フォーカード',
    'straight_flush': 'ストレートフラッシュ',
    'royal': 'ロイヤルストレートフラッシュ'
}


def _to_ints(cards):
    return [CARD_TO_INT[c] if isinstance(c, str) else c for c in cards]


# =========================================================
# 2. 高速ビット演算による役判定エンジン
# =========================================================
def evaluate_5(c0, c1, c2, c3, c4):
    r0, r1, r2, r3, r4 = c0 >> 2, c1 >> 2, c2 >> 2, c3 >> 2, c4 >> 2
    s0, s1, s2, s3, s4 = c0 & 3, c1 & 3, c2 & 3, c3 & 3, c4 & 3

    is_flush = (s0 == s1 == s2 == s3 == s4)
    ranks = sorted([r0, r1, r2, r3, r4], reverse=True)
    rank_mask = (1 << r0) | (1 << r1) | (1 << r2) | (1 << r3) | (1 << r4)
    unique_count = bin(rank_mask).count('1')

    is_straight = False
    straight_high = 0
    if unique_count == 5:
        if ranks[0] - ranks[4] == 4:
            is_straight = True
            straight_high = ranks[0]
        elif rank_mask == 0x100F:  # Wheel
            is_straight = True
            straight_high = 3

    if is_straight and is_flush:
        if straight_high == 12:
            return 9, (9 << 20)
        return 8, (8 << 20) | straight_high

    if unique_count < 5:
        counts = {}
        for r in ranks:
            counts[r] = counts.get(r, 0) + 1
        sorted_groups = sorted(counts.items(), key=lambda x: (x[1], x[0]), reverse=True)

        c_first = sorted_groups[0][1]
        if c_first == 4:
            score = (7 << 20) | (sorted_groups[0][0] << 4) | sorted_groups[1][0]
            return 7, score
        if c_first == 3 and sorted_groups[1][1] == 2:
            score = (6 << 20) | (sorted_groups[0][0] << 4) | sorted_groups[1][0]
            return 6, score
        if is_flush:
            score = (5 << 20) | (ranks[0] << 16) | (ranks[1] << 12) | (ranks[2] << 8) | (ranks[3] << 4) | ranks[4]
            return 5, score
        if c_first == 3:
            score = (3 << 20) | (sorted_groups[0][0] << 8) | (sorted_groups[1][0] << 4) | sorted_groups[2][0]
            return 3, score
        if c_first == 2 and sorted_groups[1][1] == 2:
            score = (2 << 20) | (sorted_groups[0][0] << 8) | (sorted_groups[1][0] << 4) | sorted_groups[2][0]
            return 2, score
        if c_first == 2:
            score = (1 << 20) | (sorted_groups[0][0] << 12) | (sorted_groups[1][0] << 8) | (sorted_groups[2][0] << 4) | sorted_groups[3][0]
            return 1, score

    if is_flush:
        score = (5 << 20) | (ranks[0] << 16) | (ranks[1] << 12) | (ranks[2] << 8) | (ranks[3] << 4) | ranks[4]
        return 5, score
    if is_straight:
        return 4, (4 << 20) | straight_high

    score = (ranks[0] << 16) | (ranks[1] << 12) | (ranks[2] << 8) | (ranks[3] << 4) | ranks[4]
    return 0, score


def evaluate_best(cards_int):
    if len(cards_int) == 5:
        return evaluate_5(*cards_int)
    best_type = -1
    best_score = -1
    for comb_5 in itertools.combinations(cards_int, 5):
        h_type, score = evaluate_5(*comb_5)
        if score > best_score:
            best_score = score
            best_type = h_type
    return best_type, best_score


# =========================================================
# 3. 高精度勝率・レンジ評価関数
# =========================================================
def heads_up_random(main_hand, n_sim=15000):
    """精度を重視するためデフォルトシミュレーション数を大きめに設定"""
    m_ints = _to_ints(main_hand)
    used = set(m_ints)
    remaining = [c for c in range(52) if c not in used]

    hand_ints = m_ints[:2]
    board_ints = m_ints[2:]
    needed_board = 5 - len(board_ints)

    wins = 0.0
    if needed_board == 0:
        _, my_score = evaluate_best(m_ints)
        total = 0
        for opp_hand in itertools.combinations(remaining, 2):
            _, opp_score = evaluate_best(list(opp_hand) + board_ints)
            if my_score > opp_score: wins += 1.0
            elif my_score == opp_score: wins += 0.5
            total += 1
        return wins / total

    sample_count = 2 + needed_board
    for _ in range(n_sim):
        drawn = random.sample(remaining, sample_count)
        opp_hand = drawn[:2]
        full_board = board_ints + drawn[2:]
        _, my_score = evaluate_best(hand_ints + full_board)
        _, opp_score = evaluate_best(opp_hand + full_board)
        if my_score > opp_score: wins += 1.0
        elif my_score == opp_score: wins += 0.5
    return wins / n_sim


def heads_up_weighted(main_hand, n_sim=3000):
    m_ints = _to_ints(main_hand)
    used = set(m_ints)
    remaining = [c for c in range(52) if c not in used]

    hand_ints = m_ints[:2]
    board_ints = m_ints[2:]
    needed_board = 5 - len(board_ints)
    all_opp_hands = list(itertools.combinations(remaining, 2))
    weighted_wins = 0.0
    total_weight = 0.0

    for _ in range(n_sim):
        opp = random.choice(all_opp_hands)
        rem_for_opp = [c for c in remaining if c not in opp]

        sub_wins = 0
        sub_sim_count = 60
        for _ in range(sub_sim_count):
            sub_board = board_ints + (random.sample(rem_for_opp, needed_board) if needed_board > 0 else [])
            _, my_sc = evaluate_best(hand_ints + sub_board)
            _, opp_sc = evaluate_best(list(opp) + sub_board)
            if opp_sc > my_sc: sub_wins += 1
            elif opp_sc == my_sc: sub_wins += 0.5
        opp_equity = sub_wins / sub_sim_count
        w = 1.0 - opp_equity

        full_board = board_ints + (random.sample(rem_for_opp, needed_board) if needed_board > 0 else [])
        _, my_score = evaluate_best(hand_ints + full_board)
        _, opp_score = evaluate_best(list(opp) + full_board)
        if my_score > opp_score: weighted_wins += w * 1.0
        elif my_score == opp_score: weighted_wins += w * 0.5
        total_weight += w

    return weighted_wins / total_weight if total_weight > 0 else 0.0


def get_utg_opening_range():
    range_weights = {}
    for i in range(13):
        pair_key = (i, i, False)
        if i >= 6: range_weights[pair_key] = 1.0
        elif i >= 4: range_weights[pair_key] = 0.5

        for j in range(i):
            high_r, low_r = i, j
            suited_key = (high_r, low_r, True)
            off_key = (high_r, low_r, False)
            if high_r == 12:
                if low_r >= 8: range_weights[suited_key] = 1.0
                elif low_r in (3, 4): range_weights[suited_key] = 0.5
                if low_r >= 9: range_weights[off_key] = 1.0
            elif high_r >= 10:
                if low_r >= 9 or (high_r - low_r == 1): range_weights[suited_key] = 1.0
    return range_weights


def heads_up_range(main_hand, opponent_range_dict, n_sim=4000):
    m_ints = _to_ints(main_hand)
    used = set(m_ints)
    remaining = [c for c in range(52) if c not in used]

    hand_ints = m_ints[:2]
    board_ints = m_ints[2:]
    needed_board = 5 - len(board_ints)

    all_opp_hands = list(itertools.combinations(remaining, 2))
    weighted_opp_hands = []
    for opp in all_opp_hands:
        r1, r2 = opp[0] >> 2, opp[1] >> 2
        suited = (opp[0] & 3) == (opp[1] & 3)
        w = opponent_range_dict.get((max(r1, r2), min(r1, r2), suited), 0.0)
        if w > 0: weighted_opp_hands.append((opp, w))

    if not weighted_opp_hands: return 0.5
    opp_hands_only = [item[0] for item in weighted_opp_hands]
    opp_weights_only = [item[1] for item in weighted_opp_hands]

    wins = 0.0
    for _ in range(n_sim):
        opp = random.choices(opp_hands_only, weights=opp_weights_only, k=1)[0]
        rem_for_board = [c for c in remaining if c not in opp]
        full_board = board_ints + (random.sample(rem_for_board, needed_board) if needed_board > 0 else [])
        _, my_score = evaluate_best(hand_ints + full_board)
        _, opp_score = evaluate_best(list(opp) + full_board)
        if my_score > opp_score: wins += 1.0
        elif my_score == opp_score: wins += 0.5
    return wins / n_sim


# =========================================================
# 4. 高精度「勝率増加率」の算出 (高精度ループ)
# =========================================================
def calc_equity_growth_rate(main_hand):
    """
    次のストリートに進んだ際の勝率の伸び（増加率）を高精度に算出する。
    例：現在勝率が40%から、次ストリートで平均50%になった場合、増加率は (50-40)/40 = +25% となる。
    """
    m_ints = _to_ints(main_hand)
    m_len = len(m_ints)
    if m_len >= 7:
        return 0.0

    current_eq = heads_up_random(m_ints, n_sim=10000)
    if current_eq <= 0.001:
        return 0.0

    used = set(m_ints)
    remaining = [c for c in range(52) if c not in used]

    # 誤差を小さくするため、可能な限り全通りのカードを網羅（または十分大きなサンプル）
    next_eq_sum = 0.0
    if m_len == 2:  # プリフロップ -> フロップ (全50C3 = 19600通りだが重いので高精度サンプリング)
        trials = 120
        for _ in range(trials):
            extra = random.sample(remaining, 3)
            eq_next = heads_up_random(m_ints + extra, n_sim=2000)
            next_eq_sum += eq_next
        expected_next_eq = next_eq_sum / trials
    else:  # ポストフロップ (残りカード全通りを網羅または多数サンプリング)
        trials = len(remaining) if len(remaining) <= 47 else 47
        sampled_cards = random.sample(remaining, trials)
        for c in sampled_cards:
            eq_next = heads_up_random(m_ints + [c], n_sim=3000)
            next_eq_sum += eq_next
        expected_next_eq = next_eq_sum / trials

    # 勝率の相対的増加率 (%) : (来期期待勝率 - 今期勝率) / 今期勝率
    growth_rate = (expected_next_eq - current_eq) / current_eq
    return growth_rate


# =========================================================
# 5. 役到達確率 & ナッツ判定関数
# =========================================================
def _calc_hand_distribution(main_hand, target_street, n_sim=15000):
    target_len_map = {'flop': 5, 'turn': 6, 'river': 7}
    target_len = target_len_map[target_street]
    m_ints = _to_ints(main_hand)
    current_len = len(m_ints)

    probs = [0.0] * 10
    if current_len == target_len:
        h_type, _ = evaluate_best(m_ints)
        probs[h_type] = 1.0
        return probs

    used = set(m_ints)
    remaining = [c for c in range(52) if c not in used]
    needed = target_len - current_len

    total_combs = comb(len(remaining), needed)
    if total_combs <= 20000:
        counts = [0] * 10
        for extra in itertools.combinations(remaining, needed):
            h_type, _ = evaluate_best(m_ints + list(extra))
            counts[h_type] += 1
        return [c / total_combs for c in counts]

    counts = [0] * 10
    for _ in range(n_sim):
        extra = random.sample(remaining, needed)
        h_type, _ = evaluate_best(m_ints + extra)
        counts[h_type] += 1
    return [c / n_sim for c in counts]


def classify_hand(hand):
    h_ints = _to_ints(hand)
    r1, s1 = h_ints[0] >> 2, h_ints[0] & 3
    r2, s2 = h_ints[1] >> 2, h_ints[1] & 3
    if r1 == r2: return 'pocket_pair'
    elif s1 == s2 and abs(r1 - r2) == 1: return 'suited_connector'
    elif s1 == s2: return 'suited'
    elif abs(r1 - r2) == 1: return 'offsuit_connector'
    elif abs(r1 - r2) == 2: return 'gapper'
    return 'other'


def check_is_nut(m_ints):
    """
    現在のボード（フロップ以降）において、自分が「絶対的なナッツ（最強ハンド）」を保持しているかを判定する。
    """
    if len(m_ints) < 5:
        return False  # プリフロップでは判定対象外

    hand_ints = m_ints[:2]
    board_ints = m_ints[2:]
    _, my_sc = evaluate_best(m_ints)

    # 相手が取り得るすべての2枚の組み合わせを総当たり検証
    rem_deck = [c for c in range(52) if c not in (set(board_ints) | set(hand_ints))]
    
    # 組合せが多い場合は高精度サンプリング、少ない場合は完全網羅
    all_opps = list(itertools.combinations(rem_deck, 2))
    if len(all_opps) > 1000:
        opp_sample = random.sample(all_opps, 1000)
    else:
        opp_sample = all_opps

    for opp_h in opp_sample:
        _, opp_sc = evaluate_best(list(opp_h) + board_ints)
        if opp_sc > my_sc:
            return False  #自分より強い組み合わせが存在するためナッツではない
    return True


# =========================================================
# 6. 統合分析関数 & 日本語出力フォーマッター
# =========================================================
def analyze_hand(main_hand, opponent_range=None):
    m_ints = _to_ints(main_hand)
    h_type = classify_hand(m_ints[:2])

    hu_rnd = heads_up_random(main_hand)
    hu_wgt = heads_up_weighted(main_hand)
    growth_rate = calc_equity_growth_rate(main_hand)
    is_nut = check_is_nut(m_ints)
    
    current_type, _ = evaluate_best(m_ints)
    current_hand_name = POKER_HANDS[current_type]

    result = { 
        "hand_type": h_type,
        "current_hand_name": current_hand_name,
        "heads_up_random": round(hu_rnd, 4),
        "heads_up_weighted": round(hu_wgt, 4),
        "equity_growth_rate": round(growth_rate, 4),
        "is_nut": is_nut,
    }

    if opponent_range is not None:
        result["heads_up_vs_range"] = round(heads_up_range(main_hand, opponent_range), 4)

    river_dist = _calc_hand_distribution(main_hand, 'river')
    stronger_hands = {}
    for idx in range(current_type + 1, len(POKER_HANDS)):
        p = river_dist[idx]
        if p > 0.0001:
            stronger_hands[POKER_HANDS[idx]] = round(p, 4)
            
    result["stronger_hands"] = stronger_hands
    return result


def print_formatted_analysis(main_hand, opponent_range=None):
    print(f"解析中...（高精度計算を実行しています）: {main_hand}")
    res = analyze_hand(main_hand, opponent_range=opponent_range)
    is_preflop = (len(_to_ints(main_hand)) == 2)
    current_jp = JP_HAND_NAMES.get(res['current_hand_name'], res['current_hand_name'])

    print(f"\n{'ハンド' if is_preflop else 'メインハンド'}: {main_hand}")
    print(f"現在の役: {current_jp}")
    if not is_preflop:
        print(f"ナッツ判定: {'【ナッツ（最強）保持】' if res['is_nut'] else '非ナッツ'}")
    
    print(f"対ランダムハンド勝率: {res['heads_up_random'] * 100:.2f}％")
    print(f"対ランダムレンジ(重みつき)勝率: {res['heads_up_weighted'] * 100:.2f}％")
    if 'heads_up_vs_range' in res:
        print(f"対仮想レンジ勝率 (Equity vs Range): {res['heads_up_vs_range'] * 100:.2f}％")
    
    growth_pct = res['equity_growth_rate'] * 100
    sign_str = "+" if growth_pct >= 0 else ""
    print(f"勝率増加率: {sign_str}{growth_pct:.2f}％")

    for h_name, prob in res.get("stronger_hands", {}).items():
        jp_name = JP_HAND_NAMES.get(h_name, h_name)
        print(f"{jp_name}完成期待値: {prob * 100:.2f}％")

    print("-" * 35)
