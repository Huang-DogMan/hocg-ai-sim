"""猜牌：依某位玩家看得到的資訊，產生一個「可能的完整場面」給 AI 模擬用。

做法：複製場面，把這位玩家看不到的牌收起來，再隨機發回原本的位置。
- 主牌組來的牌：對手的手牌、雙方的牌組、雙方的ホロパワー（裏向き）。
- 吶喊：雙方的生命（裏向き）和吶喊牌組。
- 自己放回牌組底、牌組頂或吶喊牌組底、還沒洗掉的牌（known_deck_bottom）位置已知，不動。
- 找過牌組後，自己知道當時ホロパワー裡有哪些牌（known_holopower）：不和牌組混著發，只在那幾張之間換順序。
- 正在「從牌組找卡」時，自己看得到整個牌組，牌組不重發；從吶喊牌組找吶喊時同理。
牌的「種類和張數」由公開的牌組減掉看得到的牌就能算出來，所以收起來的那堆牌本身不算偷看；
重新發牌前先依卡號排序，確保結果只和看得到的資訊、以及模擬自己的亂數有關，
和真正的隱藏順序無關（tests/test_determinize.py 會檢查這一點）。
"""

from __future__ import annotations

import random
from collections import Counter
from functools import lru_cache

from .cards import card_db, deck_lists, training_decks
from .state import GameState
from .training_decks import last_day, recent_weights


def determinize(state: GameState, player: int | None, rng: random.Random, guess_deck: bool = False) -> GameState:
    """player 是要依誰的資訊來猜；player=None 是「旁觀者」：雙方手牌照實，只重發沒有人看得到的牌（覆盤的勝率曲線用）。
    guess_deck=True（教人打牌用）：不用對手真正的牌組。實戰只知道對手的推し，所以從同一種推し的入賞牌組
    挑最符合已公開的卡的一副（同樣符合時，越近期入賞的越常抽到），減掉看得到的牌，剩下的當成對手看不到的牌。"""
    guessed_state = state.copy()
    if guess_deck and player is not None:
        _guess(guessed_state, 1 - player, rng)
    guessed_state.manual_steps = ()  # 往下模擬時沒有人要自己動手
    card_number = guessed_state.card_number
    decision = state.pending
    looker = decision.player if decision is not None and player is None else player  # 旁觀者：正在做選擇的那位看到的也照實
    looker_is_choosing = decision is not None and decision.player == looker
    # 正在看的非公開領域要照實保留，眼前的選項才對得上（10.7.2.3.5 這類「從牌組找」）
    looking_deck = looker_is_choosing and decision.kind in ("search_deck", "search_attach")
    looking_cheer = looker_is_choosing and (decision.kind == "cheer_search" or (decision.kind == "choose_cheer"
                                                                                and decision.info.get("source") == "cheer_deck_search"))
    looking_holopower = looker_is_choosing and decision.kind == "holopower_pick"
    for side in (0, 1):
        player_state = guessed_state.players[side]
        known_in_decks = set(player_state.known_deck_bottom) if (player is None or side == player) else set()
        # 主牌組來的隱藏牌：(區域, 位置) 的清單
        slots: list[tuple[list, int]] = []
        if player is not None and side != player:
            slots += [(player_state.hand, position) for position in range(len(player_state.hand))]
        if not (side == looker and looking_deck):
            slots += [(player_state.deck, position) for position, card_id in enumerate(player_state.deck) if card_id not in known_in_decks]
        known_in_holopower = set(player_state.known_holopower)
        known_holopower_slots = [(player_state.holopower, position) for position, card_id in enumerate(player_state.holopower) if card_id in known_in_holopower]
        if player is not None and side != player:  # 對手知道哪幾張，我們不知道：照樣和其他看不到的牌一起發
            known_in_holopower = set()
        if not (side == looker and looking_holopower):
            _redeal([slot for slot in known_holopower_slots if known_in_holopower], card_number, rng)
            slots += [(player_state.holopower, position) for position, card_id in enumerate(player_state.holopower) if card_id not in known_in_holopower]
        _redeal(slots, card_number, rng)
        player_state.known_holopower = [zone[position] for zone, position in known_holopower_slots]  # 對手知道的是那幾個位置，換了牌也一樣知道
        cheer_slots = [(player_state.life, position) for position in range(len(player_state.life))]
        if not (side == looker and looking_cheer):
            cheer_slots += [(player_state.cheer_deck, position) for position, card_id in enumerate(player_state.cheer_deck) if card_id not in known_in_decks]
        _redeal(cheer_slots, card_number, rng)
        if player is not None and side != player:
            player_state.known_deck_bottom = []  # 對手知道的牌在猜出來的場面裡已經不在原位
            player_state.hand.sort(key=lambda card_id: (card_number[card_id], card_id))
    guessed_state.rng = random.Random(rng.getrandbits(64))  # 之後的洗牌也不能沿用真正的亂數
    return guessed_state


@lru_cache(maxsize=None)
def _lists(oshi: str) -> tuple:
    """這個推し可能的牌組：入賞牌組；沒有的話用其他認得的牌組。每副是 (主牌組, 吶喊牌組, 最近入賞日的天數；沒有紀錄是 None)。"""
    for decks in (training_decks(), deck_lists()):
        found = tuple((Counter(deck_info["main"]), Counter(deck_info["cheer"]), last_day(deck_info))
                      for _, deck_info in sorted(decks.items()) if oshi in deck_info["oshi_choices"])
        if found:
            return found
    return ()


def _guess(state: GameState, side: int, rng: random.Random) -> None:
    """把另一方看不到的牌換成猜的（直接改 state；card_number 平常是共用的，這裡要換一份新的）。"""
    player_state, card_number = state.players[side], list(state.card_number)
    lists = _lists(card_number[player_state.oshi])
    hidden_main = [*player_state.hand, *player_state.deck, *player_state.holopower]
    hidden_cheer = [*player_state.life, *player_state.cheer_deck]
    if not lists:  # 沒有入賞牌組的推し：只有匯入的對局紀錄才會遇到，照那副的內容算
        own_cards = Counter(card_number[card_id] for card_id in range(len(card_number)) if state.owner[card_id] == side and card_id != player_state.oshi)
        own_cheers = Counter({number: count for number, count in own_cards.items() if card_db()[number].card_type == "cheer"})
        lists = ((own_cards - own_cheers, own_cheers, None),)
    hidden = {*hidden_main, *hidden_cheer, player_state.oshi}
    seen = Counter(card_number[card_id] for card_id in range(len(card_number)) if state.owner[card_id] == side and card_id not in hidden)
    match_counts = [sum((seen & (main_deck + cheer_deck)).values()) for main_deck, cheer_deck, _ in lists]
    best_lists = [deck_list for deck_list, match_count in zip(lists, match_counts) if match_count == max(match_counts)]
    main_deck, cheer_deck, _ = rng.choices(best_lists, recent_weights([day for *_, day in best_lists]))[0]
    for card_ids, deck_cards in ((hidden_main, main_deck), (hidden_cheer, cheer_deck)):
        unseen = sorted((deck_cards - seen).elements())  # 看得到的卡不在這副牌組裡時會多出幾張，隨機少放
        for card_id, number in zip(sorted(card_ids), rng.sample(unseen, len(card_ids))):
            card_number[card_id] = number
    state.card_number = card_number
    state.deck_numbers = None  # 牌組內容的暫存也要重算，不然還是對手真正的那副


def _redeal(slots: list[tuple[list, int]], card_number: list[str], rng: random.Random) -> None:
    card_ids = sorted((zone[position] for zone, position in slots), key=lambda card_id: (card_number[card_id], card_id))
    rng.shuffle(card_ids)
    for (zone, position), card_id in zip(slots, card_ids):
        zone[position] = card_id
