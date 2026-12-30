"""卡片效果。每種有能力的卡至少一個測試；Q 編號指 data/all_qna.json 的官方 Q&A。"""

import json
import unittest

from helpers import (BLUE, GIGI_1, LIZ_1, LIZ_2, LIZ_D, OSHI_LIZ, OSHI_SHIORI, PURPLE, RED, ROOT_DATA, SHIORI_BUZZ,
                     SHIORI_D, SUPPORT, YELLOW, A, make_state, numbers, uid)

from holotcg.effects import EFFECTS
from holotcg.engine import apply, max_hp_of, legal_actions

from holotcg.effects import PLAYABLE_CARDS, VANILLA

CARDS = json.loads((ROOT_DATA / "all_cards.json").read_text(encoding="utf-8"))
OSHI_BIBOO, OSHI_GIGI = "hSD12-002", "hSD13-002"
PC, PC_FRIENDLY, NODOKA, SUGOI_PC = "hBP01-104", "hBP05-074", "hSD01-016", "hSD01-019"
GIGI_D = "hSD13-008"
REMINDERS = ["LIMITED:ターンに1枚しか使えない。", "マスコットは、自分のホロメン1人につき1枚だけ付けられる。",
             "ツールは、自分のホロメン1人につき1枚だけ付けられる。"]
RULE_EFFECTS = {"rule:arts_again"}  # 規則本身的效果（5.25），不屬於某張卡


def go(state, kind, action):
    """確認引擎正在等 kind 這種選擇，然後送出 action。"""
    assert state.pending is not None, f"期待 {kind}，但引擎沒有在等選擇"
    assert state.pending.kind == kind, f"期待 {kind}，實際是 {state.pending.kind}：{state.pending.options}"
    assert action in state.pending.options, f"{action} 不在 {state.pending.options}"
    apply(state, action)


def acts(state, kind):
    return [a for a in legal_actions(state) if a.kind == kind]


def hm_by_uid(state, u):
    return state.find_holomem(u)[2]


# ================================================================ 資料核對


class EffectData(unittest.TestCase):
    def test_jp_text_matches_card_data(self):
        """效果資料裡的日文必須和 all_cards.json 逐字相同。"""
        for key, e in EFFECTS.items():
            if key in RULE_EFFECTS:
                continue
            c = CARDS[e["card"]]
            ab = e["ability"]
            with self.subTest(effect=key):
                if ab in ("oshi", "sp", "stage"):
                    kind = {"oshi": None, "sp": "special", "stage": "stage"}[ab]
                    s = next(s for s in c["oshi_skills"] if s.get("kind") == kind)
                    self.assertEqual(e["jp"], s["text"]["jp"])
                elif ab in ("collab", "bloom", "gift"):
                    kw = next(k for k in c["keywords"] if k["type"] == ab)
                    self.assertEqual(e["jp"], kw["text"]["jp"])
                elif ab.startswith("arts") and ab[4:].isdigit():
                    self.assertEqual(e["jp"], c["arts"][int(ab[4:])]["text"]["jp"])
                else:  # support / attach / static：支援卡文字的一段
                    text = c["text"]["jp"]
                    for r in REMINDERS:
                        text = text.replace("\n\n" + r, "")
                    self.assertIn(e["jp"], text)

    def test_vanilla_cards_have_no_abilities(self):
        for n in VANILLA:
            c = CARDS[n]
            has_text = c["card_type"] != "cheer" and c.get("text")  # エールのテキストは規則の説明だけ
            self.assertFalse(c.get("oshi_skills") or c.get("keywords") or has_text or
                             any("text" in a for a in c.get("arts", [])), n)

    def test_every_ability_has_effect(self):
        """能對戰的卡，每項能力都要有效果。"""
        for n in sorted(PLAYABLE_CARDS):
            c = CARDS[n]
            needed = [{"special": "sp", "stage": "stage"}.get(s.get("kind"), "oshi") for s in c.get("oshi_skills", [])]
            needed += [k["type"] for k in c.get("keywords", [])]
            needed += [f"arts{i}" for i, a in enumerate(c.get("arts", [])) if "text" in a]
            have = {v["ability"] for v in EFFECTS.values() if v["card"] == n}
            if c["card_type"] != "cheer" and "text" in c:
                self.assertTrue(have & {"support", "attach", "static"}, n)
            for ab in needed:
                with self.subTest(card=n, ability=ab):
                    self.assertIn(ab, have)


# ================================================================ 支援卡


class Supports(unittest.TestCase):
    def test_futsuu_pc(self):
        state = make_state({"center": LIZ_D, "hand": [PC], "deck": [LIZ_D, SUPPORT, LIZ_1]}, {"center": SHIORI_D})
        go(state, "main", A("support", PC))
        go(state, "search_deck", A("choose_card", LIZ_D))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.back[0].stack), [LIZ_D])
        self.assertEqual(numbers(state, player_state.archive), [PC])
        self.assertEqual(sorted(numbers(state, player_state.deck)), sorted([SUPPORT, LIZ_1]))

    def test_futsuu_pc_q97_may_find_nothing(self):
        state = make_state({"center": LIZ_D, "hand": [PC], "deck": [LIZ_D, SUPPORT]}, {"center": SHIORI_D})
        go(state, "main", A("support", PC))
        go(state, "search_deck", A("skip"))
        self.assertEqual(state.players[0].back, [])

    def test_futsuu_pc_q115_stage_full(self):
        state = make_state({"center": LIZ_D, "back": [LIZ_D] * 5, "hand": [PC], "deck": [LIZ_D]}, {"center": SHIORI_D})
        self.assertEqual(acts(state, "support"), [])

    def test_jaa_teki_q117_q201(self):
        state = make_state({"center": LIZ_D, "hand": ["hBP01-108"]},
                           {"center": SHIORI_D, "back": [{"card": LIZ_1, "rested": True}, SHIORI_D]})
        rested = uid(state, 1, "back", 0)
        go(state, "main", A("support", "hBP01-108"))
        self.assertEqual(state.pending.player, 0)  # Q117：使用者選
        go(state, "choose_holomem", A("choose_holomem", rested))  # Q201：休息中也能選
        self.assertEqual(state.players[1].center.uid, rested)

    def test_jaa_teki_q202_no_back(self):
        state = make_state({"center": LIZ_D, "hand": ["hBP01-108"]}, {"center": SHIORI_D})
        self.assertEqual(acts(state, "support"), [])

    def test_retro_pc(self):
        state = make_state({"center": LIZ_D, "hand": ["hBP02-077", LIZ_D], "life": 3, "archive": [LIZ_1]},
                           {"center": SHIORI_D})
        go(state, "main", A("support", "hBP02-077"))
        self.assertIn(LIZ_1, numbers(state, state.players[0].hand))

    def test_retro_pc_conditions_q249(self):
        state = make_state({"center": LIZ_D, "hand": ["hBP02-077"], "life": 4, "archive": [LIZ_1]}, {"center": SHIORI_D})
        self.assertEqual(acts(state, "support"), [])
        state = make_state({"center": LIZ_D, "hand": ["hBP02-077"], "life": 3, "archive": [RED]}, {"center": SHIORI_D})
        self.assertEqual(acts(state, "support"), [])

    def test_totsumachi_q346_q349_q369(self):
        state = make_state({"center": LIZ_D, "back": [LIZ_D], "hand": ["hBP03-088"], "life": 2},
                           {"center": SHIORI_D, "back": ["hSD12-003", SHIORI_D], "life": 3, "deck": [SHIORI_D]})
        chosen = uid(state, 1, "back", 0)
        go(state, "main", A("support", "hBP03-088"))
        self.assertEqual(state.pending.player, 1)  # Q369：對手選
        go(state, "choose_holomem", A("choose_holomem", chosen))
        p1 = state.players[1]
        self.assertEqual(p1.collab.uid, chosen)
        self.assertEqual(p1.holopower, [])  # Q346
        self.assertEqual(state.players[0].back[0].damage, 0)  # Q349：コラボエフェクト不發動

    def test_totsumachi_q345_equal_life(self):
        state = make_state({"center": LIZ_D, "hand": ["hBP03-088"], "life": 3},
                           {"center": SHIORI_D, "back": [SHIORI_D], "life": 3})
        self.assertEqual(acts(state, "support"), [])

    def test_advent_look_four(self):
        hand = ["hBP04-096"] + [SUPPORT] * 6
        state = make_state({"center": SHIORI_D, "hand": hand,
                            "deck": [SHIORI_D, SUPPORT, "hSD12-004", LIZ_D, LIZ_1]}, {"center": LIZ_D})
        go(state, "main", A("support", "hBP04-096"))
        go(state, "look_pick", A("choose_card", SHIORI_D))
        go(state, "look_pick", A("choose_card", "hSD12-004"))
        go(state, "to_deck_bottom", A("to_deck_bottom", LIZ_D))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.deck), [LIZ_1, LIZ_D, SUPPORT])
        self.assertEqual(numbers(state, player_state.known_deck_bottom), [LIZ_D, SUPPORT])  # 自己知道放了什麼
        self.assertIn("hSD12-004", numbers(state, player_state.hand))

    def test_advent_hand_limit(self):
        state = make_state({"center": SHIORI_D, "hand": ["hBP04-096"] + [SUPPORT] * 7, "deck": [SHIORI_D]},
                           {"center": LIZ_D})
        self.assertNotIn(A("support", "hBP04-096"), legal_actions(state))

    def test_friendly_pc_q470(self):
        state = make_state({"center": LIZ_D, "hand": [PC_FRIENDLY, SUPPORT],
                            "deck": [LIZ_D, "hSD13-008", LIZ_1, "hSD13-009"]}, {"center": SHIORI_D})
        go(state, "main", A("support", PC_FRIENDLY))
        go(state, "search_deck", A("choose_card", LIZ_D))
        go(state, "search_deck", A("choose_card", "hSD13-008"))  # hSD13-009 不是「何枚でも」
        player_state = state.players[0]
        self.assertEqual(sorted(numbers(state, [h.top for h in player_state.back])), sorted([LIZ_D, "hSD13-008"]))
        self.assertEqual(player_state.hand, [])
        self.assertEqual(numbers(state, player_state.deck)[-1], SUPPORT)

    def test_nodoka_draw_and_limited(self):
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]}, "hand": [NODOKA, SUGOI_PC],
                            "deck": [LIZ_1] * 4}, {"center": SHIORI_D})
        self.assertEqual(len(acts(state, "support")), 2)
        go(state, "main", A("support", NODOKA))
        self.assertEqual(len(state.players[0].hand), 4)
        self.assertEqual(acts(state, "support"), [])  # 8.6.2：LIMITED 每回合 1 張

    def test_limited_not_on_first_players_first_turn(self):
        state = make_state({"center": LIZ_D, "hand": [NODOKA], "deck": [LIZ_1] * 4}, {"center": SHIORI_D},
                           turns_taken=(1, 0))
        self.assertEqual(acts(state, "support"), [])

    def test_sugoi_pc_q15(self):
        state = make_state({"center": LIZ_D, "hand": [SUGOI_PC], "cheer_deck": [RED], "deck": [LIZ_1]},
                           {"center": SHIORI_D})
        self.assertEqual(acts(state, "support"), [])  # 舞台上沒有エール：エールデッキ的不算
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]}, "hand": [SUGOI_PC],
                            "deck": [SHIORI_BUZZ, LIZ_1, LIZ_D]}, {"center": SHIORI_D})
        go(state, "main", A("support", SUGOI_PC))
        self.assertEqual(set(state.pending.options), {A("choose_card", LIZ_1), A("skip")})  # Buzz 除外
        go(state, "search_deck", A("choose_card", LIZ_1))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1])
        self.assertEqual(sorted(numbers(state, player_state.archive)), sorted([RED, SUGOI_PC]))

    def test_jailbreak(self):
        state = make_state({"center": SHIORI_D, "hand": ["hSD12-015", "hSD12-015"], "archive": [BLUE]},
                           {"center": LIZ_1})
        go(state, "main", A("support", "hSD12-015"))
        self.assertEqual(state.players[1].center.damage, 20)
        self.assertEqual(numbers(state, state.players[0].center.attached), [BLUE])
        self.assertEqual(acts(state, "support"), [])  # 同名卡每回合 1 次

    def test_jailbreak_needs_all_advent(self):
        state = make_state({"center": SHIORI_D, "back": [LIZ_D], "hand": ["hSD12-015"]}, {"center": LIZ_1})
        self.assertEqual(acts(state, "support"), [])

    def test_geow(self):
        state = make_state({"center": {"card": "hSD12-010", "cheers": [PURPLE]}, "hand": ["hSD12-016", "hSD12-016"],
                            "cheer_deck": [BLUE, RED, PURPLE]}, {"center": LIZ_D})
        c = uid(state, 0, "center")
        go(state, "main", A("support", "hSD12-016", c))
        go(state, "pay_cost", A("pay", c, PURPLE))
        go(state, "choose_cheer", A("choose_card", RED))
        member = state.players[0].center
        self.assertEqual(sorted(numbers(state, member.attached)), sorted(["hSD12-016", RED]))
        self.assertEqual(max_hp_of(state, member), 170 + 20)
        self.assertEqual(acts(state, "support"), [])  # 5.17.3.2：マスコット一人一張

    def test_geow_debut_biboo_no_trigger(self):
        state = make_state({"center": {"card": "hSD12-008", "cheers": [PURPLE]}, "back": [SHIORI_D],
                            "hand": ["hSD12-016"]}, {"center": LIZ_D})
        go(state, "main", A("support", "hSD12-016", uid(state, 0, "center")))
        self.assertEqual(state.pending.kind, "main")

    def test_justice_look_four(self):
        state = make_state({"center": LIZ_D, "hand": ["hSD13-016"], "deck": [LIZ_1, SHIORI_D, GIGI_1, SUPPORT]},
                           {"center": SHIORI_D})
        go(state, "main", A("support", "hSD13-016"))
        go(state, "look_pick", A("choose_card", LIZ_1))
        go(state, "look_pick", A("choose_card", GIGI_1))
        go(state, "to_deck_bottom", A("to_deck_bottom", SUPPORT))
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([LIZ_1, GIGI_1]))

    def test_jjlt_q577(self):
        state = make_state({"center": {"stack": [LIZ_D, LIZ_1], "cheers": [RED]}, "hand": ["hSD13-017"]},
                           {"center": "hSD12-011"})
        go(state, "main", A("support", "hSD13-017"))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.center.stack), [LIZ_1])  # 最上面不能回手牌
        self.assertEqual(numbers(state, player_state.hand), [LIZ_D])
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 40 + 20)

    def test_popo(self):
        def dmg(stack):
            state = make_state({"center": {"stack": stack, "cheers": [YELLOW, "hSD13-018"]}},
                               {"center": "hSD12-011", "back": [SHIORI_D]}, at="performance")
            self.assertEqual(max_hp_of(state, state.players[0].center), 180 + 20)
            t = uid(state, 1, "center")
            go(state, "performance", A("arts", uid(state, 0, "center"), 0, t))
            return hm_by_uid(state, t).damage
        self.assertEqual(dmg([GIGI_1]), 40 + 20)  # Q578：下面沒有卡
        self.assertEqual(dmg([GIGI_D, GIGI_1]), 40)


# ================================================================ 推し技能


class OshiSkills(unittest.TestCase):
    def test_shiori_oshi(self):
        state = make_state({"oshi": OSHI_SHIORI, "center": SHIORI_D, "holopower": [LIZ_D, LIZ_D, LIZ_D, LIZ_D],
                            "deck": [LIZ_D, SUPPORT, LIZ_1, GIGI_1]}, {"center": LIZ_D, "back": [LIZ_1]})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "look_pick", A("choose_card", SUPPORT))
        go(state, "to_deck_bottom", A("to_deck_bottom", LIZ_1))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [SUPPORT])
        self.assertEqual(numbers(state, player_state.deck), [GIGI_1, LIZ_1, LIZ_D])
        self.assertEqual(len(player_state.holopower), 3)
        self.assertNotIn(A("oshi_skill", "oshi"), legal_actions(state))  # 每回合 1 次
        self.assertIn(A("oshi_skill", "sp"), legal_actions(state))  # Q157：同回合還能用 SP

    def test_shiori_sp(self):
        state = make_state({"oshi": OSHI_SHIORI, "center": SHIORI_D, "holopower": [LIZ_D] * 3,
                            "archive": [SUPPORT, SUPPORT, PC, RED]},
                           {"center": LIZ_D, "back": [LIZ_1, LIZ_D]})
        go(state, "main", A("oshi_skill", "sp"))
        self.assertEqual(state.players[1].back[0].damage, 30)  # 只有非 Debut 的能選，自動選定
        self.assertNotIn(A("oshi_skill", "sp"), legal_actions(state))

    def test_biboo_tax(self):
        state = make_state({"oshi": OSHI_BIBOO, "center": SHIORI_D, "holopower": [LIZ_D] * 2, "cheer_deck": [PURPLE],
                            "deck": [LIZ_1] * 3}, {"center": LIZ_D, "cheer_deck": [RED]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(len(state.players[0].hand), 2)
        self.assertEqual(numbers(state, state.players[1].archive), [RED])

    def test_biboo_tax_same_color(self):
        state = make_state({"oshi": OSHI_BIBOO, "center": SHIORI_D, "holopower": [LIZ_D] * 2, "cheer_deck": [RED],
                            "deck": [LIZ_1] * 3}, {"center": LIZ_D, "cheer_deck": [RED]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(len(state.players[0].hand), 1)

    def test_biboo_sp(self):
        state = make_state({"oshi": OSHI_BIBOO, "center": SHIORI_D, "holopower": [LIZ_D] * 2,
                            "archive": ["hSD12-008", PURPLE, SUPPORT, LIZ_D]}, {"center": LIZ_1})
        go(state, "main", A("oshi_skill", "sp"))
        self.assertEqual(state.players[1].center.damage, 20)

    def test_liz_oshi_redirect_on_opponents_turn(self):
        # 對手回合、自己的成員受到藝能傷害時，詢問非回合玩家
        state = make_state({"oshi": OSHI_LIZ, "center": LIZ_D, "back": [LIZ_2], "holopower": [LIZ_D] * 3},
                           {"center": {"card": GIGI_1, "cheers": [YELLOW]}}, turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        self.assertEqual(state.pending.player, 0)
        go(state, "damage_response", A("redirect", uid(state, 0, "back")))
        player_state = state.players[0]
        self.assertEqual(player_state.center.damage, 0)
        self.assertEqual(player_state.back[0].damage, 40)
        self.assertEqual(player_state.holopower, [])

    def test_liz_oshi_q564_collab_to_center(self):
        state = make_state({"oshi": OSHI_LIZ, "center": {"card": LIZ_2}, "collab": SHIORI_D, "holopower": [LIZ_D] * 3},
                           {"center": {"card": GIGI_1, "cheers": [YELLOW]}}, turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 0, uid(state, 0, "collab")))
        go(state, "damage_response", A("redirect", uid(state, 0, "center")))
        self.assertEqual(state.players[0].center.damage, 40)

    def test_liz_oshi_not_for_special_damage(self):
        state = make_state({"oshi": OSHI_LIZ, "center": LIZ_D, "back": [LIZ_2, LIZ_D], "holopower": [LIZ_D] * 3},
                           {"center": SHIORI_D, "back": ["hSD12-003"], "deck": [SHIORI_D]}, turn_player=1)
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back", 1)))
        self.assertEqual(state.players[0].back[1].damage, 10)  # 沒有詢問：特殊傷害不能轉移

    def test_liz_sp_q566(self):
        state = make_state({"oshi": OSHI_LIZ, "center": LIZ_D, "holopower": [LIZ_D] * 3,
                            "archive": [LIZ_1, RED, RED, YELLOW]}, {"center": SHIORI_D})
        go(state, "main", A("oshi_skill", "sp"))
        go(state, "archive_to_stage", A("choose_card", LIZ_1))  # 付掉的ホロパワー（LIZ_D）也進了存檔區
        go(state, "choose_cheer", A("choose_card", RED))
        go(state, "choose_cheer", A("skip"))
        new = state.players[0].back[0]
        self.assertEqual(numbers(state, new.stack), [LIZ_1])  # 1st 也能直接出
        self.assertEqual(numbers(state, new.attached), [RED])

    def test_gigi_oshi_q567_q568(self):
        state = make_state({"oshi": OSHI_GIGI, "center": GIGI_1, "back": [LIZ_D], "holopower": [LIZ_D]},
                           {"center": "hSD12-003", "collab": SHIORI_D})
        go(state, "main", A("oshi_skill", "oshi"))
        p1 = state.players[1]
        self.assertEqual(numbers(state, [p1.center.top, p1.collab.top]), [SHIORI_D, "hSD12-003"])
        self.assertEqual(state.players[0].back[0].damage, 0)  # Q568：コラボエフェクト不發動
        state = make_state({"oshi": OSHI_GIGI, "center": GIGI_1, "holopower": [LIZ_D]}, {"center": SHIORI_D})
        self.assertNotIn(A("oshi_skill", "oshi"), legal_actions(state))  # Q567

    def test_gigi_sp_q569(self):
        state = make_state({"oshi": OSHI_GIGI, "center": LIZ_D, "holopower": [LIZ_D] * 3,
                            "deck": ["hSD13-013", "hSD13-013", LIZ_D], "archive": [YELLOW, RED, YELLOW]},
                           {"center": SHIORI_D})
        go(state, "main", A("oshi_skill", "sp"))
        go(state, "search_deck", A("choose_card", "hSD13-013"))
        go(state, "search_deck", A("choose_card", "hSD13-013"))
        for _ in range(2):
            go(state, "choose_cheer", A("choose_card", YELLOW))
        player_state = state.players[0]
        self.assertEqual(numbers(state, [h.top for h in player_state.back]), ["hSD13-013", "hSD13-013"])
        self.assertTrue(all(len(h.attached) == 1 for h in player_state.holomems()))


# ================================================================ 成員


class Members(unittest.TestCase):
    def test_biboo_debut_gift_on_opponents_turn(self):
        state = make_state({"center": "hBP04-063", "collab": SHIORI_D, "back": [SHIORI_D], "deck": [LIZ_D, LIZ_D]},
                           {"center": {"card": LIZ_1, "cheers": [RED] * 4}, "collab": {"card": LIZ_D, "cheers": [RED]}},
                           turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 1, uid(state, 0, "center")))
        self.assertEqual(len(state.players[0].hand), 1)

    def test_shiori_debut_collab(self):
        state = make_state({"center": SHIORI_D, "back": ["hSD12-003"], "deck": [LIZ_D]},
                           {"center": LIZ_D, "back": [LIZ_1]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(state.players[1].back[0].damage, 10)

    def test_shiori_004_target_back_q561(self):
        state = make_state({"center": {"card": "hSD12-004", "cheers": [BLUE]}}, {"back": [LIZ_D]}, at="performance")
        self.assertIn(A("arts", uid(state, 0, "center"), 0, uid(state, 1, "back")), legal_actions(state))

    def test_shiori_004_second_arts(self):
        state = make_state({"center": {"card": "hSD12-004", "cheers": [BLUE]}, "archive": [SUPPORT] * 4,
                            "cheer_deck": [BLUE]}, {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        self.assertEqual(len(hm_by_uid(state, uid(state, 0, "center")).attached), 2)

    def test_shiori_005_collab(self):
        state = make_state({"center": LIZ_D, "back": ["hSD12-005"], "archive": [BLUE], "deck": [LIZ_D]},
                           {"center": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].collab.attached), [BLUE])  # 只有 #Advent 的能收

    def test_shiori_006_bloom_and_arts(self):
        state = make_state({"center": {"card": SHIORI_D, "cheers": [BLUE, BLUE]}, "hand": ["hSD12-006", SUPPORT],
                            "deck": ["hSD12-003", LIZ_D]}, {"center": LIZ_1, "back": [LIZ_D]})
        go(state, "main", A("bloom", "hSD12-006", uid(state, 0, "center")))
        go(state, "pay_cost", A("pay", SUPPORT))
        go(state, "search_deck", A("choose_card", "hSD12-003"))
        self.assertEqual(numbers(state, state.players[0].hand), ["hSD12-003"])
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back")))
        self.assertEqual(state.players[1].back[0].damage, 20)
        self.assertEqual(state.players[1].center.damage, 40)

    def test_shiori_007_gift_and_arts(self):
        state = make_state({"center": {"card": "hSD12-007", "cheers": [BLUE] * 3}, "back": [SHIORI_D],
                            "archive": [PC, NODOKA]},
                           {"center": {"card": LIZ_D, "damage": 0}, "back": [LIZ_1]}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        # 藝能文字：自己舞台 #Advent 2 人 × 10，給對手非 Debut 的成員（只有後排的 LIZ_1）
        self.assertEqual(state.players[1].back[0].damage, 20)
        # 下面：中心已受 40，再吃 110 被擊倒 → ギフト把存檔區非 LIMITED 的支援卡拿回手牌
        state = make_state({"center": {"card": "hSD12-007", "cheers": [BLUE] * 3}, "archive": [PC, NODOKA]},
                           {"center": {"card": LIZ_D, "damage": 40}, "back": [LIZ_D]}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertIn(PC, numbers(state, state.players[0].hand))  # 非 LIMITED 的回手牌
        self.assertNotIn(NODOKA, numbers(state, state.players[0].hand))

    def test_biboo_008_collab_second_players_first_turn(self):
        state = make_state({"center": {"card": SHIORI_D, "cheers": [BLUE, BLUE]}, "back": ["hSD12-008"],
                            "deck": [LIZ_D] * 5},
                           {"center": {"card": LIZ_D, "cheers": [RED]}}, first_player=1, turns_taken=(1, 1))
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(len(state.players[0].hand), 3)

    def test_biboo_008_collab_later_turn(self):
        state = make_state({"center": {"card": SHIORI_D, "cheers": [BLUE]}, "back": ["hSD12-008"], "deck": [LIZ_D] * 5},
                           {"center": LIZ_D}, first_player=1, turns_taken=(2, 2))
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(len(state.players[0].hand), 0)

    def test_biboo_009_bloom(self):
        state = make_state({"center": "hSD12-008", "hand": ["hSD12-009"], "deck": [LIZ_D, "hSD12-003", SUPPORT]},
                           {"center": LIZ_D})
        go(state, "main", A("bloom", "hSD12-009", uid(state, 0, "center")))
        go(state, "look_pick", A("choose_card", "hSD12-003"))
        go(state, "to_deck_bottom", A("to_deck_bottom", SUPPORT))
        self.assertEqual(numbers(state, state.players[0].hand), ["hSD12-003"])

    def test_biboo_010_arts(self):
        state = make_state({"center": {"card": "hSD12-010", "cheers": [PURPLE, BLUE]}, "archive": [LIZ_D]},
                           {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        go(state, "pay_cost", A("pay", uid(state, 0, "center"), BLUE))  # 紫的不能付
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_D])

    def test_biboo_011_bloom(self):
        state = make_state({"center": {"stack": ["hSD12-008", "hSD12-009"], "cheers": [PURPLE]}, "back": [SHIORI_D],
                            "hand": ["hSD12-011"], "deck": [LIZ_D]}, {"center": LIZ_1})
        c = uid(state, 0, "center")
        go(state, "main", A("bloom", "hSD12-011", c))
        go(state, "pay_cost", A("pay", c, PURPLE))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back")))
        self.assertEqual(len(state.players[0].hand), 1)
        self.assertEqual(state.turn_effects, [{"kind": "arts_plus", "uid": uid(state, 0, "back"), "amount": 40}])

    def test_biboo_011_arts_cost(self):
        state = make_state({"center": {"card": "hSD12-011", "cheers": [PURPLE]}, "archive": [RED, BLUE]},
                           {"center": LIZ_1, "archive": [YELLOW, RED]}, at="performance")
        self.assertEqual(len(acts(state, "arts")), 1)  # 3 色 → 無色 -3，只要紫 1 張
        state = make_state({"center": {"card": "hSD12-011", "cheers": [PURPLE]}, "archive": [RED]},
                           {"center": LIZ_1, "back": [LIZ_D]}, at="performance")
        self.assertEqual(acts(state, "arts"), [])

    def test_nerissa_cost(self):
        def n_arts(life):
            state = make_state({"center": {"card": "hSD12-012", "cheers": [PURPLE, RED]}, "life": life},
                               {"center": LIZ_1}, at="performance")
            return len(acts(state, "arts"))
        self.assertEqual((n_arts(3), n_arts(4)), (1, 0))

    def test_mococo_collab_q562(self):
        state = make_state({"center": SHIORI_D, "back": ["hSD12-013", {"card": SHIORI_D, "cheers": [BLUE]}],
                            "deck": [LIZ_D, LIZ_1, GIGI_1]}, {"center": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "pay_cost", A("pay", uid(state, 0, "back")))
        player_state = state.players[0]
        self.assertEqual(player_state.back, [])
        self.assertEqual(numbers(state, player_state.archive), [BLUE])  # 付著的エール送存檔區
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1, GIGI_1])
        self.assertEqual(numbers(state, player_state.deck), [SHIORI_D])

    def test_mococo_needs_all_advent(self):
        state = make_state({"center": LIZ_D, "back": ["hSD12-013", SHIORI_D], "deck": [LIZ_D, LIZ_1], "hand": [LIZ_D]},
                           {"center": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")
        self.assertEqual(len(state.players[0].back), 1)

    def test_fuwawa_collab_q563(self):
        state = make_state({"center": SHIORI_D, "back": ["hSD12-014", SHIORI_D], "deck": [LIZ_D],
                            "cheer_deck": [BLUE]}, {"center": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "pay_cost", A("pay", uid(state, 0, "back")))
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "collab")))
        self.assertEqual(numbers(state, state.players[0].collab.attached), [BLUE])

    def test_liz_005_gift_q570(self):
        state = make_state({"center": {"card": "hSD13-005", "damage": 30}, "back": [LIZ_D], "cheer_deck": [RED]},
                           {"center": {"card": LIZ_1, "cheers": [RED] * 4}}, turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 1, uid(state, 0, "center")))
        player_state = state.players[0]
        self.assertEqual(sorted(numbers(state, player_state.archive)), sorted(["hSD13-005", RED]))  # 先送再存檔
        self.assertEqual(player_state.cheer_deck, [])

    def test_liz_006_bloom(self):
        state = make_state({"center": LIZ_D, "back": [SHIORI_D], "hand": ["hSD13-006"]}, {"center": SHIORI_D})
        go(state, "main", A("bloom", "hSD13-006", uid(state, 0, "center")))
        self.assertEqual(state.turn_effects, [{"kind": "arts_plus", "uid": uid(state, 0, "center"), "amount": 20}])

    def test_liz_007_hp_and_q571(self):
        state = make_state({"center": {"card": LIZ_2, "cheers": [RED, RED, RED], "damage": 200}, "back": [LIZ_D]},
                           {"center": SHIORI_D})
        self.assertEqual(max_hp_of(state, state.players[0].center), 210)
        go(state, "main", A("baton", uid(state, 0, "back"), ("red", "red", "red")))
        player_state = state.players[0]
        self.assertEqual(numbers(state, [player_state.center.top]), [LIZ_D])  # 交換後才擊倒
        self.assertEqual(player_state.back, [])
        self.assertIn(LIZ_2, numbers(state, player_state.archive))

    def test_liz_007_arts_down_sends_cheer(self):
        state = make_state({"center": {"card": LIZ_2, "cheers": [RED, RED, RED]}, "cheer_deck": [YELLOW]},
                           {"center": {"card": LIZ_1, "damage": 20}, "back": [SHIORI_D]}, at="performance")
        me = uid(state, 0, "center")
        go(state, "performance", A("arts", me, 0, uid(state, 1, "center")))
        self.assertIn(YELLOW, numbers(state, hm_by_uid(state, me).attached))

    def test_gigi_debut_collab(self):
        state = make_state({"center": SHIORI_D, "back": [GIGI_D, LIZ_D], "archive": [YELLOW], "deck": [LIZ_D]},
                           {"center": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back", 0)))
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [YELLOW])

    def test_gigi_009_collab_q572(self):
        state = make_state({"center": LIZ_D, "back": ["hSD13-009"], "deck": [LIZ_D, GIGI_1, LIZ_1]},  # 頂牌先進ホロパワー
                           {"center": SHIORI_D}, first_player=1, turns_taken=(1, 1))
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "search_deck", A("choose_card", GIGI_1))
        self.assertEqual(numbers(state, [state.players[0].back[0].top]), [GIGI_1])

    def test_gigi_011_bloom_and_arts(self):
        state = make_state({"center": GIGI_D, "hand": ["hSD13-011", LIZ_D]}, {"center": SHIORI_D, "collab": SHIORI_D})
        c = uid(state, 0, "center")
        go(state, "main", A("bloom", "hSD13-011", c))
        go(state, "pay_cost", A("pay", c, GIGI_D))
        self.assertEqual(state.players[1].collab.damage, 20)
        self.assertEqual(numbers(state, state.players[0].center.stack), ["hSD13-011"])

    def test_gigi_011_arts_bonus(self):
        def dmg(stack):
            state = make_state({"center": {"stack": stack, "cheers": [YELLOW, RED]}},
                               {"center": "hSD12-011", "back": [SHIORI_D]}, at="performance")
            t = uid(state, 1, "center")
            go(state, "performance", A("arts", uid(state, 0, "center"), 0, t))
            return hm_by_uid(state, t).damage
        self.assertEqual((dmg(["hSD13-011"]), dmg([GIGI_D, "hSD13-011"])), (60, 40))  # Q573

    def test_gigi_012_guard(self):
        state = make_state({"center": SHIORI_D, "back": ["hSD12-003"], "deck": [LIZ_D],
                            "oshi": OSHI_SHIORI, "holopower": [LIZ_D] * 3, "archive": [SUPPORT, SUPPORT]},
                           {"center": {"stack": [GIGI_D, "hSD13-012"]}, "back": [LIZ_1]})
        go(state, "main", A("collab", uid(state, 0, "back")))  # 對手後排只有一人，自動選定
        self.assertEqual(state.pending.player, 1)
        go(state, "damage_response", A("guard", uid(state, 1, "center"), GIGI_D))
        p1 = state.players[1]
        self.assertEqual(p1.back[0].damage, 0)
        self.assertEqual(numbers(state, p1.center.stack), ["hSD13-012"])
        go(state, "main", A("oshi_skill", "sp"))  # 這回合內，後排都不受特殊傷害
        self.assertEqual(p1.back[0].damage, 0)

    def test_gigi_013_activate_and_arts(self):
        state = make_state({"center": {"stack": [GIGI_D, GIGI_1, "hSD13-013"]}, "cheer_deck": [YELLOW]},
                           {"center": SHIORI_D})
        c = uid(state, 0, "center")
        go(state, "main", A("activate", c))
        go(state, "pay_cost", A("pay", c, GIGI_1))
        member = state.players[0].center
        self.assertEqual(numbers(state, member.stack), [GIGI_D, "hSD13-013"])
        self.assertEqual(numbers(state, member.attached), [YELLOW])
        self.assertNotIn(A("activate", c), legal_actions(state))
        state = make_state({"center": {"stack": ["hSD13-013"], "cheers": [YELLOW] * 4}},
                           {"center": "hSD12-011", "back": [SHIORI_D]}, at="performance")
        t = uid(state, 1, "center")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, t))
        self.assertEqual(hm_by_uid(state, t).damage, 90 + 90)  # Q574：下面沒有卡 +90

    def test_cecilia_gift_q575(self):
        state = make_state({"center": "hSD13-014", "hand": [LIZ_D, LIZ_D, PC], "deck": [LIZ_1, LIZ_1, LIZ_D]},
                           {"center": SHIORI_D})
        go(state, "main", A("place", LIZ_D))
        self.assertEqual(len(state.players[0].hand), 3)  # 抽 1
        go(state, "main", A("place", LIZ_D))
        self.assertEqual(len(state.players[0].hand), 2)  # 每回合 1 次
        state = make_state({"center": "hSD13-014", "hand": [PC], "deck": [LIZ_D, LIZ_1]}, {"center": SHIORI_D})
        go(state, "main", A("support", PC))
        go(state, "search_deck", A("choose_card", LIZ_D))
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_1])

    def test_cecilia_only_from_center_or_collab(self):
        state = make_state({"center": LIZ_D, "back": ["hSD13-014"], "hand": [LIZ_D], "deck": [LIZ_1]},
                           {"center": SHIORI_D})
        go(state, "main", A("place", LIZ_D))
        self.assertEqual(state.players[0].hand, [])

    def test_cecilia_arts(self):
        state = make_state({"center": {"card": "hSD13-014", "cheers": [RED, RED]}, "back": [LIZ_D],
                            "cheer_deck": [YELLOW]}, {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))  # Cecilia 自己也是 #Justice，可選
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [YELLOW])

    def test_laura_collab_q576(self):
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]}, "back": ["hSD13-015"], "deck": [LIZ_D],
                            "cheer_deck": [BLUE]}, {"center": SHIORI_D})
        c = uid(state, 0, "center")
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "pay_cost", A("pay", c, RED))
        self.assertEqual(set(state.pending.options), {A("choose_card", BLUE), A("choose_card", RED), A("skip")})
        go(state, "choose_cheer", A("choose_card", RED))
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "collab")))
        self.assertEqual(numbers(state, state.players[0].collab.attached), [RED])

    def test_laura_arts(self):
        def dmg(center_cheer):
            state = make_state({"center": {"card": LIZ_D, "cheers": [center_cheer]},
                                "collab": {"card": "hSD13-015", "cheers": [RED]}},
                               {"center": LIZ_1}, at="performance")
            go(state, "performance", A("arts", uid(state, 0, "collab"), 0, uid(state, 1, "center")))
            return state.players[1].center.damage
        self.assertEqual((dmg(YELLOW), dmg(RED)), (50, 30))

    def test_laura_arts_needs_both_positions(self):
        # 採用的解釋（OPEN_QUESTIONS）：中心和聯動都要是 #Justice、都要有エール，
        # 而且兩邊的エール顏色不同。只有一邊有兩色エール不算。
        def dmg(collab_cheers):
            state = make_state({"center": {"card": "hSD13-015", "cheers": [RED, YELLOW]},
                                "collab": {"card": LIZ_D, "cheers": collab_cheers}},
                               {"center": LIZ_1}, at="performance")
            go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
            return state.players[1].center.damage
        self.assertEqual(dmg([]), 30)          # 聯動沒有エール
        self.assertEqual(dmg([RED]), 50)       # 中心的黃和聯動的紅不同色
        self.assertEqual(dmg([RED, YELLOW]), 50)

    def test_laura_arts_same_single_color(self):
        state = make_state({"center": {"card": "hSD13-015", "cheers": [RED]}},
                           {"center": LIZ_1}, at="performance")  # 沒有聯動
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 30)


if __name__ == "__main__":
    unittest.main()
