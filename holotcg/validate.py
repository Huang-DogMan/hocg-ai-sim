"""檢查場面有沒有違反規則的狀態。有問題就丟 AssertionError。"""

from __future__ import annotations

from collections import Counter

from .engine import STAGE_LIMIT
from .state import GameState


def _in_flight(state: GameState) -> list[int]:
    """正在結算中、暫時不在任何區域的卡（解決領域 4.16、翻開的エール等）。"""
    out = []
    for frame in state.stack:
        data = frame.data
        if frame.kind == "send_cheer":
            out.append(data["card"])
        if data.get("archive_after") is not None:
            out.append(data["archive_after"])
        op_memory = data.get("os") or {}
        if "card" in op_memory:
            out.append(op_memory["card"])
        out.extend(op_memory.get("looked", []))
    return out


def check_invariants(state: GameState) -> None:
    where: Counter = Counter()
    for player, player_state in enumerate(state.players):
        zones = {
            "oshi": [player_state.oshi], "deck": player_state.deck, "cheer_deck": player_state.cheer_deck, "life": player_state.life, "hand": player_state.hand,
            "archive": player_state.archive, "holopower": player_state.holopower,
        }
        for name, cards in zones.items():
            for card_id in cards:
                where[card_id] += 1
                assert state.owner[card_id] == player, f"玩家 {player} 的 {name} 有對手的卡 {card_id}"
                card_type = state.card(card_id).card_type
                if name in ("cheer_deck", "life"):
                    assert card_type == "cheer", f"{name} 裡有非エール {state.card_number[card_id]}"
                if name in ("deck", "hand", "holopower"):
                    assert card_type not in ("cheer", "oshi_holomem"), f"{name} 裡有 {card_type}"
        stage_members = player_state.holomems()
        assert len(stage_members) <= STAGE_LIMIT, "舞台超過 6 人"  # 4.6.2.1
        assert len({member.uid for member in stage_members}) == len(stage_members), "成員 uid 重複"
        for member in stage_members:
            assert member.stack, "成員沒有卡"
            assert member.damage >= 0
            for card_id in member.stack:
                where[card_id] += 1
                assert state.card(card_id).is_holomem, f"成員的卡堆裡有 {state.card_number[card_id]}"
            mascots = tools = 0
            for card_id in member.attached:
                where[card_id] += 1
                assert state.card(card_id).card_type in ("cheer", "support"), f"付著了 {state.card_number[card_id]}"
                mascots += state.card(card_id).support_type == "mascot"
                tools += state.card(card_id).support_type == "tool"
            assert mascots <= 1, "マスコット超過 1 張"  # 5.17.3.2
            # 5.17.3.1；hBP09-044 可以有 2 張。疊成別的卡之後，下一個檢查時機才存檔（Q722），所以平常看整疊
            assert tools <= 1 + any(state.card_number[card_id] == "hBP09-044" for card_id in member.stack), "ツール太多"
            if state.pending and state.pending.kind in ("main", "performance"):
                assert tools <= 1 or state.card_number[member.top] == "hBP09-044", "ツール太多"
        assert player_state.life_damage >= 0
        assert len(player_state.life) <= state.card(player_state.oshi).life
    for card_id in _in_flight(state):
        where[card_id] += 1
    card_count = len(state.card_number)
    missing = [card_id for card_id in range(card_count) if where[card_id] == 0]
    duplicates = [card_id for card_id, count in where.items() if count > 1]
    assert not missing, f"卡片不見了：{[state.card_number[card_id] for card_id in missing]}"
    assert not duplicates, f"卡片重複出現：{[state.card_number[card_id] for card_id in duplicates]}"
    if state.result is None:
        assert state.pending is not None, "遊戲沒結束卻沒有人要選擇"
        options = state.pending.options
        assert len(options) >= 2 or state.pending.kind == "mulligan", "只有一個選項時應該自動進行"  # 強制重抽要留在紀錄裡
        assert len(set(options)) == len(options), "選項重複"
    else:
        assert state.result[0] in ("win", "draw")
